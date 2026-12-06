/* Dextend | Developed by Overev. The bridge retains sole ownership of SDL writes. */
#include <dirent.h>
#include <sys/prctl.h>
#include <sys/resource.h>

#include "card-format.h"
#include "ui-language.h"
struct card_worker {
    pid_t pid;
    FILE *result;
    uint64_t started, next, pair_hold_until;
    size_t size;
    int published, animated;
    char key[480], language[UI_LANGUAGE_MAX + 1];
    size_t top_size;
    unsigned char top[CARD_TOP_BYTES];
    unsigned char frame[CARD_LIMIT];
};
static struct card_worker card;

/* Leave a dying child to the next non-blocking reap. Never wait on the phone path. */
static void card_cancel(void)
{
    if (card.pid > 0)
        kill(card.pid, SIGKILL);
    if (card.result)
        fclose(card.result);
    card.result = NULL;
    card.size = 0;
    card.next = 0;
    card.pair_hold_until = 0;
    card.published = 0;
    card.animated = 0;
    card.language[0] = 0;
    card.top_size = 0;
}

static void card_reap(void)
{
    if (card.pid > 0 && !card.result && waitpid(card.pid, NULL, WNOHANG) == card.pid)
        card.pid = 0;
}

/* The reference and encoder use AUD/SPS/PPS/SEI and four independent IDR slices.
   Check actual parameter bytes and the slice addresses before changing any picture. */
struct card_nal {
    const unsigned char *data;
    size_t size;
};
static int card_nals(const unsigned char *p, size_t n, struct card_nal unit[8])
{
    static const unsigned char types[] = {9, 7, 8, 6, 5, 5, 5, 5};
    static const unsigned mb[] = {0, 240, 480, 680};
    size_t pos = 0;
    for (unsigned i = 0; i < 8; i++) {
        size_t prefix = nal_prefix(p + pos, n - pos);
        if (!prefix)
            return 0;
        size_t start = pos + prefix;
        if (start >= n || (p[start] & 0x9f) != types[i])
            return 0;
        pos = start + 1;
        while (pos < n && !nal_prefix(p + pos, n - pos))
            ++pos;
        unit[i] = (struct card_nal){p + start, pos - start};
        if (i >= 4) {
            if (pos - start < 4 || !(p[start] & 0x60))
                return 0;
            unsigned bits = ((unsigned)p[start + 1] << 16) | (p[start + 2] << 8) | p[start + 3];
            unsigned len = 0;
            while (len < 11 && !(bits & (1u << (23 - len))))
                ++len;
            if (len >= 11 || ((bits >> (23 - 2 * len)) & ((1u << (len + 1)) - 1)) != mb[i - 4] + 1)
                return 0;
        }
    }
    return pos == n;
}
static int card_matches(const unsigned char *base, size_t bn, const unsigned char *frame, size_t n)
{
    struct card_nal units[8];
    return base && bn && bn <= CARD_TOP_BYTES && n > bn && n <= CARD_LIMIT &&
           !memcmp(base, frame, bn) && card_nals(frame, n, units) &&
           (size_t)(units[6].data - frame) == bn + nal_prefix(frame + bn, n - bn);
}

static int card_key(const char *dir, const char *focus, char *out, size_t cap)
{
    char path[512], header[160], name[260];
    if (snprintf(path, sizeof path, "%s/card-state", dir) >= (int)sizeof path)
        return 0;
    FILE *f = fopen(path, "r");
    if (!f)
        return snprintf(out, cap, "%s|missing", focus) < (int)cap;
    int ok = fgets(header, sizeof header, f) && strchr(header, '\n') &&
             fgets(name, sizeof name, f) && strchr(name, '\n') && fgetc(f) == EOF;
    fclose(f);
    char *fields = ok ? strchr(header, ' ') : NULL;
    return fields ? snprintf(out, cap, "%s%s%s", focus, fields, name) < (int)cap
                  : snprintf(out, cap, "%s|invalid", focus) < (int)cap;
}

static void card_tick(uint64_t now, const char *assets, const char *dir, const char *focus,
                      const unsigned char *base, size_t bn, unsigned interval)
{
    if (!assets || !dir)
        return;
    if (!card.result && (now < card.next || card.pid > 0))
        return;
    const char *language = ui_language_current();
    char key[480];
    if (card.result) {
        int status = 0;
        pid_t rc = waitpid(card.pid, &status, WNOHANG);
        if (!rc && now - card.started < 5000)
            return;
        if (rc == card.pid)
            card.pid = 0;
        if (rc <= 0 || !WIFEXITED(status) || (WEXITSTATUS(status) && WEXITSTATUS(status) != CARD_ANIMATED)) {
            card_cancel();
            card.next = now + 1000;
            return;
        }
        if (!strcmp(card.language, language) && card_key(dir, focus, key, sizeof key) && !strcmp(key, card.key) &&
            !fseek(card.result, 0, SEEK_SET)) {
            size_t length = fread(card.frame, 1, sizeof card.frame, card.result);
            if (!ferror(card.result) && fgetc(card.result) == EOF &&
                card_matches(card.top_size ? card.top : base, card.top_size ? card.top_size : bn,
                             card.frame, length)) {
                card.size = length;
                card.animated = WEXITSTATUS(status) == CARD_ANIMATED;
                if (card.animated)
                    card.next = card.started + CARD_ACTIVITY_INTERVAL_MS;
                if (!card.published)
                    projection_event("WAITING_DYNAMIC_READY");
                card.published = 1;
            } else {
                card.size = 0;
                card.next = now + 1000;
                projection_event("WAITING_DYNAMIC_FORMAT_REJECTED");
            }
        } /* A newer decision arrived during encoding. Keep the last complete picture. */
        fclose(card.result);
        card.result = NULL;
        if (now < card.next)
            return;
    }
    card.next = now + (card.animated ? CARD_ACTIVITY_INTERVAL_MS : interval);
    if (!card_key(dir, focus, key, sizeof key)) {
        card.size = 0;
        return;
    }
    char program[512];
    if (snprintf(program, sizeof program, "%s/card-paint", assets) >= (int)sizeof program ||
        access(program, X_OK)) {
        card.next = now + 5000;
        return;
    }
    if (strcmp(card.language, language)) {
        card.top_size = card_read_top(assets, language, card.top);
        strcpy(card.language, language);
    }
    const char *renderer_language = card.top_size ? language : "pl";
    FILE *result = tmpfile();
    if (!result)
        return;
    pid_t parent = getpid(), child = fork();
    if (!child) {
        if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent ||
            dup2(fileno(result), STDOUT_FILENO) < 0)
            _exit(2);
        /* The encoder cannot keep the CCU, IPC peers or service locks open. */
        int sink = open("/dev/null", O_WRONLY);
        if (sink >= 0) {
            (void)dup2(sink, STDERR_FILENO);
            if (sink > 2)
                close(sink);
        }
        DIR *fds = opendir("/proc/self/fd");
        if (!fds)
            _exit(2);
        struct dirent *entry;
        while ((entry = readdir(fds))) {
            int fd = atoi(entry->d_name);
            if (fd > 2 && fd != dirfd(fds))
                close(fd);
        }
        closedir(fds);
        struct rlimit limit = {512 * 1024, 512 * 1024};
        if (setrlimit(RLIMIT_FSIZE, &limit))
            _exit(2);
        (void)setpriority(PRIO_PROCESS, 0, 10);
        if (*pairing_display.digits && !strcmp(focus, "waiting")) {
            if (setenv("DEXTEND_PAIR_DIGITS", pairing_display.digits, 1))
                _exit(2);
        } else if (unsetenv("DEXTEND_PAIR_DIGITS"))
            _exit(2);
        if (setenv("DEXTEND_CARD_LANGUAGE_CODE", renderer_language, 1))
            _exit(2);
        execl(program, "card-paint", assets, dir, focus, "--worker", (char *)NULL);
        _exit(2);
    }
    if (child < 0) {
        fclose(result);
        return;
    }
    card.pid = child;
    card.result = result;
    card.started = now;
    strcpy(card.key, key);
}

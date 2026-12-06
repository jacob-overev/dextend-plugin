/* Dextend | Developed by Overev. Exercise the production access-unit gate. */
#define main probe_program
#include "../../src/native/probe.c"
#undef main
#include <assert.h>
static void complete(const unsigned char *frame, unsigned long now)
{
    for (int i = 0; i < 500 && card.result; i++) {
        usleep(1000);
        card_tick(now, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    }
    assert(!card.result && card.pid == 0);
}

static void worker_lifecycle(const unsigned char *frame, size_t n)
{
    FILE *file = fopen("fixture.h264", "wb");
    assert(file && fwrite(frame, 1, n, file) == n && !fclose(file));
    FILE *script = fopen("card-paint", "w");
    assert(script && fputs("#!/bin/sh\ncat fixture.h264 || exit 2\nexit 3\n", script) >= 0 && !fclose(script));
    assert(!chmod("card-paint", 0700));
    marker("card-state", "100 dial AAP 110 1 2 0\nTelefon\n");
    card_tick(1000, ".", ".", "waiting", frame, CARD_TOP_BYTES, 200);
    assert(card.pid > 0);
    complete(frame, 1010);
    assert(card.animated && card.next == 1500);
    assert(card.size == n && !memcmp(card.frame, frame, n));
    card_tick(1499, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    assert(!card.result); /* The renderer is rate-limited even on a fast host. */
    card_tick(1500, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    marker("card-state", "102 dial IAP2 112 2 2 0\nInny telefon\n");
    complete(frame, 1510);
    assert(card.size == n); /* Late result discarded, complete prior frame retained. */
    assert(!truncate("fixture.h264", 256));
    card_tick(3000, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    complete(frame, 3010);
    assert(!card.size && card.next > 3010);
    file = fopen("fixture.h264", "wb");
    assert(file && fwrite(frame, 1, n, file) == n && !fclose(file));
    card_tick(4100, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    complete(frame, 4110);
    assert(card.size == n && !memcmp(card.frame, frame, n));
    script = fopen("card-paint", "w");
    assert(script && fputs("#!/bin/sh\nexec sleep 30\n", script) >= 0 && !fclose(script));
    card_tick(5200, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    assert(card.pid > 0);
    card_tick(10300, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    for (int i = 0; i < 500 && card.pid; i++) {
        usleep(1000);
        card_reap();
    }
    assert(!card.pid && !card.result && !card.size);
    card_tick(15000, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    assert(card.pid > 0);
    invalidate_video();
    for (int i = 0; i < 500 && card.pid; i++) {
        usleep(1000);
        card_reap();
    }
    assert(!card.pid && !card.size);
    unlink("card-state");
    char key[480];
    assert(card_key(".", "waiting", key, sizeof key) && !strcmp(key, "waiting|missing"));
    marker("card-state", "invalid\n");
    card_tick(16000, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    assert(card.pid > 0);
    card_cancel();
    waitpid(card.pid,NULL,0);
    card.pid=0;
}
static void pairing_deadlines_and_disconnects(void)
{
    uint8_t link[] = {4, 3, 11, 0, 8, 0, 1, 2, 3, 4, 5, 6, 1, 0};
    uint8_t begin[] = {4, 49, 6, 1, 2, 3, 4, 5, 6};
    uint8_t remote[] = {4, 50, 9, 1, 2, 3, 4, 5, 6, 1, 0, 5};
    uint8_t local[] = {1, 0x2b, 4, 9, 1, 2, 3, 4, 5, 6, 1, 0, 5};
    uint8_t ask[] = {4, 51, 10, 1, 2, 3, 4, 5, 6, 42, 0, 0, 0};
    uint8_t disconnect[] = {4, 5, 4, 0, 7, 0, 19};
    const uint8_t failed[] = {4, HCI_PAIR_COMPLETE, 7, 5, 1, 2, 3, 4, 5, 6};
    unsigned initial = pairing_revision;
    for (unsigned i = 0; i < 10; i++) {
        unsigned start = 100 + 840 * i;
        pairing_event(begin, sizeof begin, start);
        pairing_event(remote, sizeof remote, start + 1);
        pairing_event(local, sizeof local, start + 2);
        pairing_event(ask, sizeof ask, start + 3);
        pairing_publish(start + 490);
        pairing_event(failed, sizeof failed, start + 500);
        pairing_publish(start + 1004);
        assert(!*pairing_display.digits && pairing_revision == initial);
        ask[9]++;
    }
    ask[9] = 42;
    pairing_event(link, sizeof link, 100);
    pairing_event(begin, sizeof begin, 101);
    pairing_event(remote, sizeof remote, 102);
    pairing_event(local, sizeof local, 103);
    pairing_event(ask, sizeof ask - 1, 104);
    assert(!*pairing_display.digits);
    pairing_event(ask, sizeof ask, 105);
    pairing_event(disconnect, sizeof disconnect, 106);
    pairing_publish(1104);
    assert(!*pairing_display.digits);
    pairing_publish(1105);
    assert(!strcmp(pairing_display.digits, "000042"));
    unsigned revision = pairing_revision;
    pairing_event(ask, sizeof ask, 60105);
    assert(!*pairing_display.digits && pairing_revision != revision);
    pairing_event(remote, sizeof remote, 60106);
    pairing_event(begin, sizeof begin, 60107);
    pairing_event(local, sizeof local, 60108);
    pairing_event(ask, sizeof ask, 60109);
    pairing_publish(61109);
    assert(!strcmp(pairing_display.digits, "000042"));
    disconnect[4] = 8;
    pairing_event(disconnect, sizeof disconnect, 61110);
    assert(!*pairing_display.digits);
}

static void outgoing_authentication_failure(void)
{
    uint8_t create[] = {1, 5, 4, 13, 1, 2, 3, 4, 5, 6, 0, 0, 0, 0, 0, 0, 0};
    uint8_t link[] = {4, 3, 11, 0, 8, 0, 1, 2, 3, 4, 5, 6, 1, 0};
    uint8_t auth[] = {4, 6, 3, 5, 8, 0};
    unlink("outgoing-auth-failed");
    pairing_event(link, sizeof link, 100);
    pairing_event(auth, sizeof auth, 110);
    assert(access("outgoing-auth-failed", F_OK) < 0);
    pairing_event(create, sizeof create, 200);
    pairing_event(link, sizeof link, 210);
    auth[4] = 9;
    pairing_event(auth, sizeof auth, 220);
    assert(access("outgoing-auth-failed", F_OK) < 0);
    auth[4] = 8;
    pairing_event(auth, sizeof auth, 230);
    char value[64];
    FILE *f = fopen("outgoing-auth-failed", "r");
    assert(f && fgets(value, sizeof value, f) && !fclose(f));
    assert(!strcmp(value, "06:05:04:03:02:01 8\n"));
    pairing_event(link, sizeof link, 240);
    pairing_event(auth, sizeof auth, 250);
    struct stat st;
    assert(!stat("outgoing-auth-failed", &st) && !st.st_size);
}

static void invalidate_pairing_work(void)
{
    int sockets[2];
    assert(!socketpair(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK, 0, sockets));
    pairing_fd = sockets[0];
    strcpy(pairing_display.digits, "000042");
    pairing_display.expires = mono_ms() + 60000;
    live_mode = video_guard = video_source = 1;
    version = 4;
    link_fd = sockets[1];
    uint8_t byte = 0;
    assert(!send_video(&byte, 1));
    struct tx_item *partial = tx_tail;
    partial->waiting_card = 1;
    partial->offset = 1;
    assert(!send_video(&byte, 1));
    tx_tail->waiting_card = 1;
    assert(!send_video(&byte, 1));
    struct tx_item *phone = tx_tail;
    card.result = tmpfile();
    assert(card.result);
    card.pid = fork();
    assert(card.pid >= 0);
    if (!card.pid) {
        pause();
        _exit(2);
    }
    card.size = 42;
    waiting_last = card.next = mono_ms() + 1000;
    const uint8_t request[] = {4, HCI_IO_REQUEST, 6, 1, 2, 3, 4, 5, 6};
    assert(send(sockets[1], request, sizeof request, 0) == sizeof request);
    /* A new attempt can legitimately yield identical digits in the same poll. */
    const uint8_t remote[] = {4, HCI_IO_RESPONSE, 9, 1, 2, 3, 4, 5, 6, 1, 0, 5};
    const uint8_t local[] = {1, 0x2b, 4, 9, 1, 2, 3, 4, 5, 6, 1, 0, 5};
    const uint8_t compare[] = {4, HCI_COMPARE, 10, 1, 2, 3, 4, 5, 6, 42, 0, 0, 0};
    assert(send(sockets[1], remote, sizeof remote, 0) == sizeof remote);
    assert(send(sockets[1], local, sizeof local, 0) == sizeof local);
    assert(send(sockets[1], compare, sizeof compare, 0) == sizeof compare);
    refresh_pairing_card();
    assert(!*pairing_display.digits && pairing_display.show_after);
    pairing_poll(pairing_display.show_after);
    assert(!strcmp(pairing_display.digits, "000042"));
    assert(!card.result && !card.size && !card.next && !waiting_last);
    assert(tx_head == partial && partial->next == phone && tx_tail == phone);
    assert(tx_bytes == partial->size + phone->size && video_guard_sent == 2);
    int status;
    assert(waitpid(card.pid, &status, 0) == card.pid && WIFSIGNALED(status));
    card.pid = 0;
    clear_tx();
    carplay_ready = 1;
    refresh_pairing_card();
    assert(pairing_fd == -1 && !pairing_display.expires && !*pairing_display.digits);
    refresh_pairing_card();
    assert(pairing_fd == -1);
    carplay_ready = 0;
    close(sockets[1]);
    pairing_fd = link_fd = -1;
    video_guard = live_mode = video_source = 0;
}

int main(void)
{
    char path[4096] = __FILE__;
    strcpy(strrchr(path, '/'), "/../../src/assets/waiting.h264");
    size_t n = 0;
    unsigned char *base = load_file(path, &n);
    assert(base && n > CARD_TOP_BYTES && n <= CARD_LIMIT);
    assert(card_matches(base, CARD_TOP_BYTES, base, n));
    unsigned char *copy = malloc(n + 8);
    assert(copy);
    struct card_nal units[8];
    assert(card_nals(base, n, units));
    for (int i = 0; i < 8; i++) {
        size_t offset = (size_t)(units[i].data - base);
        assert(!card_matches(base, CARD_TOP_BYTES, base, offset));
        memcpy(copy, base, n);
        copy[offset] = 1;
        assert(!card_matches(base, CARD_TOP_BYTES, copy, n));
        if (i >= 1) {
            memcpy(copy, base, n);
            copy[offset + 1] ^= 128;
            assert(!card_matches(base, CARD_TOP_BYTES, copy, n));
        }
    }
    memcpy(copy, base, n);
    memcpy(copy + n, "\0\0\1\x65", 4);
    assert(!card_matches(base, CARD_TOP_BYTES, copy, n + 4));
    assert(!card_matches(base, CARD_TOP_BYTES, copy, CARD_LIMIT + 1));
    assert(!card_matches(base, CARD_TOP_BYTES, NULL, 0));
    runtime_dir = ".";
    worker_lifecycle(base, n);
    pairing_deadlines_and_disconnects();
    outgoing_authentication_failure();
    invalidate_pairing_work();
    free(base);
    free(copy);
    puts("card worker: reference shape, SPS/PPS, slice addresses, extra or oversized picture");
}

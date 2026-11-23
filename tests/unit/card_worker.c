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
    assert(script && fputs("#!/bin/sh\nexec cat fixture.h264\n", script) >= 0 && !fclose(script));
    assert(!chmod("card-paint", 0700));
    marker("card-state", "100 dial AAP 110 1 2 0\nTelefon\n");
    card_tick(1000, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    assert(card.pid > 0);
    complete(frame, 1010);
    assert(card.size == n && !memcmp(card.frame, frame, n));
    card_tick(1999, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    assert(!card.result); /* The renderer is rate-limited even on a fast host. */
    card_tick(2000, ".", ".", "waiting", frame, CARD_TOP_BYTES, 1000);
    marker("card-state", "102 dial IAP2 112 2 2 0\nInny telefon\n");
    complete(frame, 2010);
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
static void pairing_lifecycle(void)
{
    uint8_t caps[] = {4,50,9,1,2,3,4,5,6,1,0,5};
    uint8_t ask[] = {4,51,10,1,2,3,4,5,6,42,0,0,0};
    uint8_t end[] = {4,54,7,0,1,2,3,4,5,6};
    pairing_event(caps, sizeof caps, 100);
    pairing_event(ask, sizeof ask - 1, 110);
    assert(!pairing_display.digits[0]);
    pairing_event(ask, sizeof ask, 110);
    assert(!strcmp(pairing_display.digits, "000042"));
    end[4]++;
    pairing_event(end, sizeof end, 120);
    assert(!strcmp(pairing_display.digits, "000042"));
    end[4]--;
    end[3] = 5;
    pairing_event(end, sizeof end, 130);
    assert(!pairing_display.digits[0]);
    caps[9] = 3;
    pairing_event(caps, sizeof caps, 140);
    pairing_event(ask, sizeof ask, 150);
    assert(!pairing_display.digits[0]);
    caps[9] = 1;
    pairing_event(caps, sizeof caps, 200);
    pairing_event(ask, sizeof ask, 60200);
    assert(!pairing_display.digits[0]);
}
int main(void)
{
    pairing_lifecycle();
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
    free(base);
    free(copy);
    puts("card worker: reference shape, SPS/PPS, slice addresses, extra or oversized picture");
}

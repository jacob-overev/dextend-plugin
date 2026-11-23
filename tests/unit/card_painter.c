/* Dextend | Developed by Overev. Assert visible pixels and bounds under ASan/UBSan. */
#define main card_painter_program
#include "../../src/native/card-paint.c"
#undef main
#include <assert.h>

static unsigned char before[sizeof canvas];
static void fixture(void)
{
    memset(canvas, 24, sizeof canvas);
    memcpy(before, canvas, sizeof canvas);
    for (unsigned face = 0; face < 3; face++)
        for (unsigned c = 0; c < COUNT; c++) {
            atlas[face][c][0] = 10;
            atlas[face][c][1 + c / 8] = (unsigned char)(128 + c);
        }
}
static void differences(int x0, int y0, int x1, int y1)
{
    unsigned count = 0;
    for (unsigned i = 0; i < sizeof canvas; i++) {
        if (canvas[i] == before[i])
            continue;
        assert(i < W * H && (int)(i % W) >= x0 && (int)(i % W) < x1 && (int)(i / W) >= y0 &&
               (int)(i / W) < y1);
        ++count;
    }
    assert(count);
}
static void save_value(const char *path, const char *bytes, size_t n)
{
    FILE *f = fopen(path, "wb");
    assert(f && fwrite(bytes, 1, n, f) == n && !fclose(f));
}

static void test_spinner_punctuation(void)
{
    struct report r = {.beat = 100, .due = 112, .state = "geometry"};
    const int phase_y = 271, hint_y = phase_y + 21;
    fixture();
    /* Give only the period ink, so the test can locate it without fixing the wording. */
    memset(atlas[1], 0, sizeof atlas[1]);
    for (unsigned i = 0; i < COUNT; i++)
        atlas[1][i][0] = 5;
    atlas[1]['.' - ' '][1] = 0xf0;
    draw_status(&r, 100, "waiting");
    unsigned char *period = memchr(canvas + phase_y * W, 235, 420);
    assert(period);
    int period_x = (int)(period - (canvas + phase_y * W));

    /* With no deadline the phase ends in a ring where the period used to start. */
    r.due = 0;
    memset(canvas, 24, sizeof canvas);
    draw_status(&r, 100, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    circle(period_x + 9, phase_y + 11, 100);
    assert(!memcmp(canvas + phase_y * W, before + phase_y * W, 21 * W));

    /* An expired deadline moves the ring to the hint and restores the phase period. */
    r.due = 99;
    memset(canvas, 24, sizeof canvas);
    draw_status(&r, 100, "waiting");
    assert(*period == 235);
    assert(!memchr(canvas + hint_y * W, 235, 420));
    assert(memcmp(canvas + hint_y * W, before + hint_y * W, 21 * W));
}

static void test_metadata_panel(void)
{
    char value[META_VALUE];
    read_metadata("absent", value);
    assert(!strcmp(value, "-"));
    const char good[] = "2026.11-beta+3\r\n";
    save_value("firmware", good, sizeof good - 1);
    read_metadata("firmware", value);
    assert(!strcmp(value, "2026.11-beta+3"));
    const char bad[] = "2026\0.11";
    save_value("firmware", bad, sizeof bad - 1);
    read_metadata("firmware", value);
    assert(!strcmp(value, "-"));
    char wide[META_VALUE];
    memset(wide, 'W', sizeof wide);
    save_value("firmware", wide, sizeof wide);
    read_metadata("firmware", value);
    assert(!strcmp(value, "-"));

    /* With real layout geometry, long values claim a second line. Their
       separators move together while all ink stays inside the panel. */
    fixture();
    for (unsigned i = 0; i < COUNT; i++)
        atlas[META_FACE][i][0] = 6;
    draw_metadata("firmware");
    differences(META_LEFT, 208, META_RIGHT, 360);
    assert(canvas[230 * W + META_LEFT] == 47);
    save_value("firmware", wide, sizeof wide - 1);
    save_value("card-revision", wide, sizeof wide - 1);
    save_value("waiting-version", wide, sizeof wide - 1);
    read_metadata("firmware", value);
    assert(strlen(value) == META_VALUE - 1);
    memcpy(canvas, before, sizeof canvas);
    draw_metadata("firmware");
    differences(META_LEFT, 208, META_RIGHT, 360);
    int top = 284 - (4 * 27 + 3 * 13) / 2;
    for (int i = 0; i < 4; i++)
        assert(canvas[(top + 40 * i) * W + META_LEFT] == 47);
    unlink("firmware");
    unlink("card-revision");
    unlink("waiting-version");
}

static void test_encoder_bounds(void)
{
    static struct bitstream writer;
    for (unsigned nc = 0; nc < 17; nc++)
        for (int count = 0; count <= 16; count++) {
            int coeff[16] = {0};
            for (int i = 0; i < count; i++)
                coeff[(3 + 7 * i) % 16] = (i % 2 ? -1 : 1) * (1 + (i * 31) % 67);
            memset(&writer, 0, sizeof writer);
            assert(residual(&writer, coeff, nc) == count && writer.pos > 0);
        }
    writer.pos = sizeof writer.bytes * 8 - 1;
    assert(!bits(&writer, 3, 2) && bits(&writer, 1, 1) && !bits(&writer, 0, 1));
    static unsigned char au[AU_LIMIT], again[AU_LIMIT];
    unsigned state = 17;
    for (size_t i = 0; i < sizeof canvas; i++) {
        state = state * 1664525u + 1013904223u;
        canvas[i] = (i < W * H) ? (state >> 24) : 128;
    }
    size_t n = 0, m = 0;
    assert(lower_slice(au, &n, 480, 680) && lower_slice(again, &m, 480, 680));
    assert(n == m && !memcmp(au, again, n));
    n = sizeof au - 4;
    assert(!lower_slice(au, &n, 680, 920));
}
int main(void)
{
    test_encoder_bounds();
    test_metadata_panel();
    for (unsigned i = 0; i < 95; i++) {
        char ch[2] = {(char)(32 + i), 0};
        const char *s = ch;
        assert(glyph(&s) == i && !*s);
    }
    const char *s = extra;
    for (unsigned i = 95; i < COUNT; i++)
        assert(glyph(&s) == i);
    assert(!*s);
    s = "📱\xE2\x82";
    assert(glyph(&s) == '?' - 32 && glyph(&s) == '?' - 32 && !*s);
    for (unsigned i = 0; i < sizeof failures / sizeof failures[0]; i++) {
        unsigned code = failures[i].code;
        assert(!strcmp(failure_message(&code), failures[i].message) && code == failures[i].code);
    }
    unsigned code = 888;
    assert(failure_message(&code) && code == 900);
    const char *states[] = {"empty",     "idle",       "start", "dial",    "channel",
                            "negotiate", "wifi",       "image", "usb",     "wired",
                            "first",     "wifi_retry", "pair",  "failure", "silent",
                            "incoming", "geometry", "receiver", "missing", "unknown"};
    for (unsigned i = 0; i < sizeof states / sizeof states[0]; i++) {
        struct report r = {.beat = 100, .index = 2, .total = 2, .due = 112, .code = 201};
        strcpy(r.name, "Bardzo długa nazwa urządzenia z polskimi znakami i emoji 📱");
        strcpy(r.profile, "IAP2");
        strcpy(r.state, states[i]);
        const unsigned deadlines[] = {0, 99, 112};
        for (unsigned j = 0; j < sizeof deadlines / sizeof deadlines[0]; j++) {
            r.due = deadlines[j];
            fixture();
            draw_status(&r, 100, "waiting");
            memcpy(before, canvas, sizeof canvas);
            memset(canvas, 24, sizeof canvas);
            draw_status(&r, 101, "waiting");
            differences(16, 220, 436, 360);
        }
        for (unsigned now = 100; now <= 133; now++) {
            memset(canvas, 24, sizeof canvas);
            fixture();
            draw_status(&r, now, "waiting");
            differences(16, 220, 434, 360);
        }
    }
    struct report r = {
        .beat = 100, .due = 112, .index = 1, .total = 2, .state = "dial", .profile = "AAP"};
    fixture();
    draw_status(&r, 100, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    draw_status(&r, 101, "waiting");
    differences(16, 289, 432, 315);
    strcpy(r.state, "empty");
    fixture();
    draw_status(&r, 100, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    draw_status(&r, 101, "waiting");
    differences(16, 265, 434, 320);
    /* Every fresh error without a retry deadline must still change visibly. */
    strcpy(r.state, "failure");
    r.due = 0;
    for (unsigned i = 0; i < sizeof failures / sizeof failures[0]; i++) {
        r.code = failures[i].code;
        fixture();
        draw_status(&r, 100, "waiting");
        memcpy(before, canvas, sizeof canvas);
        memset(canvas, 24, sizeof canvas);
        draw_status(&r, 101, "waiting");
        differences(16, 288, 436, 360);
    }
    /* Staleness uses the report timestamp. Rendering time does not refresh it. */
    fixture();
    draw_status(&r, 131, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    strcpy(r.state, "dial");
    draw_status(&r, 131, "waiting");
    assert(!memcmp(canvas, before, sizeof canvas));
    test_spinner_punctuation();
    puts(
        "card painter: character coverage, error codes, clipping, countdown, ring and stale state");
}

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
        if (i >= W * H) {
            unsigned chroma = (i - W * H) % (W * H / 4);
            assert(chroma / 320 >= 170 && chroma / 320 < 172 && chroma % 320 >= 8 && chroma % 320 < 216);
            continue;
        }
        assert( (int)(i % W) >= x0 && (int)(i % W) < x1 && (int)(i / W) >= y0 &&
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

static void test_activity_bar(void)
{
    fixture();
    const int positions[] = {16,48,80,111,143,175,207,239,270,302,334};
    for (unsigned second = 0; second <= 20; second++) {
        int left = positions[second <= 10 ? second : 20 - second];
        activity_bar(second);
        for (int x = 16; x < 432; x++)
            assert(canvas[340 * W + x] == (x >= left && x < left + 98 ? 117 : 72));
    }
    assert(canvas[340 * W + 432] == 24 && canvas[344 * W + 431] == 24);
}

static void test_status_messages(void)
{
    struct report r = {.beat = 100, .index = 1, .total = 2, .due = 112,
                       .state = "negotiate", .profile = "AAP", .name = "Pixel 8"};
    struct card_text s;
    describe_status(&s, &r, 100, "waiting");
    assert(!strcmp(s.phase, "Uruchamianie Android Auto.") &&
           !strcmp(s.hint, "Na tę próbę zostało 12 s.") && !*s.platform);

    strcpy(r.state, "failure");
    r.code = 202;
    describe_status(&s, &r, 100, "waiting");
    assert(!strcmp(s.title, "Pixel 8") && !strcmp(s.platform, "Android Auto"));
    assert(!strcmp(s.phase, "Smartfon zaczął się łączyć, ale minął czas próby."));
    assert(!strcmp(s.hint, "Następna próba najwcześniej za 12 s.") &&
           !strcmp(s.position, "Kod DX-202"));
    describe_status(&s, &r, 113, "waiting");
    assert(!strcmp(s.hint, "Czekam na następną próbę."));

    r.code = 777;
    describe_status(&s, &r, 100, "waiting");
    assert(!strcmp(s.position, "Kod DX-900"));
    describe_status(&s, &r, 131, "waiting");
    assert(!strcmp(s.title, "Brak nowych informacji") && !*s.platform && !*s.position);

    strcpy(r.state, "image");
    for (unsigned age = 5; age <= 3600; age += 3595) {
        describe_status(&s, &r, r.beat + age, "waiting");
        assert(!strcmp(s.title, "Połącz smartfon") && !*s.hint && !*s.position);
        describe_status(&s, &r, r.beat + age, "image");
        assert(!strcmp(s.phase, "Czekam na obraz ze smartfona."));
    }

    strcpy(r.state, "unrecognized");
    describe_status(&s, &r, 100, "waiting");
    assert(!strcmp(s.title, "Stan połączenia nieznany") && !*s.platform);

    strcpy(r.state, "pair");
    save_value("card-bluetooth-name", "Dextend\n", 8);
    describe_status(&s, &r, 100, "waiting");
    assert(!strcmp(s.title, "Dodaj smartfon") && !*s.platform);
    assert(!strcmp(s.phase, "Otwórz ustawienia Bluetooth w smartfonie.") &&
           !strcmp(s.hint, "Wybierz Dextend z listy.") &&
           !strcmp(s.position, "Automatyczne łączenie wróci za 12 s."));
    unlink("card-bluetooth-name");
    describe_status(&s, &r, 100, "waiting");
    assert(!strcmp(s.hint, "Wybierz nazwę adaptera z listy."));
}

static void assert_metadata_grid(void)
{
    differences(474, 192, 624, 344);
    for (int y = 192; y <= 312; y += 30) {
        for (int x = 474; x < 624; x++)
            assert(canvas[y * W + x] == 47);
        assert(canvas[(y + 2) * W + 474] == 168);
        assert(canvas[(y + 15) * W + 474] == 235);
    }
}

static void test_metadata_panel(void)
{
    unlink("card-sdl");
    unlink("card-revision");
    unlink("waiting-version");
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

    /* Single-pixel glyphs with a second pixel to identify an ellipsis. */
    fixture();
    memset(atlas[META_FACE], 0, sizeof atlas[META_FACE]);
    for (unsigned i = 0; i < COUNT; i++) {
        atlas[META_FACE][i][0] = 6;
        atlas[META_FACE][i][1] = 0xf0;
    }
    atlas[META_FACE][COUNT - 1][1 + 16] = 0xf0;
    draw_metadata("firmware");
    assert_metadata_grid();
    for (int y = 207; y <= 297; y += 30)
        assert(canvas[y * W + 480] == 24);  /* "-" is the entire value. */

    const char revision[] = "YMA0-WN16-0003";
    const char firmware[] = "2026.07.31.1733";
    const char version[] = "1.12-beta";
    save_value("card-revision", revision, sizeof revision - 1);
    save_value("firmware", firmware, sizeof firmware - 1);
    save_value("waiting-version", version, sizeof version - 1);
    save_value("card-sdl", "v5.3.0-800x480", 14);
    memcpy(canvas, before, sizeof canvas);
    draw_metadata("firmware");
    assert_metadata_grid();
    const size_t lengths[] = {
        strlen(revision), strlen(firmware), strlen(version), 14, strlen("getdextend.com")
    };
    for (size_t i = 0; i < sizeof lengths / sizeof lengths[0]; i++) {
        int y = 207 + 30 * (int)i, end_x = 474 + 6 * (int)lengths[i];
        assert(canvas[y * W + end_x - 6] == 235);
        assert(!memchr(canvas + (y + 1) * W + 474, 235, 150));
    }

    save_value("firmware", wide, sizeof wide - 1);
    save_value("card-revision", wide, sizeof wide - 1);
    save_value("waiting-version", wide, sizeof wide - 1);
    read_metadata("firmware", value);
    assert(strlen(value) == META_VALUE - 1);
    memcpy(canvas, before, sizeof canvas);
    draw_metadata("firmware");
    assert_metadata_grid();
    for (int y = 207; y <= 267; y += 30)
        assert(canvas[(y + 1) * W + 618] == 235);
    unlink("firmware");
    unlink("card-revision");
    unlink("card-sdl");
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
            draw_status(&r, 100, 0, "waiting");
            assert(canvas[340 * W + 16] == 117);
            memcpy(before, canvas, sizeof canvas);
            memset(canvas, 24, sizeof canvas);
            draw_status(&r, 100, 1, "waiting");
            assert(!memcmp(before, canvas, 340 * W));
            assert(canvas[340 * W + 16] == 72 && canvas[340 * W + 48] == 117);
            memset(canvas, 24, sizeof canvas);
            draw_status(&r, 101, 0, "waiting");
            differences(16, 199, 448, 344);
        }
        for (unsigned now = 100; now <= 133; now++) {
            memset(canvas, 24, sizeof canvas);
            fixture();
            draw_status(&r, now, 0, "waiting");
            differences(16, 199, 448, 344);
        }
    }
    struct report r = {
        .beat = 100, .due = 112, .index = 1, .total = 2, .state = "dial", .profile = "AAP"};
    fixture();
    draw_status(&r, 100, 0, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    draw_status(&r, 101, 0, "waiting");
    differences(16, 199, 448, 344);
    strcpy(r.state, "empty");
    fixture();
    draw_status(&r, 100, 0, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    draw_status(&r, 101, 0, "waiting");
    differences(16, 199, 448, 344);
    /* Every fresh error without a retry deadline must still change visibly. */
    strcpy(r.state, "failure");
    r.due = 0;
    for (unsigned i = 0; i < sizeof failures / sizeof failures[0]; i++) {
        r.code = failures[i].code;
        fixture();
        draw_status(&r, 100, 0, "waiting");
        memcpy(before, canvas, sizeof canvas);
        memset(canvas, 24, sizeof canvas);
        draw_status(&r, 101, 0, "waiting");
        differences(16, 199, 448, 344);
    }
    /* Staleness uses the report timestamp. Rendering time does not refresh it. */
    fixture();
    draw_status(&r, 131, 0, "waiting");
    memcpy(before, canvas, sizeof canvas);
    memset(canvas, 24, sizeof canvas);
    strcpy(r.state, "dial");
    draw_status(&r, 131, 0, "waiting");
    assert(!memcmp(canvas, before, sizeof canvas));
    test_activity_bar();
    test_status_messages();
    puts(
        "card painter: character coverage, error codes, clipping, countdown, ring and stale state");
}

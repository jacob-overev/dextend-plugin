/* Dextend | Developed by Overev. Rasterize one waiting picture outside the SDL loop. */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#define W 640
#define H 360
#define COUNT 115
#define ATLAS_CELL 513
static unsigned char canvas[W * H * 3 / 2], atlas[3][COUNT][ATLAS_CELL];
static const char *extra = "ĄĆĘŁŃÓŚŹŻąćęłńóśźż·…";

static FILE *open_asset(const char *dir, const char *name)
{
    char path[512];
    if (snprintf(path, sizeof path, "%s/%s", dir, name) >= (int)sizeof path)
        return 0;
    return fopen(path, "rb");
}
static int read_assets(const char *dir)
{
    FILE *f = open_asset(dir, "card.yuv");
    if (!f)
        return 0;
    int lower = H - 192, band = W * lower;
    int ok = fread(canvas + W * 192, 1, band, f) == (size_t)band;
    for (int plane = 0; plane < 2 && ok; plane++) {
        ok = fread(canvas + W * H + plane * W * H / 4 + W * 192 / 4, 1, band / 4, f) ==
             (size_t)band / 4;
    }
    ok = ok && fgetc(f) == EOF && !ferror(f);
    fclose(f);
    if (!ok)
        return 0;
    f = open_asset(dir, "card.font");
    if (!f)
        return 0;
    ok = fread(atlas, 1, sizeof atlas, f) == sizeof atlas && fgetc(f) == EOF && !ferror(f);
    fclose(f);
    return ok;
}

/* Consume one UTF-8 character. Unknown and incomplete sequences get a visible glyph. */
static unsigned glyph(const char **cursor)
{
    const unsigned char *p = (const unsigned char *)*cursor;
    unsigned c = *p++;
    if (c < 128) {
        *cursor = (const char *)p;
        return c >= 32 && c < 127 ? c - 32 : '?' - 32;
    }
    unsigned n = c >= 240 ? 4 : c >= 224 ? 3 : c >= 192 ? 2 : 1;
    unsigned used = 1;
    while (used < n && (*p & 192) == 128) {
        ++p;
        ++used;
    }
    const char *start = *cursor;
    *cursor = (const char *)p;
    unsigned id = 95;
    for (const char *q = extra; *q; ++id) {
        unsigned len = (unsigned char)*q >= 224 ? 3 : 2;
        if (len == used && !memcmp(start, q, len))
            return id;
        q += len;
    }
    return '?' - 32;
}

static int paint_line(int x, int y, int right, unsigned face, const char *str, unsigned ink,
                      int elide)
{
    const char *end = str + strlen(str);
    for (const char *p = str; p < end;) {
        unsigned id = glyph(&p);
        const unsigned char *cell = atlas[face][id];
        if (elide && p < end && x + cell[0] + atlas[face][COUNT - 1][0] > right) {
            cell = atlas[face][COUNT - 1];
            p = end;
        }
        for (int j = 0; j < 32 && y + j < H; j++)
            for (int i = 0; i < 32 && x + i < right; i++) {
                unsigned v = cell[1 + j * 16 + i / 2];
                unsigned alpha = i % 2 ? v & 15 : v >> 4;
                unsigned char *pixel = &canvas[(y + j) * W + x + i];
                *pixel = (unsigned char)((*pixel * (15 - alpha) + ink * alpha) / 15);
            }
        x += cell[0];
    }
    return x;
}

static int line(int x, int y, int right, unsigned face, const char *str)
{
    return paint_line(x, y, right, face, str, 235, 1);
}

static void activity_bar(unsigned elapsed_ms)
{
    /* Eased round trip in 32 steps, 60 ms each. */
    static const unsigned short offset[] = {0,3,12,27,47,71,98,128,159,190,220,247,271,291,306,315,318};
    unsigned phase = elapsed_ms / 60 % 32;
    int left = 16 + offset[phase <= 16 ? phase : 32 - phase];
    for (int y = 340; y < 344; y++) {
        memset(canvas + y * W + 16, 72, 416);
        memset(canvas + y * W + left, 117, 98);
    }
    for (int y = 170; y < 172; y++)
        for (int x = left / 2; x < (left + 98) / 2; x++) {
            canvas[W * H + y * (W / 2) + x] = 101;
            canvas[W * H * 5 / 4 + y * (W / 2) + x] = 203;
        }
}

struct failure {
    unsigned code;
    const char *message;
};
static const struct failure failures[] = {
    {101, "Adapter nie może odczytać listy smartfonów."},
    {102, "Nie udało się włączyć dodawania smartfonu."},
    {103, "Adapter nie może przyjąć połączenia Bluetooth."},
    {104, "Bluetooth w adapterze jest niedostępny."},
    {105, "Wi-Fi w adapterze jest niedostępne."},
    {110, "Adapter nie rozpoczął łączenia przez Bluetooth."},
    {111, "Adapter nie rozpoczął łączenia przez Bluetooth."},
    {112, "Adapter nie rozpoczął łączenia przez Bluetooth."},
    {113, "Adapter nie rozpoczął łączenia przez Bluetooth."},
    {200, "Minął czas na połączenie."},
    {201, "Minął czas na połączenie ze smartfonem."},
    {202, "Smartfon zaczął się łączyć, ale minął czas próby."},
    {210, "Przerwano uruchamianie CarPlay."},
    {211, "CarPlay nie połączył się przez Wi-Fi na czas."},
    {212, "Przerwano łączenie CarPlay przez Bluetooth."},
    {301, "Adapter przestał łączyć się ze smartfonem."},
    {302, "Adapter nie dokończył łączenia ze smartfonem."},
    {303, "Nie udało się uruchomić CarPlay przez USB."},
    {401, "Nie udało się wyświetlić obrazu ze smartfona."},
    {402, "Obraz ze smartfona przestał docierać."},
    {403, "Adapter nie obsługuje tego formatu obrazu."},
    {501, "Brak odpowiedzi z ekranu motocykla."},
    {502, "Brak odpowiedzi z ekranu motocykla."},
    {503, "Ekran motocykla nie odpowiedział na czas."},
    {504, "Nie udało się połączyć z ekranem motocykla."},
    {505, "Adapter nie odczytał danych z motocykla."},
    {506, "Błąd połączenia z ekranem motocykla."},
    {900, "Nie udało się połączyć. Przyczyna jest nieznana."},
};
static const char *failure_message(unsigned *code)
{
    for (size_t i = 0; i < sizeof failures / sizeof failures[0]; i++)
        if (failures[i].code == *code)
            return failures[i].message;
    *code = 900;
    return failures[sizeof failures / sizeof failures[0] - 1].message;
}

enum {
    META_VALUE = 64, META_LEFT = 474, META_RIGHT = 624, META_FACE = 2,
    META_TOP = 192, META_ROW_HEIGHT = 30
};

static void read_metadata(const char *file, char value[META_VALUE])
{
    strcpy(value, "-");
    FILE *f = fopen(file, "rb");
    if (!f)
        return;
    /* Accept one complete OEM identifier, including files with CRLF or no newline. */
    char bytes[META_VALUE + 2];
    size_t n = fread(bytes, 1, sizeof bytes, f);
    int ok = !ferror(f) && feof(f);
    fclose(f);
    if (n && bytes[n - 1] == '\n')
        --n;
    if (n && bytes[n - 1] == '\r')
        --n;
    if (!ok || !n || n >= META_VALUE)
        return;
    bytes[n] = 0;
    if (strspn(bytes, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-._+") != n)
        return;
    memcpy(value, bytes, n + 1);
}

static int metadata_width(const char *p)
{
    int width = 0;
    while (*p)
        width += atlas[META_FACE][glyph(&p)][0];
    return width;
}

static void draw_metadata(const char *firmware_file)
{
    char revision[META_VALUE], firmware[META_VALUE], version[META_VALUE], sdl[META_VALUE];
    read_metadata("card-revision", revision);
    read_metadata(firmware_file, firmware);
    read_metadata("waiting-version", version);
    read_metadata("card-sdl", sdl);
    const struct {
        const char *label, *value;
    } rows[] = {
        {"Wersja sprzętu", revision}, {"Program adaptera", firmware},
        {"Dextend", version}, {"SDL / ekran", sdl}, {"Strona WWW", "getdextend.com"},
    };
    /* Match the QR edges and leave 16 px below the descender in getdextend.com. */
    int y = META_TOP;
    for (size_t i = 0; i < sizeof rows / sizeof rows[0]; i++, y += META_ROW_HEIGHT) {
        memset(canvas + y * W + META_LEFT, 47, META_RIGHT - META_LEFT);
        paint_line(META_LEFT, y + 2, META_RIGHT, META_FACE, rows[i].label, 168, 0);
        paint_line(META_LEFT, y + 15, META_RIGHT, META_FACE, rows[i].value, 235,
                   metadata_width(rows[i].value) > META_RIGHT - META_LEFT);
    }
}

struct report {
    unsigned beat, due, code;
    int index, total;
    char state[24], profile[12], name[260];
};

static int read_report(struct report *r)
{
    FILE *f = fopen("card-state", "r");
    char header[160], tail;
    if (!f) {
        if (errno != ENOENT)
            return 0;
        strcpy(r->state, "missing");
        return 1;
    }
    int ok = fgets(header, sizeof header, f) && strchr(header, '\n') &&
             sscanf(header, "%10u %23s %11s %10u %d %d %u %c", &r->beat, r->state, r->profile,
                    &r->due, &r->index, &r->total, &r->code, &tail) == 7 &&
             fgets(r->name, sizeof r->name, f) && strchr(r->name, '\n') && fgetc(f) == EOF;
    fclose(f);
    r->name[strcspn(r->name, "\r\n")] = 0;
    return ok && r->index >= 0 && r->index <= 34 && r->total >= -1 && r->total <= 34;
}

struct card_text {
    const char *title, *platform, *phase, *hint;
    char invitation[112], countdown[96], position[96];
    int spin;
};

static void status_timer(struct card_text *s, unsigned due, unsigned now, const char *prefix,
                         const char *elapsed)
{
    if (due > now) {
        snprintf(s->countdown, sizeof s->countdown, "%s %u s.", prefix, due - now);
        s->hint = s->countdown;
    } else {
        s->hint = elapsed;
        s->spin = 1;
    }
}

static void describe_status(struct card_text *s, const struct report *r, unsigned now,
                            const char *focus)
{
    const char *phone = *r->name ? r->name : "Smartfon";
    const char *platform = !strcmp(r->profile, "IAP2") ? "CarPlay"
                           : !strcmp(r->profile, "AAP") ? "Android Auto"
                                                        : "";
    const char *retry = "Następna próba najwcześniej za";
    const char *wait_retry = "Czekam na następną próbę.";
    const char *limit = "Na tę próbę zostało";
    const char *wait_result = "Czekam na wynik próby.";
    int missing = !strcmp(r->state, "missing") || r->beat > now;
    const char *state = missing ? "" : r->state;
    int fresh = !missing && now - r->beat <= 30;
    *s = (struct card_text){.title = "Smartfon", .platform = "", .phase = "", .hint = ""};
    if (!strcmp(focus, "image") || !strcmp(focus, "resume") || !strcmp(focus, "background")) {
        /* Focus is confirmed by the bridge. A previous attempt may belong to another phone. */
        if (fresh && (!strcmp(state, "image") || !strcmp(state, "usb"))) {
            s->title = !strcmp(state, "usb") ? "Smartfon przez USB" : phone;
            s->platform = platform;
        }
        if (!strcmp(focus, "background")) {
            s->title = "Android Auto wstrzymane";
            s->platform = "";
            s->phase = "Wróć do Android Auto na ekranie motocykla.";
        } else {
            if (!strcmp(focus, "resume")) {
                s->platform = "";
                s->phase = "Czekam na obraz z Android Auto.";
            } else {
                s->phase = "Czekam na obraz ze smartfona.";
            }
            s->spin = 1;
        }
    } else if (!fresh && !missing) {
        s->title = "Brak nowych informacji";
        snprintf(s->countdown, sizeof s->countdown, "Ostatnia wiadomość z adaptera %u s temu.",
                 now - r->beat);
        s->hint = s->countdown;
    } else if (!strcmp(state, "empty") || !strcmp(state, "pair")) {
        int pair = !strcmp(state, "pair");
        s->title = pair ? "Dodaj smartfon" : "Dodaj pierwszy smartfon";
        if (pair && r->due && r->due <= now) {
            s->title = "Dodawanie smartfonu";
            s->hint = "Czas na dodawanie smartfonu minął.";
            s->spin = 1;
        } else {
            char bluetooth_name[META_VALUE];
            read_metadata("card-bluetooth-name", bluetooth_name);
            s->phase = "Otwórz ustawienia Bluetooth w smartfonie.";
            snprintf(s->invitation, sizeof s->invitation, "Wybierz %s z listy.",
                     !strcmp(bluetooth_name, "-") || !strcmp(bluetooth_name, "other")
                         ? "nazwę adaptera" : bluetooth_name);
            s->hint = s->invitation;
            if (pair && r->due)
                snprintf(s->position, sizeof s->position, "Automatyczne łączenie wróci za %u s.",
                         r->due - now);
            else
                s->spin = 1;
        }
    } else if (!strcmp(state, "dial") || !strcmp(state, "incoming") || !strcmp(state, "channel") ||
               !strcmp(state, "negotiate") || !strcmp(state, "wifi")) {
        s->title = phone;
        s->platform = platform;
        if (!strcmp(state, "dial"))
            s->phase = "Adapter czeka na odpowiedź smartfonu.";
        else if (!strcmp(state, "incoming"))
            s->phase = "Smartfon próbuje się połączyć.";
        else if (!strcmp(state, "channel"))
            s->phase = "Smartfon odpowiedział przez Bluetooth.";
        else if (!strcmp(state, "wifi")) {
            s->phase = "Łączenie CarPlay przez Wi-Fi.";
            s->platform = "";
        } else {
            s->phase = !strcmp(r->profile, "IAP2") ? "Uruchamianie CarPlay."
                       : !strcmp(r->profile, "AAP") ? "Uruchamianie Android Auto."
                                                    : "Trwa łączenie ze smartfonem.";
            s->platform = "";
        }
        status_timer(s, r->due, now, limit, wait_result);
        if (r->index > 0 && r->index <= r->total)
            snprintf(s->position, sizeof s->position, "Smartfon %d z %d", r->index, r->total);
    } else if (!strcmp(state, "first")) {
        s->title = "Pierwsza próba połączenia";
        status_timer(s, r->due, now, "Pierwsza próba najwcześniej za", wait_retry);
    } else if (!strcmp(state, "wired")) {
        s->title = "Smartfon przez USB";
        s->phase = "Uruchamianie CarPlay przez USB.";
        status_timer(s, r->due, now, limit, wait_result);
    } else if (!strcmp(state, "wifi_retry")) {
        s->title = phone;
        s->phase = "CarPlay czeka na połączenie przez Wi-Fi.";
        status_timer(s, r->due, now, "Próba przez Wi-Fi najwcześniej za", wait_retry);
    } else if (!strcmp(state, "failure")) {
        unsigned code = r->code;
        s->phase = failure_message(&code);
        s->title = "Problem z połączeniem";
        if (code >= 110 && (code < 500 || code == 900)) {
            if (*r->name)
                s->title = r->name;
            if (code != 210 && code != 211 && code != 212 && code != 303)
                s->platform = platform;
        }
        snprintf(s->position, sizeof s->position, "Kod DX-%03u", code);
        if (!r->due) {
            s->hint = code == 102 ? "W panelu wybierz ponownie Dodaj telefon."
                                  : "Jeśli problem wraca, podaj kod w zgłoszeniu.";
            s->spin = 1;
        } else if (code == 104 || code == 105) {
            status_timer(s, r->due, now, code == 104 ? "Adapter sprawdzi Bluetooth za"
                                                     : "Adapter sprawdzi Wi-Fi za",
                         "Czekam na wynik sprawdzenia.");
        } else {
            status_timer(s, r->due, now, code == 103 ? "Adapter spróbuje ponownie za" : retry,
                         wait_retry);
        }
    } else if (!strcmp(state, "silent")) {
        s->title = "Smartfony nie odpowiedziały";
        if (r->total > 0)
            snprintf(s->position, sizeof s->position, "Sprawdzone smartfony: %d", r->total);
        if (r->due)
            status_timer(s, r->due, now, retry, wait_retry);
        else {
            s->hint = "Sprawdź Bluetooth w ustawieniach smartfona.";
            s->spin = 1;
        }
    } else if (!strcmp(state, "geometry") || !strcmp(state, "receiver")) {
        s->title = !strcmp(state, "geometry") ? "Zmiana ustawień obrazu" : "Przerwa w łączeniu";
        status_timer(s, r->due, now, retry, wait_retry);
    } else if (!strcmp(state, "image") || !strcmp(state, "usb")) {
        s->title = !strcmp(state, "usb") ? "Smartfon przez USB" : phone;
        s->platform = platform;
        s->phase = "Czekam na obraz ze smartfona.";
        s->spin = 1;
    } else if (!strcmp(state, "idle")) {
        s->title = "Połącz smartfon";
        s->phase = "W ustawieniach Bluetooth wybierz swój adapter.";
        s->spin = 1;
        if (r->total > 0)
            snprintf(s->position, sizeof s->position, "Zapisane smartfony: %d", r->total);
    } else if (!strcmp(state, "start")) {
        s->title = "Przygotowanie połączenia";
        s->spin = 1;
    } else {
        s->title = "Stan połączenia nieznany";
        snprintf(s->countdown, sizeof s->countdown, "Adapter działa od %u s.", now);
        s->hint = s->countdown;
    }
    if (fresh && (!strcmp(state, "dial") || !strcmp(state, "silent") || !strcmp(state, "idle")) &&
        strcmp(focus, "image") && strcmp(focus, "resume") && strcmp(focus, "background")) {
        char name[META_VALUE];
        read_metadata("card-bluetooth-name", name);
        snprintf(s->invitation, sizeof s->invitation, "Nowy smartfon? W Bluetooth wybierz %s.",
                 !strcmp(name, "-") || !strcmp(name, "other") ? "adapter" : name);
        s->phase = s->invitation;
    }
}

static int draw_status(const struct report *r, unsigned now, const char *focus, unsigned elapsed_ms)
{
    struct card_text s;
    describe_status(&s, r, now, focus);
    const char *digits = getenv("DEXTEND_PAIR_DIGITS");
    int comparison = digits && strlen(digits) == 6 && strspn(digits, "0123456789") == 6 &&
                     !strcmp(focus, "waiting") && strcmp(r->state, "usb") && strcmp(r->state, "wired");
    if (comparison) {
        s.title = !strcmp(r->state, "empty") ? "Dodaj pierwszy smartfon" : "Dodaj smartfon";
        s.platform = "";
        s.phase = digits;
        s.hint = "Jeśli kod się zgadza, potwierdź na smartfonie.";
        s.spin = 1;
        if (strcmp(r->state, "pair"))
            s.position[0] = 0;
    }
    line(16, 199, 432, 0, s.title);
    int y = 241;
    if (*s.platform) {
        line(16, y, 448, 1, s.platform);
        y += 24;
    }
    if (*s.phase) {
        line(16, y, 448, comparison ? 0 : 1, s.phase);
        y += comparison ? 35 : 24;
    }
    if (*s.hint) {
        line(16, y, 448, 1, s.hint);
        y += 24;
    }
    if (*s.position)
        line(16, y, 448, 1, s.position);
    if (s.spin)
        activity_bar(elapsed_ms);
    return s.spin;
}

#include "card-format.h"
#include "card-encode.h"

int main(int argc, char **argv)
{
    /* Called with the asset directory, runtime directory and confirmed focus. */
    if (argc < 4 || argc > 5 || chdir(argv[2]) || !read_assets(argv[1]))
        return 2;
    struct report report = {0};
    struct timespec ts;
    if (clock_gettime(CLOCK_BOOTTIME, &ts))
        return 2;
    if (!read_report(&report) || report.beat > (unsigned)ts.tv_sec) {
        memset(&report, 0, sizeof report);
        strcpy(report.state, "missing");
    }
    unsigned elapsed_ms = (unsigned)(ts.tv_sec % 1920) * 1000 + ts.tv_nsec / 1000000;
    int animated = draw_status(&report, (unsigned)ts.tv_sec, argv[3], elapsed_ms);
    draw_metadata("/etc/software_version");
    if (argc == 5 && !strcmp(argv[4], "--yuv"))
        return fwrite(canvas, 1, sizeof canvas, stdout) == sizeof canvas ? 0 : 2;
    int result = encode_card();
    if (result < 0 && read_assets(argv[1])) {
        /* Abbreviate the expensive device title before sacrificing live status. */
        strcpy(report.name, "Smartfon");
        draw_status(&report, (unsigned)ts.tv_sec, argv[3], elapsed_ms);
        draw_metadata("/etc/software_version");
        result = encode_card();
    }
    if (result != 1)
        return 2;
    return animated && argc == 5 && !strcmp(argv[4], "--worker") ? CARD_ANIMATED : 0;
}

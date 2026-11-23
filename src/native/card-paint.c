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
                      int elide, int before_spinner)
{
    const char *end = str + strlen(str);
    if (before_spinner && end > str && end[-1] == '.')
        --end;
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

static int line(int x, int y, int right, unsigned face, const char *str, int before_spinner)
{
    return paint_line(x, y, right, face, str, 235, 1, before_spinner);
}

static void circle(int x, int y, unsigned tick)
{
    static const int points[][2] = {{0, -5}, {4, -4}, {5, 0},  {4, 4},
                                    {0, 5},  {-4, 4}, {-5, 0}, {-4, -4}};
    for (unsigned i = 0; i < 8; i++) {
        int px = x + points[i][0], py = y + points[i][1];
        unsigned char luma = (unsigned char)(80 + ((i + 8 - (tick % 8)) % 8) * 21);
        for (int j = -1; j <= 1; j++)
            for (int k = -1; k <= 1; k++)
                canvas[(py + j) * W + px + k] = luma;
    }
}

struct failure {
    unsigned code;
    const char *message;
};
static const struct failure failures[] = {{101, "Lista urządzeń niedostępna."},
                                          {102, "Nie udało się włączyć wykrywalności."},
                                          {103, "Nie udało się uruchomić nasłuchu."},
                                          {104, "Bluetooth niedostępny."},
                                          {105, "Wi-Fi niedostępne."},
                                          {110, "Nie rozpoczęto próby Bluetooth."},
                                          {111, "Błąd uwierzytelnienia Bluetooth."},
                                          {112, "Błąd inicjalizacji Bluetooth."},
                                          {113, "Usługa Bluetooth zgłosiła błąd."},
                                          {200, "Upłynął czas próby."},
                                          {201, "Telefon nie otworzył kanału na czas."},
                                          {202, "Sesja nie była gotowa na czas."},
                                          {210, "Przerwano zestawianie CarPlay."},
                                          {211, "CarPlay nie przeszedł do Wi-Fi na czas."},
                                          {212, "Przerwano etap Bluetooth CarPlay."},
                                          {301, "Odbiornik zakończył pracę."},
                                          {302, "Odbiornik wymaga wznowienia."},
                                          {303, "Nie uruchomiono odbiornika CarPlay."},
                                          {401, "Brak klatki startowej obrazu."},
                                          {402, "Strumień obrazu przestał odpowiadać."},
                                          {403, "Nieobsługiwany format obrazu."},
                                          {501, "Brak potwierdzenia odbioru obrazu."},
                                          {502, "Brak potwierdzenia końca wideo."},
                                          {503, "System motocykla nie odpowiedział."},
                                          {504, "Nie otwarto połączenia z motocyklem."},
                                          {505, "Błąd odczytu z motocykla."},
                                          {506, "Błąd komunikacji z motocyklem."},
                                          {900, "Przyczyna nieznana."}};
static const char *failure_message(unsigned *code)
{
    for (size_t i = 0; i < sizeof failures / sizeof failures[0]; i++)
        if (failures[i].code == *code)
            return failures[i].message;
    *code = 900;
    return "Przyczyna nieznana.";
}

enum { META_VALUE = 64, META_LEFT = 444, META_RIGHT = 624, META_FACE = 2 };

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
    char revision[META_VALUE], firmware[META_VALUE], version[META_VALUE];
    read_metadata("card-revision", revision);
    read_metadata(firmware_file, firmware);
    read_metadata("waiting-version", version);
    struct row {
        const char *label, *value;
        int stacked;
    } rows[] = {
        {"Rewizja", revision, 0}, {"Firmware", firmware, 0},
        {"Dextend", version, 0}, {"Instrukcja", "getdextend.com", 0},
    };
    const size_t count = sizeof rows / sizeof rows[0];
    int label_width = 0;
    for (size_t i = 0; i < count; i++) {
        int w = metadata_width(rows[i].label);
        if (w > label_width)
            label_width = w;
    }
    int value_x = META_LEFT + label_width + 12;
    int height = 0;
    for (size_t i = 0; i < count; i++) {
        rows[i].stacked = metadata_width(rows[i].value) > META_RIGHT - value_x;
        height += 27 + 13 * rows[i].stacked;
    }
    /* Center the block between the QR and lower bezel, including expanded rows. */
    int y = 284 - height / 2;
    for (size_t i = 0; i < count; i++) {
        memset(canvas + y * W + META_LEFT, 47, META_RIGHT - META_LEFT);
        paint_line(META_LEFT, y + 6, META_RIGHT, META_FACE, rows[i].label, 168, 0, 0);
        int x = rows[i].stacked ? META_LEFT : value_x;
        int value_y = y + 6 + 13 * rows[i].stacked;
        paint_line(x, value_y, META_RIGHT, META_FACE, rows[i].value, 235,
                   metadata_width(rows[i].value) > META_RIGHT - x, 0);
        y += 27 + 13 * rows[i].stacked;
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

static void draw_status(struct report *r, unsigned now, const char *focus)
{
    const char *state = r->state, *title = *r->name ? r->name : "Urządzenie", *clock = NULL;
    const char *sys = !strcmp(r->profile, "IAP2")   ? "CarPlay"
                      : !strcmp(r->profile, "AAP")  ? "Android Auto"
                      : !strcmp(r->profile, "AUTO") ? "Platforma nieznana"
                                                    : "";
    const char *phase = "", *hint = "";
    char msg[128], detail[128], position[48] = "";
    int spin = 0;
    if (!strcmp(focus, "image")) {
        phase = "Czekam na obraz telefonu.";
        spin = 1;
    } else if (!strcmp(focus, "background") || !strcmp(focus, "resume")) {
        phase = !strcmp(focus, "background") ? "Wróć do Android Auto."
                                             : "Czekam na obraz po wznowieniu.";
        sys = "Android Auto";
        spin = 1;
    } else if (!strcmp(state, "missing")) {
        title = "Stan połączenia";
        phase = "Brak danych o ostatnim połączeniu";
        snprintf(detail, sizeof detail, "Czas pracy adaptera: %u s", now);
        hint = detail;
    } else if (now - r->beat > 30) {
        phase = "Brak danych o ostatnim połączeniu";
        snprintf(detail, sizeof detail, "Ostatnia informacja z adaptera %u s temu.", now - r->beat);
        hint = detail;
    } else if (!strcmp(state, "empty")) {
        title = "Brak sparowanych urządzeń";
        phase = "Wybierz adapter w Bluetooth telefonu.";
        spin = 1;
    } else if (!strcmp(state, "pair")) {
        title = "Dodaj telefon";
        phase = "Wybierz adapter w Bluetooth telefonu.";
        clock = "Powrót do kolejki za";
    } else if (!strcmp(state, "dial") || !strcmp(state, "incoming") || !strcmp(state, "channel") ||
               !strcmp(state, "negotiate") || !strcmp(state, "wifi")) {
        if (!strcmp(state, "incoming"))
            phase = "Telefon rozpoczął połączenie.";
        clock = (!strcmp(state, "dial") || !strcmp(state, "incoming")) ? "Czas na odpowiedź"
                : !strcmp(state, "channel")                            ? "Czas na otwarcie kanału"
                : !strcmp(state, "wifi") ? "Czas na przejście do Wi-Fi"
                                         : "Czas na zestawienie sesji";
        if (r->index && r->total >= r->index)
            snprintf(position, sizeof position, "Urządzenie %d z %d", r->index, r->total);
    } else if (!strcmp(state, "first") || !strcmp(state, "wired") || !strcmp(state, "wifi_retry")) {
        if (!strcmp(state, "wired")) {
            title = "Telefon przez USB";
            sys = "CarPlay";
        } else if (!strcmp(state, "first"))
            title = "Wybór urządzenia";
        clock = !strcmp(state, "wired")        ? "Czas na zestawienie sesji"
                : !strcmp(state, "wifi_retry") ? "Kolejna próba Wi-Fi najwcześniej za"
                                               : "Pierwsza próba najwcześniej za";
    } else if (!strcmp(state, "failure") || !strcmp(state, "silent")) {
        if (!strcmp(state, "silent")) {
            title = "Kolejka urządzeń";
            phase = "Żadne zapisane urządzenie nie odpowiedziało.";
            if (r->total > 0)
                snprintf(position, sizeof position, "Sprawdzono %d z %d", r->total, r->total);
            spin = !r->due;
        } else {
            if (!*r->name)
                title = "Stan połączenia";
            const char *reason = failure_message(&r->code);
            snprintf(msg, sizeof msg, "DX-%03u · %s", r->code, reason);
            phase = msg;
        }
        if (r->due)
            clock = r->code == 103                     ? "Ponowienie nasłuchu za"
                    : r->code == 104 || r->code == 105 ? "Sprawdzenie radia za"
                    : r->code == 303                   ? "Ponowny start najwcześniej za"
                                                       : "Kolejna próba najwcześniej za";
        else {
            hint = r->code == 101 ? "Liczba urządzeń nieznana."
                 : r->code == 102 ? "Otwórz parowanie ponownie."
                                  : "Czekam na dalsze informacje.";
            spin = 1;
        }
    } else if (!strcmp(state, "geometry") || !strcmp(state, "receiver")) {
        phase = !strcmp(state, "geometry") ? "Zmieniam ustawienia obrazu." : "Czekam na odbiornik.";
        if (r->due)
            clock = "Wznowienie najwcześniej za";
        else
            spin = 1;
    } else if (!strcmp(state, "image") || !strcmp(state, "usb")) {
        if (!strcmp(state, "usb"))
            title = "Telefon przez USB";
        phase = "Czekam na obraz telefonu.";
        spin = 1;
    } else if (!strcmp(state, "idle")) {
        title = "Brak aktywnej próby";
        phase = "Możesz połączyć się z telefonu.";
        spin = 1;
        if (r->total > 0)
            snprintf(position, sizeof position, "Sparowane urządzenia: %d", r->total);
    } else {
        title = "Uruchamianie adaptera";
        phase = "Czekam na dane połączenia.";
        spin = 1;
    }
    if (clock) {
        if (r->due > now)
            snprintf(detail, sizeof detail, "%s %u s", clock, r->due - now);
        else {
            snprintf(detail, sizeof detail, "%s",
                     (!strcmp(state, "failure") || !strcmp(state, "silent"))
                         ? "Czekam na rozpoczęcie próby."
                         : "Czekam na wynik.");
            spin = 1;
        }
        hint = detail;
    }
    line(16, 222, 432, 0, title, 0);
    if (*sys)
        line(16, 252, 432, 1, sys, 0);
    int y = *sys ? 290 : 271, end = 16;
    if (*phase) {
        end = line(16, y, 420, 1, phase, spin && !*hint);
        y += 21;
    }
    if (*hint) {
        end = line(16, y, 420, 1, hint, spin);
        y += 21;
    }
    if (spin)
        circle(end + 9, y - 10, now);
    if (*position)
        line(16, y, 432, 1, position, 0);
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
    draw_status(&report, (unsigned)ts.tv_sec, argv[3]);
    draw_metadata("/etc/software_version");
    if (argc == 5 && !strcmp(argv[4], "--yuv"))
        return fwrite(canvas, 1, sizeof canvas, stdout) == sizeof canvas ? 0 : 2;
    int result = encode_card();
    if (result < 0 && read_assets(argv[1])) {
        /* Abbreviate the expensive device title before sacrificing live status. */
        strcpy(report.name, "Urządzenie");
        draw_status(&report, (unsigned)ts.tv_sec, argv[3]);
        draw_metadata("/etc/software_version");
        result = encode_card();
    }
    return result == 1 ? 0 : 2;
}

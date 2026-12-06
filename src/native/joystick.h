/* Dextend | Developed by Overev. Saved mode and actions in panel gesture order. */
#ifndef DEXTEND_JOYSTICK_H
#define DEXTEND_JOYSTICK_H
#include <stdio.h>
#include <string.h>
#define JOYSTICK_FILE "/etc/yamaha-sdl/joystick-map"
#define JOYSTICK_DEFAULT "D01234567"
static inline int joystick_valid(const char *s)
{
    if (strlen(s) != 9 || (s[0] != 'D' && s[0] != 'C'))
        return 0;
    for (unsigned i = 1; i <= 8; ++i)
        if (s[i] < '0' || s[i] > '7')
            return 0;
    return strchr(s + 1, '6') && strchr(s + 1, '7');
}
static inline void joystick_read(const char *path, char out[10])
{
    strcpy(out, JOYSTICK_DEFAULT);
    FILE *f = fopen(path, "rb");
    if (!f) return;
    char raw[11] = {0};
    if (fread(raw, 1, 10, f) == 9 && joystick_valid(raw))
        memcpy(out, raw, 10);
    fclose(f);
}
#endif

/* Dextend | Developed by Overev. Shared language preference for panel and card. */
#ifndef DEXTEND_UI_LANGUAGE_H
#define DEXTEND_UI_LANGUAGE_H
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define UI_LANGUAGE_FILE "/etc/yamaha-sdl/ui-language"
#define UI_LANGUAGE_MAX 5

static inline const char *ui_language_code(const char *value)
{
    static const char *const codes[] = {"pl", "en", "de", "fr", "es", "pt-BR", "it", "cs"};
    for (size_t i = 0; i < sizeof codes / sizeof codes[0]; ++i)
        if (!strcmp(value, codes[i]))
            return codes[i];
    return NULL;
}

static inline const char *ui_language_read(const char *path)
{
    char value[UI_LANGUAGE_MAX + 2] = {0};
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0)
        return "pl";
    ssize_t n = read(fd, value, sizeof value);
    close(fd);
    if (n <= 0 || n > UI_LANGUAGE_MAX || memchr(value, 0, (size_t)n))
        return "pl";
    const char *code = ui_language_code(value);
    return code ? code : "pl";
}
static inline const char *ui_language_current(void)
{
    const char *path = UI_LANGUAGE_FILE;
#ifdef DEXTEND_CARD_TEST
    const char *fixture = getenv("DEXTEND_CARD_LANGUAGE");
    if (fixture)
        path = fixture;
#endif
    return ui_language_read(path);
}
#endif

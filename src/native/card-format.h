/* Dextend | Developed by Overev. Shared encoding and publication bounds. */
#define CARD_TOP_BYTES 16782u
#define CARD_LIMIT 40000u
#define CARD_ANIMATED 3
#define CARD_ACTIVITY_INTERVAL_MS 500u


/* The original Polish top is also the size budget for every localized top. */
static inline size_t card_read_top(const char *assets, const char *language,
                                   unsigned char out[CARD_TOP_BYTES])
{
    if (!strcmp(language, "pl"))
        return 0;
    char path[512];
    if (snprintf(path, sizeof path, "%s/card-headings/%s.bin", assets, language) >=
        (int)sizeof path)
        return 0;
    FILE *f = fopen(path, "rb");
    if (!f)
        return 0;
    size_t n = fread(out, 1, CARD_TOP_BYTES, f);
    if (fgetc(f) != EOF || ferror(f))
        n = 0;
    fclose(f);
    return n;
}

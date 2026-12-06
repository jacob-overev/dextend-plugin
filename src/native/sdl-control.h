/* Dextend | Developed by Overev | https://overev.com/ */
#ifndef DEXTEND_SDL_CONTROL_H
#define DEXTEND_SDL_CONTROL_H

/* BSON control documents in SDL 5. Numeric fields are little endian. */
struct sdl_tags {
    uint32_t hash, width, height;
    uint64_t mtu;
    int has_hash, has_mtu, has_width, has_height;
    int has_video_transports, primary_video;
    const char *codec, *protocol, *version;
};

static uint32_t bson_u32(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void bson_put32(unsigned char *p, uint32_t n)
{
    for (unsigned i = 0; i < 4; i++)
        p[i] = (unsigned char)(n >> (i * 8));
}

/* SDL 5.1+ lists preferred transport IDs in a BSON array of int32. */
static int read_video_transports(const unsigned char *p, size_t n, struct sdl_tags *tags)
{
    const unsigned char *end = p + n - 1;
    p += 4;
    tags->has_video_transports = 1;
    while (p < end) {
        if (*p++ != 16)
            return 0;
        p = memchr(p, 0, (size_t)(end - p));
        if (!p)
            return 0;
        p++;
        if (end - p < 4)
            return 0;
        if (bson_u32(p) == 1)
            tags->primary_video = 1;
        p += 4;
    }
    return p == end;
}

static int sdl_read_tags(const unsigned char *p, size_t n, struct sdl_tags *tags)
{
    if (n < 5 || bson_u32(p) != n || p[n - 1])
        return 0;
    const unsigned char *end = p + n - 1;
    p += 4;
    while (p < end) {
        unsigned type = *p++;
        const char *key = (const char *)p;
        p = memchr(p, 0, (size_t)(end - p));
        if (!p)
            return 0;
        p++;
        if ((!strcmp(key, "videoServiceTransports") && type != 4) ||
            ((!strcmp(key, "hashId") || !strcmp(key, "width") || !strcmp(key, "height")) && type != 16) ||
            (!strcmp(key, "mtu") && type != 16 && type != 18) ||
            ((!strcmp(key, "protocolVersion") || !strcmp(key, "videoProtocol") ||
              !strcmp(key, "videoCodec")) && type != 2))
            return 0;
        size_t left = (size_t)(end - p), size;
        if (type == 2 || type == 3 || type == 4) {
            if (left < 4)
                return 0;
            size = bson_u32(p);
            if (type == 2) {
                if (!size || size > left - 4 || p[3 + size] || memchr(p + 4, 0, size - 1))
                    return 0;
                if (!strcmp(key, "videoCodec"))
                    tags->codec = (const char *)p + 4;
                if (!strcmp(key, "videoProtocol"))
                    tags->protocol = (const char *)p + 4;
                if (!strcmp(key, "protocolVersion"))
                    tags->version = (const char *)p + 4;
                size += 4;
            } else if (size < 5 || size > left || p[size - 1])
                return 0;
            else if (!strcmp(key, "videoServiceTransports") && !read_video_transports(p, size, tags))
                return 0;
        } else if (type == 16 || type == 18) {
            size = type == 16 ? 4 : 8;
            if (left < size)
                return 0;
            uint32_t low = bson_u32(p);
            if (!strcmp(key, "mtu")) {
                if (size == 4 && low > INT32_MAX)
                    return 0;
                tags->has_mtu = 1;
                tags->mtu = low;
                if (size == 8)
                    tags->mtu |= (uint64_t)bson_u32(p + 4) << 32;
            } else if (!strcmp(key, "hashId") && size == 4) {
                tags->has_hash = 1;
                tags->hash = low;
            } else if (!strcmp(key, "width") && size == 4) {
                tags->has_width = 1;
                tags->width = low;
            } else if (!strcmp(key, "height") && size == 4) {
                tags->has_height = 1;
                tags->height = low;
            }
        } else if (type == 8)
            size = 1;
        else if (type == 10)
            size = 0;
        else if (type == 1 || type == 9)
            size = 8;
        else
            return 0;
        if (size > left)
            return 0;
        p += size;
    }
    return 1;
}

/* The caller allocates space for the known SDL control schema. */
static unsigned char *bson_field(unsigned char *p, unsigned type, const char *key)
{
    size_t n = strlen(key) + 1;
    *p++ = (unsigned char)type;
    memcpy(p, key, n);
    return p + n;
}

static unsigned char *bson_int(unsigned char *p, const char *key, uint32_t value)
{
    p = bson_field(p, 16, key);
    bson_put32(p, value);
    return p + 4;
}

static unsigned char *bson_string(unsigned char *p, const char *key, const char *value)
{
    size_t n = strlen(value) + 1;
    p = bson_field(p, 2, key);
    bson_put32(p, (uint32_t)n);
    memcpy(p + 4, value, n);
    return p + 4 + n;
}

static size_t bson_finish(unsigned char *doc, unsigned char *end)
{
    *end++ = 0;
    size_t length = (size_t)(end - doc);
    bson_put32(doc, (uint32_t)length);
    return length;
}
#endif

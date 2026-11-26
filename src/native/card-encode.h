/* Dextend | Developed by Overev.
 * A constrained I-picture writer for the two lower slices of the shipped 640x360 card.
 * H.264 clauses 7.3, 8.3.1, 8.5 and 9.2. No inter prediction or decoder history. */
#define AU_LIMIT 131072u
struct bitstream {
    unsigned char bytes[AU_LIMIT];
    unsigned pos;
};
static int bits(struct bitstream *b, unsigned value, unsigned width)
{
    if (width > 24 || width > sizeof(b->bytes) * 8 - b->pos)
        return 0;
    for (unsigned i = width; i; i--, b->pos++)
        b->bytes[b->pos / 8] |= ((value >> (i - 1)) & 1u) << (7 - (b->pos % 8));
    return 1;
}
static int ue(struct bitstream *b, unsigned value)
{
    unsigned len = 0;
    for (unsigned n = value + 1; n > 1; n >>= 1)
        ++len;
    return bits(b, 0, len) && bits(b, value + 1, len + 1);
}
#include "card-vlc.h"
static int vlc(struct bitstream *b, unsigned token)
{
    return token && bits(b, token >> 5, token & 31);
}
static unsigned coeff_group(unsigned nc) { return nc < 2 ? 0 : nc < 4 ? 1 : nc < 8 ? 2 : 3; }
/* H.264 9.2.2. The caller provides nonzero coefficients in reverse scan order. */
static int residual(struct bitstream *b, const int block[16], unsigned nc)
{
    static const unsigned scan[16] = {0, 1, 4, 8, 5, 2, 3, 6, 9, 12, 13, 10, 7, 11, 14, 15};
    static const unsigned zero_token[4] = {33, 98, 484, 102};
    int value[16], pos[16], total = 0, trailing = 0;
    for (int i = 15; i >= 0; i--)
        if (block[scan[i]]) {
            pos[total] = i;
            value[total++] = block[scan[i]];
        }
    unsigned group = coeff_group(nc);
    if (!total)
        return vlc(b, zero_token[group]) ? 0 : -1;
    while (trailing < total && trailing < 3 && abs(value[trailing]) == 1)
        trailing++;
    if (!vlc(b, coeff_tokens[group][total - 1][trailing]))
        return -1;
    for (int k = 0; k < trailing; k++)
        if (!bits(b, value[k] < 0, 1))
            return -1;
    unsigned suffix = total > 10 && trailing < 3;
    for (int k = trailing; k < total; k++) {
        unsigned magnitude = (unsigned)abs(value[k]);
        unsigned code = 2 * (magnitude - 1) + (value[k] < 0);
        if (k == trailing && trailing < 3)
            code -= 2;
        unsigned prefix = code >> suffix;
        if (prefix < 14 || (prefix == 14 && suffix)) {
            if (!bits(b, 1, prefix + 1) || !bits(b, code & ((1u << suffix) - 1), suffix))
                return -1;
        } else if (!suffix && code < 30) {
            if (!bits(b, 1, 15) || !bits(b, code - 14, 4))
                return -1;
        } else {
            unsigned escape = code - (15u << suffix) - (!suffix ? 15 : 0);
            if (escape > 4095 || !bits(b, 1, 16) || !bits(b, escape, 12))
                return -1;
        }
        if (!suffix)
            suffix = 1;
        if (suffix < 6 && magnitude > (3u << (suffix - 1)))
            suffix++;
    }
    int zeros = pos[0] + 1 - total;
    if (total < 16 && !vlc(b, zeros_tokens[total - 1][zeros]))
        return -1;
    for (int i = 0; i + 1 < total && zeros; i++) {
        int run = pos[i] - pos[i + 1] - 1;
        if (!vlc(b, run_tokens[zeros > 6 ? 6 : zeros - 1][run]))
            return -1;
        zeros -= run;
    }
    return total;
}
static void transform(int *a, int step, int inverse)
{
    int a0 = a[0], a1 = a[step], a2 = a[2 * step], a3 = a[3 * step];
    if (inverse) {
        int even = a0 + a2, odd = a0 - a2, low = (a1 >> 1) - a3, high = a1 + (a3 >> 1);
        a[0] = even + high;
        a[step] = odd + low;
        a[2 * step] = odd - low;
        a[3 * step] = even - high;
    } else {
        int even = a0 + a3, odd = a1 + a2, low = a1 - a2, high = a0 - a3;
        a[0] = even + odd;
        a[step] = 2 * high + low;
        a[2 * step] = even - odd;
        a[3 * step] = high - 2 * low;
    }
}
static unsigned sample(int plane, int x, int y)
{
    if (!plane)
        return canvas[(y < H ? y : H - 1) * W + x];
    int height = H / 2;
    return canvas[W * H + (plane - 1) * W * H / 4 + (y < height ? y : height - 1) * (W / 2) + x];
}
/* Keep strongly colored photograph details in native I_PCM samples. */
static int preserve_chroma(int x, int y)
{
    if (y == 336 && x < 432) {
        for (int i = 0; i < 8; i++)
            if (sample(2, x / 2 + i, 170) == 203)
                return 1;
    }
    return abs((int)sample(2, x / 2 + 4, y / 2 + 4) - 128) > 14;
}
/* Oversized cards omit the smallest AC coefficients on a retry. */
static int compact_residuals;
static unsigned char decoded[176][W], counts[44][W / 4];
static int encode_mb(struct bitstream *b, int x, int y, int slice_y)
{
    int local = y - 192;
    if (preserve_chroma(x, y)) {
        if (!ue(b, 25) || !bits(b, 0, (8 - b->pos % 8) % 8))
            return 0;
        for (int plane = 0; plane < 3; plane++) {
            int side = plane ? 8 : 16, step = plane ? 2 : 1;
            for (int j = 0; j < side; j++)
                for (int i = 0; i < side; i++) {
                    unsigned val = sample(plane, x / step + i, y / step + j);
                    if (!bits(b, val, 8))
                        return 0;
                    if (!plane)
                        decoded[local + j][x + i] = (unsigned char)val;
                }
        }
        for (int j = 0; j < 4; j++)
            memset(&counts[local / 4 + j][x / 4], 16, 4);
        return 1;
    }
    /* Sixteen predicted DC modes, chroma DC, luma CBP 15, unchanged QP. */
    if (!ue(b, 0) || !bits(b, 65535, 16) || !ue(b, 0) || !ue(b, 2) || !ue(b, 0))
        return 0;
    for (int k = 0; k < 16; k++) {
        int bx = x + (k & 1) * 4 + ((k >> 2) & 1) * 8,
            by = local + ((k >> 1) & 1) * 4 + ((k >> 3) & 1) * 8;
        int left = bx > 0, top = by > slice_y - 192, sum = 0;
        for (int j = 0; j < 4; j++) {
            if (left)
                sum += decoded[by + j][bx - 1];
            if (top)
                sum += decoded[by - 1][bx + j];
        }
        int edges = left + top;
        int pred = edges ? (sum + 2 * edges) / (4 * edges) : 128;
        int levels[16], recon[16];
        for (int j = 0; j < 4; j++)
            for (int i = 0; i < 4; i++)
                levels[4 * j + i] = (int)sample(0, bx + i, 192 + by + j) - pred;
        for (int j = 0; j < 4; j++)
            transform(levels + 4 * j, 1, 0);
        for (int i = 0; i < 4; i++)
            transform(levels + i, 4, 0);
        /* Baseline 4x4 quantisation, QP 24 and the default scaling list. */
        static const int scale[] = {13107, 8066, 5243}, inverse_scale[] = {160, 208, 256};
        for (int i = 0; i < 16; i++) {
            unsigned parity = (i & 1) + ((i >> 2) & 1);
            int coef = levels[i];
            int level = (abs(coef) * scale[parity] + (1 << 18)) >> 19;
            if (compact_residuals && i && level == 1)
                level = 0;
            levels[i] = coef < 0 ? -level : level;
            recon[i] = levels[i] * inverse_scale[parity];
        }
        for (int j = 0; j < 4; j++)
            transform(recon + 4 * j, 1, 1);
        for (int i = 0; i < 4; i++)
            transform(recon + i, 4, 1);
        unsigned nc = 0;
        if (left)
            nc += counts[by / 4][bx / 4 - 1];
        if (top)
            nc += counts[by / 4 - 1][bx / 4];
        if (edges == 2)
            nc = (nc + 1) / 2;
        int total = residual(b, levels, nc);
        if (total < 0)
            return 0;
        counts[by / 4][bx / 4] = (unsigned char)total;
        for (int j = 0; j < 4; j++)
            for (int i = 0; i < 4; i++) {
                int v = pred + ((recon[4 * j + i] + 32) >> 6);
                decoded[by + j][bx + i] = (unsigned char)(v < 0 ? 0 : v > 255 ? 255 : v);
            }
    }
    return 1;
}
static int lower_slice(unsigned char *au, size_t *size, unsigned first, unsigned end)
{
    static struct bitstream b;
    memset(&b, 0, sizeof b);
    if (!ue(&b, first) || !ue(&b, 7) || !ue(&b, 0) || !bits(&b, 0, 4) || !ue(&b, 0) ||
        !bits(&b, 0, 2) || !ue(&b, 11) || !ue(&b, 2) || !ue(&b, 0) || !ue(&b, 0))
        return 0;
    for (unsigned mb = first; mb < end; mb++)
        if (!encode_mb(&b, (mb % 40) * 16, (mb / 40) * 16, (first / 40) * 16))
            return 0;
    if (!bits(&b, 1, 1) || !bits(&b, 0, (8 - b.pos % 8) % 8) || *size > AU_LIMIT - 5)
        return 0;
    memcpy(au + *size, "\0\0\0\1\x65", 5);
    *size += 5;
    unsigned zeros = 0;
    for (unsigned i = 0; i < b.pos / 8; i++) {
        unsigned char v = b.bytes[i];
        if (zeros == 2 && v <= 3) {
            if (*size >= AU_LIMIT)
                return 0;
            au[(*size)++] = 3;
            zeros = 0;
        }
        if (*size >= AU_LIMIT)
            return 0;
        au[(*size)++] = v;
        zeros = v ? 0 : zeros + 1;
    }
    return 1;
}
static int encode_card(const unsigned char *top, size_t size)
{
    static unsigned char au[AU_LIMIT];
    if (size) {
        memcpy(au, top, size);
    } else {
        FILE *f = fopen("card-top.bin", "rb");
        if (!f)
            return 0;
        size = fread(au, 1, CARD_TOP_BYTES, f);
        int ok = size == CARD_TOP_BYTES && fgetc(f) == EOF && !ferror(f);
        fclose(f);
        if (!ok)
            return 0;
    }
    if (!lower_slice(au, &size, 480, 680) || !lower_slice(au, &size, 680, 920))
        return 0;
    if (size > CARD_LIMIT)
        return -1;
    return fwrite(au, 1, size, stdout) == size && !fflush(stdout);
}

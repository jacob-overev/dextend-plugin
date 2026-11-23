/* Dextend | Developed by Overev. Verify one independently decodable access unit. */
#include <codec_api.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <unistd.h>

/* The decoder uses ordinary new/delete. A failed allocation terminates this
   short-lived checker and leaves the waiting card on screen. */
void *operator new(size_t n) {
    void *p = malloc(n ? n : 1);
    if (!p) _exit(2);
    return p;
}
void operator delete(void *p) noexcept { free(p); }
void operator delete(void *p, size_t) noexcept { free(p); }
void *operator new[](size_t n) { return ::operator new(n); }
void operator delete[](void *p) noexcept { free(p); }

/* Compare local means so low-contrast night artwork counts while isolated noisy
   pixels near black do not. A tile is 4x4 luma samples (2x2 for 4:2:0 chroma). */
static bool visible_plane(const unsigned char *plane, int stride, int w, int h, bool chroma)
{
    const int tile = chroma ? 2 : 4, count = tile * tile - 2;
    int low = INT_MAX, high = 0;
    for (int y = 0; y + tile <= h; y += tile) {
        for (int x = 0; x + tile <= w; x += tile) {
            int sum = 0, darkest = 255, lightest = 0;
            for (int row = 0; row < tile; ++row) {
                for (int col = 0; col < tile; ++col) {
                    int sample = plane[(y + row) * stride + x + col];
                    sum += sample;
                    if (sample < darkest) darkest = sample;
                    if (sample > lightest) lightest = sample;
                }
            }
            sum -= darkest + lightest;
            if (sum < low) low = sum;
            if (sum > high) high = sum;
            if (high - low >= 2 * count ||
                (chroma ? abs(sum - 128 * count) > 8 * count : sum > 24 * count))
                return true;
        }
    }
    return false;
}

int main()
{
    alarm(2);
    const struct rlimit memory = {64 * 1024 * 1024, 64 * 1024 * 1024};
    if (setrlimit(RLIMIT_AS, &memory)) return 2;
    static unsigned char packet[480 * 1024];
    size_t size = fread(packet, 1, sizeof packet, stdin);
    if (!size || ferror(stdin) || fgetc(stdin) != EOF) return 2;
    ISVCDecoder *decoder = NULL;
    SDecodingParam params = {};
    params.eEcActiveIdc = ERROR_CON_DISABLE;
    params.sVideoProperty.eVideoBsType = VIDEO_BITSTREAM_AVC;
    if (WelsCreateDecoder(&decoder) || decoder->Initialize(&params)) return 2;
    unsigned char *planes[3] = {};
    SBufferInfo info = {};
    if (decoder->DecodeFrameNoDelay(packet, (int)size, planes, &info) != dsErrorFree) return 2;
    if (!info.iBufferStatus && decoder->FlushFrame(planes, &info) != dsErrorFree) return 2;
    const SSysMEMBuffer &buf = info.UsrData.sSystemBuffer;
    if (info.iBufferStatus != 1 || buf.iFormat != videoFormatI420 ||
        buf.iWidth <= 0 || buf.iHeight <= 0 || buf.iWidth > 1024 || buf.iHeight > 768)
        return 2;
    for (int i = 0; i < 3; ++i) {
        int shift = i != 0;
        if (!planes[i] || buf.iStride[shift] < (buf.iWidth >> shift)) return 2;
        if (visible_plane(planes[i], buf.iStride[shift], buf.iWidth >> shift,
                          buf.iHeight >> shift, shift)) return 0;
    }
    return 1;
}

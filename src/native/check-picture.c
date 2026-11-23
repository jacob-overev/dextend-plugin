/* Dextend | Developed by Overev. Check one independent phone picture on stdin. */
#include <libavcodec/avcodec.h>
#include <stdio.h>
#include <unistd.h>

int main(void)
{
    alarm(2);
    const int limit = 480 * 1024;
    AVPacket *pkt = av_packet_alloc();
    AVFrame *frame = av_frame_alloc();
    const AVCodec *codec = avcodec_find_decoder(AV_CODEC_ID_H264);
    AVCodecContext *ctx = avcodec_alloc_context3(codec);
    if (!ctx || !frame || !pkt || av_new_packet(pkt, limit) < 0) return 2;
    size_t n = fread(pkt->data, 1, limit, stdin);
    if (!n || ferror(stdin) || fgetc(stdin) != EOF) return 2;
    av_shrink_packet(pkt, (int)n);
    ctx->flags |= AV_CODEC_FLAG_UNALIGNED; /* Honor the exact visible AA crop. */
    ctx->thread_count = 1;
    ctx->max_pixels = 1024 * 768;
    ctx->err_recognition = AV_EF_EXPLODE;
    if (avcodec_open2(ctx, codec, NULL) < 0 || avcodec_send_packet(ctx, pkt) < 0)
        return 2;
    int result = avcodec_receive_frame(ctx, frame);
    if (result == AVERROR(EAGAIN) && avcodec_send_packet(ctx, NULL) >= 0)
        result = avcodec_receive_frame(ctx, frame);
    if (result < 0 || frame->decode_error_flags || (frame->flags & AV_FRAME_FLAG_CORRUPT) ||
        (frame->format != AV_PIX_FMT_YUV420P && frame->format != AV_PIX_FMT_YUVJ420P))
        return 2;
    /* Scan the visible crop. Allow compression noise around video black and
       accept a small white glyph even on an otherwise dark night screen. */
    unsigned visible = 0;
    const int floor = frame->color_range == AVCOL_RANGE_JPEG ? 8 : 24;
    for (int y = 0; y < frame->height; ++y) {
        const uint8_t *luma = frame->data[0] + y * frame->linesize[0];
        const uint8_t *u = frame->data[1] + (y / 2) * frame->linesize[1];
        const uint8_t *v = frame->data[2] + (y / 2) * frame->linesize[2];
        for (int x = 0; x < frame->width; ++x)
            if (luma[x] > floor || abs(u[x / 2] - 128) > 10 || abs(v[x / 2] - 128) > 10)
                if (++visible >= 16) return 0;
    }
    return 1;
}

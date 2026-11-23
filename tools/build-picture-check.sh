#!/bin/sh
# Dextend | Developed by Overev
set -eu
src=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
out=$1
cc=$YAMAHA_MUSL_PREFIX/bin/musl-gcc
# Use a private build directory to allow simultaneous userspace builds.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
archive=ffmpeg-7.1.5.tar.xz
if [ -n "${DEXTEND_FFMPEG_ARCHIVE:-}" ]; then
    cp "$DEXTEND_FFMPEG_ARCHIVE" "$archive"
else
    curl --fail --location --max-time 120 "https://ffmpeg.org/releases/$archive" -o "$archive"
fi
echo "de668509caf9e35e3cd162473441fdb29538c6d96ed080292b3cf9e6fc5d558f  $archive" | sha256sum -c -
tar xf "$archive"
cd ffmpeg-7.1.5
./configure --disable-everything --disable-autodetect --disable-programs --disable-doc \
    --disable-network --disable-asm --enable-small --enable-decoder=h264 --disable-debug \
    --enable-cross-compile --arch=arm --target-os=linux --cc="$cc" --ar=arm-linux-gnueabi-ar \
    --ranlib=arm-linux-gnueabi-ranlib --extra-cflags='-march=armv7-a -mthumb -ffunction-sections -fdata-sections'
make -s -j"${YAMAHA_BUILD_JOBS:-4}" libavcodec/libavcodec.a libavutil/libavutil.a
"$cc" -static -Os -march=armv7-a -mthumb -I. "$src/src/native/check-picture.c" \
    -Wl,--gc-sections,-z,max-page-size=4096 -o "$out/check-picture" \
    libavcodec/libavcodec.a libavutil/libavutil.a -lm -latomic -lpthread
arm-linux-gnueabi-strip "$out/check-picture"
cp COPYING.LGPLv2.1 "$out/third-party/FFmpeg-LGPL-2.1.txt"

#!/usr/bin/env python3
"""Rebuild the one I420 background and the bounded Barlow glyph atlas."""

import argparse
from pathlib import Path
import subprocess
import re
from PIL import Image, ImageDraw, ImageFont

root = Path(__file__).resolve().parents[1]
args = argparse.ArgumentParser()
args.add_argument("font_directory", type=Path)
args.add_argument("output", type=Path)
args.add_argument("--atlas-only", action="store_true")
options = args.parse_args()
out = options.output
out.mkdir(exist_ok=True)
if not options.atlas_only:
    art = Image.open(root / "src/assets/waiting.png").convert("RGB")
    # Stretch two clean bands from the same photograph under the former lettering.
    for y0, y1, sample0, sample1, width in [
        (209, 265, 238, 245, 335),
        (264, 360, 333, 360, 316),
    ]:
        strip = art.crop((0, sample0, width, sample1)).resize((width, y1 - y0))
        mask = Image.new("L", strip.size)
        mask.putdata(
            [min(255, (width - x) * 10) for _ in range(strip.height) for x in range(width)]
        )
        art.paste(strip, (0, y0), mask)
    # The panel below the QR has an empty scanline with its original shading.
    # Extend its empty bottom scanline over the old labels and separator rules.
    art.paste(art.crop((443, 345, 626, 346)).resize((183, 115)), (443, 225))
    yuv = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "640x360",
            "-i",
            "-",
            "-threads",
            "1",
            "-pix_fmt",
            "yuv420p",
            "-f",
            "rawvideo",
            "-",
        ],
        input=art.tobytes(),
        capture_output=True,
        check=True,
    ).stdout
    # The reference H.264 supplies rows 0..191 verbatim. Store only the editable band.
    luma = 640 * 360
    chroma = luma // 4
    (out / "card.yuv").write_bytes(
        yuv[192 * 640 : luma]
        + yuv[luma + 96 * 320 : luma + chroma]
        + yuv[luma + chroma + 96 * 320 :]
    )
renderer = (root / "src/native/card-paint.c").read_text()
extra = re.search(r'static const char \*extra = "([^"]+)";', renderer)[1]
chars = "".join(map(chr, range(32, 127))) + extra
assert len(chars) == int(re.search(r"^#define COUNT (\d+)", renderer, re.M)[1])
atlas = bytearray()
for size, weight in [(24, "SemiBold"), (16, "Medium"), (12, "SemiBold")]:
    font = ImageFont.truetype(
        str(options.font_directory / f"Barlow-{weight}.ttf"), size
    )
    for ch in chars:
        glyph = Image.new("L", (32, 32))
        ImageDraw.Draw(glyph).text((0, 0), ch, font=font, fill=255)
        atlas.append(max(1, round(font.getlength(ch))))
        # Two 4-bit coverage samples per byte.
        scale = {24: 1.17, 16: 1.25, 12: 1}[size]
        atlas[-1] = round(atlas[-1] * scale)
        glyph = glyph.point(lambda value: (value >> 4) * 17)
        pix = glyph.resize((round(32 * scale),) * 2, Image.Resampling.LANCZOS).crop((0, 0, 32, 32)).tobytes()
        atlas.extend((a & 240) | (b >> 4) for a, b in zip(pix[::2], pix[1::2]))
(out / "card.font").write_bytes(atlas)

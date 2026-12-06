#!/usr/bin/env python3
"""Rebuild the localized upper slices from the existing waiting-card artwork."""
import argparse
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
START = re.compile(rb"\x00\x00(?:\x00)?\x01")

def offsets(frame):
    return [m.start() for m in START.finditer(frame)]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", type=Path, help="Barlow-SemiBold.ttf")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    assets = ROOT / "src/assets"
    reference = (assets / "waiting.h264").read_bytes()
    positions = offsets(reference)
    prefix = reference[:positions[5]]
    artwork = Image.open(assets / "waiting.png").convert("RGB")

    # Remove the vector lettering baked into the existing artwork, keeping the
    # logo, QR code and photo outside the text region intact.
    box = (8, 92, 400, 191)
    crop = np.asarray(artwork.crop(box), dtype=np.float32)
    mask = np.asarray(
        Image.fromarray((np.mean(crop, axis=2) > 92).astype("uint8") * 255)
        .filter(ImageFilter.MaxFilter(7)),
        dtype=bool,
    ).copy()
    mask[[0, -1], :] = False
    mask[:, [0, -1]] = False
    restored = crop.copy()
    restored[mask] = 0
    for _ in range(850):
        restored[1:-1, 1:-1] = np.where(
            mask[1:-1, 1:-1, None],
            (restored[:-2, 1:-1] + restored[2:, 1:-1]
             + restored[1:-1, :-2] + restored[1:-1, 2:]) / 4,
            crop[1:-1, 1:-1],
        )
    artwork.paste(Image.fromarray(restored.round().astype("uint8")), box[:2])

    for catalog in sorted((assets / "locales").glob("*.tsv")):
        code = catalog.stem
        if code == "pl":
            continue
        messages = dict(line.split("\t", 1) for line in catalog.read_text().splitlines())
        title = messages["Połączenie ze smartfonem"].split(" / ")
        assert len(title) == 2
        # Keep the original codec parameters and reduce headline size only if
        # a language needs more of the fixed picture budget.
        for size in range(49, 33, -1):
            font = ImageFont.truetype(str(args.font), size)
            if max(font.getlength(line) for line in title) >= 409:
                continue
            frame = artwork.copy()
            draw = ImageDraw.Draw(frame)
            for line, y in zip(title, (97, 143)):
                draw.text((16, y), line, font=font, anchor="lt", fill="#f5f6f7")
            encoded = subprocess.run(
                [
                    "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                    "-s", "640x360", "-framerate", "15", "-i", "pipe:", "-frames:v", "1", "-vf", "setsar=1", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-color_range", "tv", "-profile:v", "baseline", "-level:v", "2.2",
                    "-threads", "4", "-crf", "18", "-x264-params",
                    "keyint=1:repeat-headers=1:aud=1:sliced-threads=1:slices=4:force-cfr=1:qpmin=39",
                    "-f", "h264", "pipe:",
                ],
                input=frame.tobytes(), capture_output=True, check=True,
            ).stdout
            nals = offsets(encoded)
            if len(nals) != 8:
                raise ValueError(f"Unexpected picture layout: {code}")
            start_codes = list(START.finditer(encoded))
            ref_codes = list(START.finditer(reference))
            for i in (1, 2):
                if encoded[start_codes[i].end():nals[i+1]] != reference[ref_codes[i].end():positions[i+1]]:
                    raise ValueError(f"Unexpected codec parameters: {code}")
            output = prefix + encoded[nals[5]:nals[6]]
            if len(output) <= positions[6]:
                break
        else:
            raise ValueError(f"Heading exceeds the original frame budget: {code}")
        (args.output / f"{code}.bin").write_bytes(output)
        print(code, len(output))

if __name__ == "__main__":
    main()

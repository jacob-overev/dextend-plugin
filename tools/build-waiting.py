#!/usr/bin/env python3
# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

"""Stage the connection card reference. Packaging extracts only its reusable upper slices."""

import argparse
import hashlib
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory outside the repository")
    parser.add_argument("--version", default=(ROOT / "VERSION").read_text().strip())
    args = parser.parse_args()
    output = args.output.absolute()
    if (
        output.exists()
        or output.resolve().is_relative_to(ROOT)
        or any(p.is_symlink() for p in (output, *output.parents))
    ):
        parser.error("Use a new non-symlink directory outside the repository")
    if not re.fullmatch(r"[a-zA-Z0-9._-]{1,16}", args.version):
        parser.error("The waiting screen needs a version of at most 16 ASCII characters")
    frame = (ROOT / "src/assets/waiting.h264").read_bytes()
    if hashlib.sha256(frame).hexdigest() != "44495cda3e402cb40037e34bd07bb3a78f590cc9760caf9917c9ebb0bc18bbb4":
        raise ValueError("Waiting frame differs from the 1.20 connection card reference")
    output.mkdir(parents=True, mode=0o700)
    (output / "waiting.h264").write_bytes(frame)
    (output / "waiting-version").write_text(args.version + "\n")


if __name__ == "__main__":
    main()

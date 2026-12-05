#!/usr/bin/env python3
"""Prepare local WebP delivery variants from the original JPEG photographs."""

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build import derivative_widths


def main():
    for path in sorted((ROOT / "assets" / "images").glob("*.jpg")):
        with Image.open(path) as original:
            if original.getexif().get(274, 1) != 1:
                raise ValueError(f"Review orientation before preparing {path}")
            for width in derivative_widths(original.width):
                height = round(original.height * width / original.width)
                resized = original.resize((width, height), Image.Resampling.LANCZOS)
                target = path.with_name(f"{path.stem}-{width}.webp")
                resized.save(target, "WEBP", quality=85, method=6, icc_profile=original.info.get("icc_profile"))
                print(target.relative_to(ROOT))


if __name__ == "__main__":
    main()

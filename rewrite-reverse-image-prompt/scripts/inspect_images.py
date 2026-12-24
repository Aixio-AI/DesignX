#!/usr/bin/env python3
"""Extract objective raster-image facts for reverse-prompt work.

The script intentionally avoids semantic claims. It reports geometry, luminance,
edge density, and a compact palette; the agent assigns visual roles after looking
at the images.
"""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import sys
import unicodedata
from pathlib import Path
from typing import Iterable

try:
    from PIL import Image, ImageFilter, ImageOps, ImageStat
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Pillow is required: python -m pip install Pillow") from exc


SUPPORTED = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def collect(paths: Iterable[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw).expanduser()
        if path.is_dir():
            # Match archive_template.source_images ordering, including nested pages.
            pages = (p for p in path.rglob("*")
                     if p.suffix.lower() in SUPPORTED and p.is_file() and not p.is_symlink())
            files.extend(sorted(pages, key=lambda p: unicodedata.normalize("NFC", p.relative_to(path).as_posix())))
        elif path.is_file() and path.suffix.lower() in SUPPORTED:
            files.append(path)
        else:
            print(f"warning: skipped unsupported or missing path: {path}", file=sys.stderr)
    return list(dict.fromkeys(p.resolve() for p in files))


def hex_color(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def color_character(rgb: tuple[int, int, int]) -> dict[str, float]:
    r, g, b = (value / 255 for value in rgb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    return {
        "hue_deg": round(h * 360, 1),
        "saturation": round(s, 3),
        "value": round(v, 3),
    }


def palette(image: Image.Image, colors: int) -> list[dict[str, object]]:
    rgb = image.convert("RGB")
    rgb.thumbnail((512, 512))
    quantized = rgb.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
    counts = quantized.getcolors(maxcolors=colors) or []
    raw_palette = quantized.getpalette() or []
    total = max(1, sum(count for count, _ in counts))
    result = []
    for count, index in sorted(counts, reverse=True):
        offset = index * 3
        triplet = tuple(raw_palette[offset : offset + 3])
        if len(triplet) != 3:
            continue
        rgb_value = (int(triplet[0]), int(triplet[1]), int(triplet[2]))
        result.append(
            {
                "hex": hex_color(rgb_value),
                "coverage": round(count / total, 4),
                **color_character(rgb_value),
            }
        )
    return result


def accent_palette(image: Image.Image, colors: int) -> list[dict[str, object]]:
    """Quantize chromatic or dark pixels so small accents survive white backgrounds."""
    rgb = image.convert("RGB")
    rgb.thumbnail((512, 512))
    selected = []
    pixels = rgb.get_flattened_data() if hasattr(rgb, "get_flattened_data") else rgb.getdata()
    for pixel in pixels:
        high, low = max(pixel), min(pixel)
        if high < 118 or (high - low >= 22 and low < 242):
            selected.append(pixel)
    if not selected:
        return []
    strip = Image.new("RGB", (len(selected), 1))
    strip.putdata(selected)
    return palette(strip, min(colors, 8))


def edge_density(image: Image.Image) -> float:
    gray = image.convert("L")
    gray.thumbnail((640, 640))
    edges = gray.filter(ImageFilter.FIND_EDGES)
    hits = sum(edges.histogram()[24:])
    return round(hits / max(1, edges.width * edges.height), 4)


def inspect(path: Path, colors: int) -> dict[str, object]:
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source)
        width, height = image.size
        rgb = image.convert("RGB")
        stat = ImageStat.Stat(rgb)
        mean = tuple(round(value, 2) for value in stat.mean)
        luma = 0.2126 * stat.mean[0] + 0.7152 * stat.mean[1] + 0.0722 * stat.mean[2]
        gcd = math.gcd(width, height)
        return {
            "path": str(path),
            "format": source.format,
            "mode": source.mode,
            "width": width,
            "height": height,
            "aspect_ratio": round(width / height, 6) if height else None,
            "aspect_fraction": f"{width // gcd}:{height // gcd}" if gcd else None,
            "has_alpha": "A" in source.getbands(),
            "mean_rgb": mean,
            "mean_luminance_0_255": round(luma, 2),
            "edge_density": edge_density(image),
            "dominant_palette": palette(image, colors),
            "accent_palette": accent_palette(image, colors),
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Measure raster images to support standalone T2I prompt reconstruction."
    )
    parser.add_argument("paths", nargs="+", help="Image files or directories")
    parser.add_argument("--colors", type=int, default=10, help="Palette size, 3–24 (default: 10)")
    parser.add_argument("--compact", action="store_true", help="Emit compact JSON")
    args = parser.parse_args()

    if not 3 <= args.colors <= 24:
        parser.error("--colors must be between 3 and 24")

    files = collect(args.paths)
    if not files:
        print("error: no supported images found", file=sys.stderr)
        return 2

    report = {
        "schema_version": 1,
        "image_count": len(files),
        "images": [inspect(path, args.colors) for path in files],
        "notes": [
            "Palette colors are quantized estimates, not semantic role assignments.",
            "Confirm composition, typography, content, and color roles by visual inspection.",
        ],
    }
    print(json.dumps(report, ensure_ascii=False, indent=None if args.compact else 2))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "designx" / "scripts"))
    from stdio_utf8 import configure_utf8
    configure_utf8()
    raise SystemExit(main())

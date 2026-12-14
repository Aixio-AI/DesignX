#!/usr/bin/env python3
"""Extract optional local OCR evidence as JSON Lines using the Tesseract CLI."""

import argparse
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

from library_paths import configure_utf8


def recognize(name, engine, languages, fraction):
    from PIL import Image, ImageOps

    try:
        with Image.open(Path(name).expanduser()) as source:
            image = ImageOps.exif_transpose(source)
            if fraction < 1:
                image = image.crop((0, 0, image.width, max(1, round(image.height * fraction))))
            data = BytesIO()
            image.convert("RGB").save(data, format="PNG")
    except (OSError, ValueError, Image.DecompressionBombError):
        return {"path": name, "error": "cannot_open_image"}

    # Use stdin for pixels. This also works with engines unable to open Unicode paths.
    try:
        result = subprocess.run(
            [engine, "stdin", "stdout", "-l", languages],
            input=data.getvalue(), capture_output=True, timeout=120,
        )
    except subprocess.TimeoutExpired:
        return {"path": name, "error": "ocr_timeout"}
    if result.returncode:
        return {"path": name, "error": "ocr_failed_check_language_data"}
    text = " ".join(result.stdout.decode("utf-8", errors="replace").split())
    return {"path": name, "text": text}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--stdin", action="store_true", help="Read one UTF-8 image path per line")
    parser.add_argument("--top-fraction", type=float, default=1.0)
    parser.add_argument("--lang", default="chi_sim+eng", help="Installed Tesseract language codes")
    parser.add_argument("--output", type=Path, help="Write a new UTF-8 JSONL file instead of stdout")
    args = parser.parse_args()
    if args.stdin == bool(args.paths):
        parser.error("Supply image paths or --stdin")
    if not 0 < args.top_fraction <= 1:
        parser.error("--top-fraction must be greater than 0 and at most 1")
    if not re.fullmatch(r"[\w-]+(?:\+[\w-]+)*", args.lang, re.ASCII):
        parser.error("Expected language codes such as eng, chi_sim+eng or jpn")
    engine = shutil.which("tesseract")
    if not engine:
        parser.error("Tesseract is unavailable. Use an existing OCR evidence file or install Tesseract.")
    names = (line.rstrip("\r\n") for line in sys.stdin) if args.stdin else args.paths
    try:
        import PIL  # Check before opening a new output file.
        with (args.output.expanduser().open("x", encoding="utf-8", newline="\n")
              if args.output else nullcontext(sys.stdout)) as output:
            for name in names:
                if name:
                    row = recognize(name, engine, args.lang, args.top_fraction)
                    print(json.dumps(row, ensure_ascii=False), file=output)
    except ImportError:
        parser.error("Install Pillow to prepare images for OCR")
    except OSError as error:
        parser.error(str(error))


if __name__ == "__main__":
    configure_utf8(stdin=True)
    main()

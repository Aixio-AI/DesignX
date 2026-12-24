#!/usr/bin/env python3
"""Generate or edit one raster image with the Gemini Developer API."""

from __future__ import annotations

import argparse
import base64
from http.client import HTTPException
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

if __package__:
    from .image_output import decode_image, require_image_decoder, save_image, utf8_console
else:
    from image_output import decode_image, require_image_decoder, save_image, utf8_console


DEFAULT_MODEL = "gemini-nano-banana-3"
INTERACTIONS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
OUTPUT_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
INPUT_TYPES = {
    **OUTPUT_TYPES,
    ".webp": "image/webp",
    ".heic": "image/heic",
    ".heif": "image/heif",
}


def _image_part(path: Path) -> dict[str, str]:
    mime_type = INPUT_TYPES.get(path.suffix.lower())
    if mime_type is None:
        raise ValueError(f"Unsupported input image extension: {path}")
    data = path.read_bytes()
    if not data:
        raise ValueError(f"Input image is empty: {path}")
    return {"type": "image", "mime_type": mime_type, "data": base64.b64encode(data).decode("ascii")}


def _payload(args: argparse.Namespace, mime_type: str) -> dict:
    prompt = args.prompt if args.prompt_file is None else args.prompt_file.read_text(encoding="utf-8-sig")
    if not prompt.strip():
        raise ValueError("The prompt is empty.")
    response_format = {"type": "image", "mime_type": mime_type}
    for field in ("aspect_ratio", "image_size", "background"):
        value = getattr(args, field)
        if value is not None:
            response_format[field] = value
    images = [_image_part(path) for path in args.image]
    return {
        "model": args.model,
        "input": [*images, {"type": "text", "text": prompt}],
        "response_format": response_format,
        "store": False,
    }


def _call_api(payload: dict, api_key: str) -> dict:
    request = Request(
        INTERACTIONS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Api-Revision": API_REVISION},
        method="POST",
    )
    request.add_unredirected_header("x-goog-api-key", api_key)
    try:
        with urlopen(request, timeout=300) as response:
            result = json.load(response)
    except HTTPError as exc:
        hints = {
            400: "Check the request options and whether the model supports them.",
            401: "Check the Gemini API key and its model access.",
            403: "Check the Gemini API key and its model access.",
            404: "Check the configured Gemini model ID and its availability.",
            429: "Check the Gemini API quota and billing settings.",
        }
        hint = hints.get(exc.code, "Check Gemini API availability and try again.")
        raise ValueError(f"Gemini API request failed (HTTP {exc.code}). {hint}") from None
    except (URLError, TimeoutError, HTTPException):
        raise ValueError("Could not connect to the Gemini API or the request timed out.") from None
    except (json.JSONDecodeError, UnicodeError):
        raise ValueError("Gemini API returned an unreadable response.") from None
    if not isinstance(result, dict):
        raise ValueError("Gemini API returned an unexpected response.")
    return result


def _output_image(response: dict, mime_type: str) -> bytes:
    for step in response.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "model_output":
            continue
        for part in step.get("content") or []:
            if not isinstance(part, dict) or part.get("type") != "image" or not part.get("data"):
                continue
            if part.get("mime_type") != mime_type:
                raise ValueError("Gemini returned an image format that does not match --out.")
            try:
                image = base64.b64decode(part["data"], validate=True)
            except (ValueError, TypeError):
                raise ValueError("Gemini returned invalid image data.") from None
            with decode_image(image) as decoded:
                if decoded.format != mime_type.split("/")[1].upper():
                    raise ValueError("Gemini returned image data that does not match its declared format.")
            return image
    raise ValueError("Gemini did not return a generated image.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command, help_text in (("generate", "Create an image"), ("edit", "Edit an input image")):
        subparser = subparsers.add_parser(command, help=help_text)
        prompt_group = subparser.add_mutually_exclusive_group(required=True)
        prompt_group.add_argument("--prompt")
        prompt_group.add_argument("--prompt-file", type=Path)
        subparser.add_argument("--image", type=Path, action="append", default=[], required=command == "edit")
        subparser.add_argument("--out", type=Path, default=Path("output.png"), help="PNG or JPEG output path")
        subparser.add_argument("--force", action="store_true", help="Replace an existing output file")
        subparser.add_argument("--model", default=DEFAULT_MODEL)
        subparser.add_argument("--aspect-ratio", help="Model-supported ratio, such as 16:9")
        subparser.add_argument("--image-size", help="Model-supported resolution, such as 2K")
        subparser.add_argument("--background", choices=("auto", "opaque", "transparent"), help="Nano Banana 3 only")
        subparser.add_argument("--dry-run", action="store_true", help="Validate inputs without calling Gemini")
    args = parser.parse_args(argv)
    mime_type = OUTPUT_TYPES.get(args.out.suffix.lower())
    if mime_type is None:
        parser.error("--out must end in .png, .jpg, or .jpeg.")
    if args.background == "transparent" and mime_type != "image/png":
        parser.error("--background transparent requires PNG output.")
    if (args.out.exists() or args.out.is_symlink()) and not args.force:
        parser.error(f"Output already exists: {args.out}. Choose another path or pass --force.")

    try:
        payload = _payload(args, mime_type)
        if args.dry_run:
            print(f"Gemini dry run: {args.command} with {args.model}, {len(args.image)} input image(s), output {args.out}.")
            return 0
        api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
        if not api_key:
            raise ValueError("Set GEMINI_API_KEY or GOOGLE_API_KEY for the Gemini API.")
        if not all(33 <= ord(character) <= 126 for character in api_key):
            raise ValueError("The Gemini API key contains invalid characters.")
        require_image_decoder()
        image = _output_image(_call_api(payload, api_key), mime_type)
        save_image(image, args.out, args.force)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(args.out)
    return 0


if __name__ == "__main__":
    utf8_console()
    raise SystemExit(main())

#!/usr/bin/env python3
"""Generate a raster image with ModelScope China's asynchronous API."""

from __future__ import annotations

import argparse
from http.client import HTTPException
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

if __package__:
    from .image_output import save_image, utf8_console
else:
    from image_output import save_image, utf8_console


ENDPOINT = "https://api-inference.modelscope.cn/v1"
DEFAULT_MODEL = "Qwen/Qwen-Image"
OUTPUT_FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
POLL_SECONDS = 5
POLL_TIMEOUT = 300


class ModelScopeError(Exception):
    """An API or output error safe to show without request credentials."""


def _request(url: str, *, key: str | None = None, prompt: dict | None = None) -> bytes:
    request = Request(url)
    if key is not None:
        request.add_unredirected_header("Authorization", f"Bearer {key}")
        if prompt is None:
            request.add_header("X-ModelScope-Task-Type", "image_generation")
        else:
            request.add_header("X-ModelScope-Async-Mode", "true")
            request.add_header("Content-Type", "application/json")
            request.data = json.dumps(prompt).encode("utf-8")
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except HTTPError as exc:
        raise ModelScopeError(f"ModelScope request failed (HTTP {exc.code}).") from None
    except (URLError, TimeoutError, HTTPException):
        raise ModelScopeError("ModelScope request failed or timed out.") from None


def _api_response(data: bytes) -> dict:
    try:
        result = json.loads(data)
    except (ValueError, UnicodeError):
        raise ModelScopeError("ModelScope returned an unreadable response.") from None
    if not isinstance(result, dict):
        raise ModelScopeError("ModelScope returned an unexpected response.")
    return result


def _wait_for_result(task_id: str, key: str) -> str:
    deadline = time.monotonic() + POLL_TIMEOUT
    while time.monotonic() < deadline:
        result = _api_response(_request(f"{ENDPOINT}/tasks/{task_id}", key=key))
        status = result.get("task_status")
        if status == "SUCCEED":
            urls = result.get("output_images")
            if isinstance(urls, list) and urls and isinstance(urls[0], str):
                return urls[0]
            raise ModelScopeError("ModelScope did not return an output image.")
        if not isinstance(status, str) or status in {"FAILED", "CANCELED", "CANCELLED", "UNKNOWN"}:
            raise ModelScopeError("ModelScope did not complete the image generation task.")
        time.sleep(min(POLL_SECONDS, max(0, deadline - time.monotonic())))
    raise ModelScopeError("Timed out waiting for ModelScope.")


def _generate(model: str, prompt: str, key: str) -> bytes:
    request_body = {"model": model, "prompt": prompt}
    job = _api_response(_request(f"{ENDPOINT}/images/generations", key=key, prompt=request_body))
    task_id = job.get("task_id")
    if not isinstance(task_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", task_id):
        raise ModelScopeError("ModelScope did not return a valid task ID.")
    try:
        url = _wait_for_result(task_id, key)
        parsed_url = urlsplit(url)
        if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username is not None:
            raise ModelScopeError("ModelScope returned an invalid image URL.")
        return _request(url)
    except ValueError:
        raise ModelScopeError(f"ModelScope returned an invalid image URL. Task ID: {task_id}.") from None
    except ModelScopeError as exc:
        raise ModelScopeError(f"{exc} Task ID: {task_id}.") from None


def _image_format(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _convert_image(data: bytes, output_format: str) -> bytes:
    source_format = _image_format(data)
    if source_format == output_format:
        return data
    if source_format is None:
        raise ModelScopeError("ModelScope did not return a PNG, JPEG, or WebP image.")
    try:
        from PIL import Image
    except ImportError:
        raise ModelScopeError(
            f"The API returned {source_format}. Choose a matching file extension or install Pillow."
        ) from None
    with Image.open(BytesIO(data)) as image:
        output = BytesIO()
        if output_format == "JPEG":
            image = image.convert("RGB")
        image.save(output, format=output_format)
        return output.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    generate = subparsers.add_parser("generate", help="Generate one image from a text prompt")
    prompt_group = generate.add_mutually_exclusive_group(required=True)
    prompt_group.add_argument("--prompt")
    prompt_group.add_argument("--prompt-file", type=Path)
    generate.add_argument("--out", type=Path, default=Path("output.png"))
    generate.add_argument("--force", action="store_true")
    generate.add_argument("--model", default=DEFAULT_MODEL)
    generate.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    output_format = OUTPUT_FORMATS.get(args.out.suffix.lower())
    if output_format is None:
        parser.error("--out must end in .png, .jpg, .jpeg, or .webp.")
    if (args.out.exists() or args.out.is_symlink()) and not args.force:
        parser.error(f"Output already exists: {args.out}. Choose another path or pass --force.")

    try:
        prompt = args.prompt_file.read_text(encoding="utf-8-sig") if args.prompt_file else args.prompt
        if not prompt.strip():
            raise ModelScopeError("The prompt is empty.")
        if args.dry_run:
            print(f"ModelScope dry run: generate with {args.model}, output {args.out}.")
            return 0
        key = (os.getenv("MODELSCOPE_API_KEY") or os.getenv("MODELSCOPE_TOKEN") or "").strip()
        if not key or not all(33 <= ord(character) <= 126 for character in key):
            raise ModelScopeError("Set a valid MODELSCOPE_API_KEY or MODELSCOPE_TOKEN.")
        generated = _generate(args.model, prompt, key)
        save_image(_convert_image(generated, output_format), args.out, args.force)
    except (ModelScopeError, OSError, UnicodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(args.out)
    return 0


if __name__ == "__main__":
    utf8_console()
    raise SystemExit(main())

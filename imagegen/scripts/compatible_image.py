"""Call a user-selected Images API with its own model ID and inline results."""

import argparse
import base64
from io import BytesIO
import os
from pathlib import Path
import sys

if __package__:
    from .image_api import ProfileError, is_loopback, validate_base_url
    from .image_output import save_image, utf8_console
else:
    from image_api import ProfileError, is_loopback, validate_base_url
    from image_output import save_image, utf8_console


FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}


def _request(base: str, key: str, fields: dict, image: Path | None) -> dict:
    try:
        import httpx
    except ImportError:
        raise ValueError("Install httpx for compatible image endpoints.") from None

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    # Keep credentials at the chosen origin. Never retry a paid job automatically.
    try:
        with httpx.Client(timeout=300, follow_redirects=False, trust_env=not is_loopback(base)) as client:
            if image is None:
                response = client.post(base + "/images/generations", headers=headers, json=fields)
            else:
                with image.open("rb") as stream:
                    # Use a generic name so the server never receives a local path.
                    files = {"image": ("input" + image.suffix.lower(), stream)}
                    response = client.post(base + "/images/edits", headers=headers, data=fields, files=files)
    except (httpx.HTTPError, httpx.InvalidURL):
        raise ValueError("Image request failed. Check the job status before retrying.") from None
    if not response.is_success:
        raise ValueError(f"Image endpoint returned HTTP {response.status_code}.")
    try:
        return response.json()
    except ValueError:
        raise ValueError("Expected an Images API JSON response.") from None


def _decode(result: dict, expected_format: str) -> bytes:
    from PIL import Image

    try:
        raw = base64.b64decode(result["data"][0]["b64_json"], validate=True)
        with Image.open(BytesIO(raw)) as decoded:
            actual = decoded.format
            decoded.verify()
    except (KeyError, IndexError, TypeError, OSError, ValueError, SyntaxError):
        raise ValueError("Expected a valid inline image in data[0].b64_json.") from None
    if actual != expected_format:
        raise ValueError(f"Returned {actual} image does not match the requested file extension.")
    return raw


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("generate", "edit"))
    parser.add_argument("--model", required=True)
    prompt = parser.add_mutually_exclusive_group(required=True)
    prompt.add_argument("--prompt")
    prompt.add_argument("--prompt-file", type=Path)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--size", help="A size accepted by the selected endpoint")
    parser.add_argument("--out", type=Path, default=Path("output.png"))
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if (args.command == "edit") != (args.image is not None):
        parser.error("Use --image exactly once for edit and omit it for generate.")
    if args.image and (not args.image.is_file() or args.image.suffix.lower() not in FORMATS):
        parser.error("Select an existing PNG, JPEG or WebP input file.")
    output_format = FORMATS.get(args.out.suffix.lower())
    if not output_format:
        parser.error("Use a PNG, JPEG or WebP output file.")
    if (args.out.exists() or args.out.is_symlink()) and not args.force:
        parser.error("Output already exists. Choose a new path or use --force.")

    try:
        base = os.getenv("DESIGNX_IMAGE_BASE_URL", "").rstrip("/")
        validate_base_url(base)
        text = args.prompt_file.read_text(encoding="utf-8-sig") if args.prompt_file else args.prompt
        if not text.strip() or not args.model.strip():
            raise ValueError("Provide a model ID and a nonempty prompt.")
        fields = {"model": args.model, "prompt": text, "response_format": "b64_json"}
        if args.size:
            fields["size"] = args.size
        if args.dry_run:
            print(f"Compatible dry run: {args.command} with {args.model}, output {args.out}.")
            return 0
        key = os.getenv("DESIGNX_IMAGE_API_KEY", "")
        if (not key and not is_loopback(base)) or not all(33 <= ord(c) <= 126 for c in key):
            raise ValueError("Configure a key for this image endpoint.")
        try:
            from PIL import Image
        except ImportError:
            raise ValueError("Install Pillow to verify image responses.") from None
        if args.image:
            with Image.open(args.image) as source:
                if source.format != FORMATS[args.image.suffix.lower()]:
                    raise ValueError("The input image format does not match its extension.")
                source.verify()
        data = _decode(_request(base, key, fields, args.image), output_format)
        save_image(data, args.out, args.force)
    except (OSError, ProfileError, ValueError, SyntaxError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(args.out)
    return 0


if __name__ == "__main__":
    utf8_console()
    raise SystemExit(main())

"""Build an ordered editable PPTX from saved layers, or fetch existing REST results."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from check_pptx import inspect_pptx


def local_page(path):
    """Load a host-normalized MCP page. Local mode never follows remote URLs."""
    page = json.loads(path.read_text(encoding="utf-8-sig"))
    root = path.resolve().parent
    layers = page["layers"]
    counts = page.get("decomposition") or {}
    if (any(page[k] not in ("succeeded", "done", "completed") for k in ("state", "status") if k in page)
            or page.get("error") or page.get("layers_valid") is False
            or counts.get("editable_layer_count") == 0
            or counts.get("total_layer_count") not in (None, len(layers))):
        raise ValueError("Missing or incomplete layer result. Check the original job.")
    for layer in layers:
        if layer["kind"] == "image":
            relative = Path(layer["path"])
            if relative.anchor or ".." in relative.parts:
                raise ValueError("Use relative asset paths inside the page folder.")
            image = (root / relative).resolve(strict=True)
            if not image.is_relative_to(root) or not image.is_file():
                raise ValueError("Invalid layer asset path.")
            layer["image_bytes"] = image.read_bytes()
    return page


def package(inputs, destination, *, rest=False):
    from layers_to_pptx import build_pptx
    if destination.suffix.lower() != ".pptx" or destination.exists():
        raise ValueError("Choose a new .pptx output path.")
    if rest:
        from layer_job import status
        pages = [status(path, get_output=True) for path in inputs]
    else:
        pages = [local_page(path) for path in inputs]
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        tmp = Path(folder) / "deck.pptx"
        build_pptx(pages, tmp)
        report = inspect_pptx(tmp, expected_pages=len(inputs))
        for i, (source, slide) in enumerate(zip(pages, report["slides"]), 1):
            pictures = sum(layer["kind"] == "image" for layer in source["layers"])
            if (slide["objects"] != len(source["layers"]) or slide["pictures"] != pictures
                    or slide["text_boxes"] != len(source["layers"]) - pictures):
                raise ValueError(f"Object count mismatch on slide {i}.")
        # Publish only a verified file. An existing destination is never overwritten.
        os.link(tmp, destination)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("inputs", nargs="+", type=Path, help="One page JSON per slide, in slide order")
    parser.add_argument("--rest", action="store_true", help="Inputs are trusted REST job receipts (GET only)")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(package(args.inputs, args.output, rest=args.rest)))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, ImportError) as error:
        parser.exit(1, json.dumps({"error": str(error)}) + "\n")


if __name__ == "__main__":
    main()

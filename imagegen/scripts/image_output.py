"""Publish a complete image while honoring the requested overwrite policy."""

from io import BytesIO
from pathlib import Path
import struct
import sys
import tempfile

# The zero-length IEND chunk always has the same length, type and CRC.
PNG_END = b"\x00\x00\x00\x00IEND\xae\x42\x60\x82"

_helpers = Path(__file__).resolve().parent.parent.parent / "skills" / "designx" / "scripts"
if (_helpers / "portable_files.py").is_file():
    sys.path.insert(0, str(_helpers))
    try:
        from portable_files import install_new
    finally:
        sys.path.pop(0)
else:
    # A host can also install the imagegen folder by itself.
    def install_new(source: Path, target: Path) -> None:
        with target.open("xb") as output:
            output.write(source.read_bytes())


def utf8_console() -> None:
    """Use UTF-8 for redirected CLI output, including legacy Windows shells."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


def require_image_decoder():
    """Check the local decoder before incurring a live generation charge."""
    try:
        from PIL import Image
    except ImportError:
        raise ValueError("Install the image decoder with python -m pip install Pillow.") from None
    return Image


def decode_image(data: bytes):
    """Check file structure and decode all pixels before the caller publishes any bytes."""
    Image = require_image_decoder()
    formats = ("PNG", "JPEG", "WEBP")
    try:
        with Image.open(BytesIO(data), formats=formats) as probe:
            # Pillow's PNG verifier stops at the IEND type, before its CRC.
            if probe.format == "PNG" and not data.endswith(PNG_END):
                raise ValueError("Missing or damaged PNG end chunk.")
            probe.verify()
        # Pillow requires a fresh stream after verify(). JPEG verification alone
        # does not check the compressed pixels.
        image = Image.open(BytesIO(data), formats=formats)
        image.load()
        return image
    except (OSError, ValueError, SyntaxError, struct.error, Image.DecompressionBombError) as exc:
        raise ValueError("The API returned an invalid or incomplete PNG, JPEG or WebP image.") from exc


def save_image(image: bytes, path: Path, force: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            temporary.write(image)
        if force:
            staged.replace(path)
        else:
            install_new(staged, path)
    finally:
        staged.unlink(missing_ok=True)

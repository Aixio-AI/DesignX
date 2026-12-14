"""Publish a complete image while honoring the requested overwrite policy."""

from pathlib import Path
import sys
import tempfile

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

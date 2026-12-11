"""Publish a complete image while honoring the requested overwrite policy."""

import os
from pathlib import Path
import tempfile


def save_image(image: bytes, path: Path, force: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(image)
            temporary.close()
            if force:
                staged.replace(path)
            else:
                os.link(staged, path)
        finally:
            staged.unlink(missing_ok=True)

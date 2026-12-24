"""Resolve DesignX catalog entries consistently on all supported filesystems."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills" / "designx" / "scripts"))
from portable_files import (checked_child, install_new, is_portable_path, portable_path_key,
                            sqlite_read_uri, template_paths_by_id)
from stdio_utf8 import configure_utf8
from workspace_lock import archive_lock


def template_key(identifier):
    """Match a catalog path and its stable template ID across recommendation rounds."""
    if not isinstance(identifier, str) or not identifier.strip():
        raise ValueError("Expected a nonempty template ID or catalog path.")
    return portable_path_key(identifier.strip().replace("\\", "/").rstrip("/").rsplit("/", 1)[-1])


def template_directory(library, skill_path):
    """Resolve an untrusted catalog path, even if the template is not downloaded."""
    if (not isinstance(skill_path, str) or not skill_path.startswith("items/")
            or skill_path.count("/") != 2):
        raise ValueError("Expected a template path of the form items/type/template-id")
    return checked_child(library, skill_path)


def has_render_files(folder, metadata):
    """Local plotting templates must ship both the example input and its script."""
    return metadata.get("rendering_method") != "python" or all(
        checked_child(folder, name).is_file()
        for name in ("scripts/reference_plot.py", "references/example_data.json")
    )


def local_skill_paths(library, item, preferred):
    """Try the catalog path first, then the same ID under other local categories."""
    if preferred:
        yield preferred
    items = checked_child(library, "items")
    if items.is_dir():
        for category in sorted(items.iterdir()):
            path = f"items/{category.name}/{item}"
            if path != preferred and is_portable_path(path):
                yield path


def metadata_files(library, *, skip_invalid=False):
    """Do not descend into linked or junction-mounted template directories."""
    def checked(parent, name):
        try:
            return checked_child(parent, name)
        except (ValueError, OSError):
            if not skip_invalid:
                raise
            return None

    items = checked(library, "items")
    if not items or not items.is_dir():
        return
    for category in items.iterdir():
        if not checked(items, category.name) or not category.is_dir():
            continue
        for item in category.iterdir():
            if not checked(category, item.name) or not item.is_dir():
                continue
            record = checked(item, "metadata.json")
            if record and record.is_file():
                yield record

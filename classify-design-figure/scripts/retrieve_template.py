"""Retrieve one already-selected DesignX template by ID or catalog path."""
import argparse
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from archive_template import iter_skill_paths
from library_paths import archive_lock, checked_child, configure_utf8, local_skill_paths, template_directory
import search_previews as assets
from template_sources import ROOT, TemplateSources


SELECTION = re.compile(r"(?:items/[a-z0-9]+(?:-[a-z0-9]+)*/)?(tpl-[0-9a-f]{20})")


def local_template(root, item, preferred):
    """Allow an exact ID to work offline even without a catalog or after reclassification."""
    for path in local_skill_paths(root, item, preferred):
        if not SELECTION.fullmatch(path):
            continue
        try:
            folder = template_directory(root, path)
            local = assets.local_references(root, path, item)
            if not local or not checked_child(folder, "SKILL.en.md").read_text(encoding="utf-8-sig").strip():
                continue
            metadata, images = local
            if metadata.get("rendering_method") == "python" and not all(
                    checked_child(folder, name).is_file()
                    for name in ("scripts/reference_plot.py", "references/example_data.json")):
                continue
            assets.check_identity(metadata, images)
            return {"skill_path": path, "directory": str(folder), "source": "local"}
        except assets.ERRORS:
            continue


def install(library, source, row, bundle, path):
    """Publish a validated directory in one rename. Never replace a user's files."""
    path = path or row["source_path"]
    with archive_lock(library):
        target = template_directory(library, path)
        if target.exists():
            target = template_directory(assets.revision_cache(library, source), path)
        if target.exists():
            raise ValueError(f"Existing template needs repair at {target}.")
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=target.parent) as tmp:
            stage = Path(tmp) / row["id"]
            with ZipFile(bundle) as archive:
                for member in archive.infolist():
                    if member.is_dir():
                        continue
                    name = member.filename.removeprefix(row["source_path"] + "/")
                    output = checked_child(stage, name)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as reader, output.open("xb") as writer:
                        shutil.copyfileobj(reader, writer)
            stage.rename(target)
    return {"skill_path": path, "directory": str(target), "source": source[1], "revision": source[2]}


def cached_template(library, source, item, path):
    cache = assets.revision_cache(library, source)
    local = local_template(cache, item, path)
    if local:
        return local
    # A transferred ZIP is usable offline only with its matching browse record.
    index = checked_child(cache, str(source[3] / "browse/templates.json"))
    if index.is_file():
        row = assets.browse_index(index).get(item)
        if row:
            for name in (str(source[3] / row["download"]), f"bundles/{item}.zip"):
                bundle = checked_child(cache, name)
                if bundle.is_file():
                    assets.verified_bundle(source, row, bundle)
                    return install(library, source, row, bundle, path)


def earlier_copy(library, candidates, item, path):
    """A prior verified extraction can outlive its sync pin or an unpinned Dev branch."""
    name = ".designx-cache/modelscope" if candidates[0][0] == "ms" else ".designx-cache"
    cache = checked_child(library, name)
    known = {s[2] for s in candidates}
    if cache.is_dir():
        for folder in cache.iterdir():
            if folder.name in known or not re.fullmatch("[0-9a-f]{40}", folder.name):
                continue
            try:
                local = local_template(checked_child(cache, folder.name), item, path)
                if local:
                    return local
            except assets.ERRORS:
                continue


def retrieve(library, selection, *, local_only=False):
    library = Path(library).expanduser().resolve()
    match = SELECTION.fullmatch(selection)
    if not match or not library.is_dir():
        raise ValueError("Supply a template ID or items/type/tpl-… path and an existing library.")
    item = match[1]
    path = selection if item != selection else None
    local = local_template(library, item, path)
    if local:
        return local
    record = checked_child(library, "catalog.json")
    catalog = json.loads(record.read_bytes()) if record.is_file() else {}
    if not isinstance(catalog, dict) or not isinstance(catalog.get("_meta", {}), dict):
        raise ValueError("Invalid DesignX catalog.")
    if not path:
        paths = {p for kind, tree in catalog.items() if kind != "_meta" for p in iter_skill_paths(tree)
                 if p.endswith("/" + item) and SELECTION.fullmatch(p)}
        if len(paths) > 1:
            raise ValueError(f"Ambiguous catalog paths for {item}. Supply the selected skill_path.")
        path = next(iter(paths), None)
    sources = TemplateSources(library, catalog.get("_meta", {}))
    candidates = sources.ordered(item, selected=True)
    problems = []
    for source in candidates:
        if source[2] is not None:
            try:
                local = cached_template(library, source, item, path)
                if local:
                    return local
            except assets.ERRORS as error:
                problems.append(str(error))
    local = earlier_copy(library, candidates, item, path)
    if local:
        return local
    if local_only:
        raise ValueError(f"No complete local template for {item}.")
    indexes = {}
    for candidate in candidates:
        try:
            source = sources.pin(candidate)
            row = assets.lookup(source, item, indexes)
            if not row:
                problems.append(f"{source[1]} does not list {item}.")
                continue
            bundle = assets.verified_bundle(source, row)
            return install(library, source, row, bundle, path)
        except assets.ERRORS as error:
            problems.append(f"{candidate[1]}: {error}")
    raise ValueError(f"Cannot retrieve {item}. " + " ".join(problems))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dx retrieve", description=__doc__)
    parser.add_argument("selection", help="Template ID or skill_path returned by dx search")
    parser.add_argument("--directory", type=Path, default=ROOT, help="Selected local template workspace")
    parser.add_argument("--local-only", action="store_true", help="Use only local files, without network requests")
    args = parser.parse_args(argv)
    try:
        result = retrieve(args.directory, args.selection, local_only=args.local_only)
    except assets.ERRORS as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    configure_utf8()
    raise SystemExit(main())

"""Materialize ordered page previews for the final search results only."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

from archive_template import asset_digest
from library_paths import checked_child, is_portable_path
from dataset_platform import COMMANDS, source_platform
from first_use import HF_DATASET
from preview_paths import preview_path, row_preview_names, save_preview, validate_preview


ROOT = Path(__file__).resolve().parents[2]
ERRORS = (OSError, ValueError, KeyError, TypeError, ImportError, BadZipFile, RuntimeError, SyntaxError)


def source_key(source):
    if not isinstance(source, dict):
        raise ValueError("Invalid preview source.")
    repo, revision, path = (source.get(key) for key in ("repo_id", "revision", "path"))
    if (not is_portable_path(repo)
            or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII)
            or not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision)
            or not is_portable_path(path)):
        raise ValueError("Expected a pinned Dataset catalog for previews.")
    platform = source.get("platform") or source_platform(repo) or "hf"
    if platform not in COMMANDS:
        raise ValueError("Unknown preview platform.")
    return platform, repo, revision, PurePosixPath(path).parent


def sources(library, meta, item):
    overrides = meta.get("designx_item_sources", {})
    if not isinstance(overrides, dict):
        raise ValueError("Invalid template source overrides.")
    if item in overrides:
        yield source_key(overrides[item])
        return
    for name in ("sync-base", "upstream-source", "catalog-source"):
        record = checked_child(library, f".designx/{name}.json")
        if record.is_file():
            yield source_key(json.loads(record.read_bytes()))
    for key in ("designx_catalog_source", "designx_source"):
        if key in meta:
            yield source_key(meta[key])


def download(source, name):
    platform, repo, revision, folder = source
    if platform == "ms":
        from ms_hub import download_file
    else:
        from huggingface_hub import hf_hub_download as download_file
    try:
        return Path(download_file(repo, filename=str(folder / name), revision=revision, repo_type="dataset"))
    except Exception as error:
        # SDK exceptions can contain signed URLs. Only surface the pinned relative name.
        raise OSError(f"Cannot retrieve {name} at {repo}@{revision}.") from error


def lookup(source, item, indexes):
    if source not in indexes:
        try:
            rows = json.loads(download(source, "browse/templates.json").read_bytes())
            by_id = {row["id"]: row for row in rows}
            if len(by_id) != len(rows):
                raise ValueError("Duplicate template in browse index.")
            indexes[source] = by_id
        except ERRORS as error:
            indexes[source] = error
    index = indexes[source]
    if isinstance(index, Exception):
        raise index
    return index.get(item)


def cached(path):
    try:
        validate_preview(path)
        return True
    except (OSError, ValueError, SyntaxError):
        return False


def store(path, *, image=None, original=None):
    """Never leave a truncated preview in the shared cache."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "page.webp"
        if image is not None:
            save_preview(image, staged)
        else:
            shutil.copyfile(original, staged)
        validate_preview(staged)
        staged.replace(path)


def local_pages(library, skill_path, item):
    record = checked_child(library, f"{skill_path}/metadata.json")
    if not record.is_file():
        return None
    metadata = json.loads(record.read_bytes())
    if not isinstance(metadata, dict):
        raise ValueError("Invalid local template metadata.")
    refs = metadata.get("reference_assets")
    if metadata.get("id") != item or not isinstance(refs, list) or not refs:
        raise ValueError("Invalid local template ID or reference list.")
    images = [checked_child(record.parent / "assets", ref) for ref in refs]
    if not all(image.is_file() for image in images):
        raise ValueError("Missing local reference image.")
    targets = [checked_child(library, ".designx-cache/local/" + preview_path(item, page))
               for page in range(1, len(images) + 1)]
    missing = [(path, image) for path, image in zip(targets, images) if not cached(path)]
    if missing:
        digest = asset_digest(zip(refs, images))
        if item != "tpl-" + digest[:20] or metadata.get("sha256", digest) != digest:
            raise ValueError("Local reference images disagree with the template ID.")
        for path, image in missing:
            store(path, image=image)
    return targets


def legacy_pages(source, row, targets, missing):
    """An old multi-page row only hosts a cover. Recover all pages from its verified ZIP."""
    platform, _, _, _ = source
    commands = str(ROOT / COMMANDS[platform] / "commands")
    if commands not in sys.path:
        sys.path.insert(0, commands)
    from push.package_files import validate_bundle

    item = row["id"]
    if (row["download"] != f"bundles/{item}.zip"
            or not re.fullmatch(rf"items/[a-z0-9-]+/{item}", row["source_path"])):
        raise ValueError("Invalid template bundle path.")
    bundle = download(source, row["download"])
    validate_bundle(bundle, row)
    prefix = row["source_path"]
    with ZipFile(bundle) as archive:
        refs = json.loads(archive.read(f"{prefix}/metadata.json"))["reference_assets"]
        for i in missing:
            with archive.open(f"{prefix}/assets/{refs[i]}") as image:
                store(targets[i], image=image)


def cache_paths(library, source, item, pages):
    platform, _, revision, folder = source
    cache = ".designx-cache/modelscope" if platform == "ms" else ".designx-cache"
    return [checked_child(library, str(PurePosixPath(cache, revision, folder, preview_path(item, page))))
            for page in range(1, pages + 1)]


def download_page(source, name, target):
    store(target, original=download(source, name))


def remote_pages(library, source, row, expected, downloads):
    item, pages = row["id"], row["pages"]
    # Bound expansion of an untrusted browse count when no indexed geometry is available.
    if (type(pages) is not int or pages < 1 or expected not in (None, pages)
            or (expected is None and pages > 10000)):
        raise ValueError("Invalid or inconsistent browse page count.")
    platform, repo, _, _ = source
    official = platform == "hf" and repo.casefold() == HF_DATASET.casefold()
    names = row_preview_names(row, allow_shards=official)
    targets = cache_paths(library, source, item, pages)
    missing = [i for i, path in enumerate(targets) if not cached(path)]
    errors = []
    if missing and len(names) < pages:
        try:
            legacy_pages(source, row, targets, missing)
        except ERRORS as error:
            errors.append(str(error))
            if not cached(targets[0]):
                try:
                    store(targets[0], original=download(source, names[0]))
                except ERRORS as cover_error:
                    errors.append(str(cover_error))
    else:
        jobs = [downloads.submit(download_page, source, names[i], targets[i]) for i in missing]
        for job in jobs:
            try:
                job.result()
            except ERRORS as error:
                errors.append(str(error))
    if errors:
        absent = {i + 1 for i in missing if not cached(targets[i])}
        return {"pages": pages, "previews": [str(path) for i, path in enumerate(targets, 1) if i not in absent],
                "missing_preview_pages": sorted(absent), "preview_error": errors[0]}
    return {"pages": pages, "previews": list(map(str, targets))}


def attach_previews(library, meta, results, *, local_only=False):
    """Keep ranking and usable results intact when a source or page is unavailable."""
    indexes = {}
    ms_scripts = str(ROOT / COMMANDS["ms"] / "designx-dataset-release/scripts")
    if not local_only and ms_scripts not in sys.path:
        sys.path.append(ms_scripts)
    jobs = []
    # Bound page downloads across all matches, including a single long presentation.
    with ThreadPoolExecutor(max_workers=6) as downloads, ThreadPoolExecutor(max_workers=4) as pool:
        for result in results:
            skill_path = result["skill_path"]
            item = skill_path.rsplit("/", 1)[-1]
            if not re.fullmatch(r"tpl-[a-f0-9]{20}", item):
                continue
            problem = None
            try:
                local = local_pages(library, skill_path, item)
                if local:
                    result.update(pages=len(local), previews=list(map(str, local)))
                    continue
            except ERRORS as error:
                problem = str(error)
            if local_only:
                if problem:
                    result.update(previews=[], preview_error=problem)
                continue
            try:
                for source in sources(library, meta, item):
                    if result["pages"]:
                        paths = cache_paths(library, source, item, result["pages"])
                        if all(cached(path) for path in paths):
                            result["previews"] = list(map(str, paths))
                            break
                    try:
                        row = lookup(source, item, indexes)
                    except ERRORS as error:
                        problem = str(error)
                        continue
                    if row:
                        job = pool.submit(remote_pages, library, source, row, result["pages"], downloads)
                        jobs.append((result, job))
                        break
                    problem = problem or "Template absent from pinned browse indexes."
                else:
                    if problem:
                        result.update(previews=[], preview_error=problem)
            except ERRORS as error:
                result.update(previews=[], preview_error=str(error))
        for result, job in jobs:
            try:
                result.update(job.result())
            except ERRORS as error:
                result.update(previews=[], preview_error=str(error))

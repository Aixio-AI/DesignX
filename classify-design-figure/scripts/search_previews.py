"""Materialize ordered page previews for the final search results only."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from threading import Lock
from zipfile import BadZipFile, ZipFile

from archive_template import asset_digest
from library_paths import checked_child, local_skill_paths
from dataset_platform import COMMANDS
from first_use import HF_DATASET
from preview_paths import bundle_path_matches, preview_path, row_preview_names, save_preview, validate_preview
from template_sources import ROOT, TemplateSources


ERRORS = (OSError, ValueError, KeyError, TypeError, ImportError, BadZipFile, RuntimeError, SyntaxError)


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


def browse_index(path):
    rows = json.loads(path.read_bytes())
    if not isinstance(rows, list):
        raise ValueError("Invalid browse index.")
    by_id = {row["id"]: row for row in rows}
    if len(by_id) != len(rows):
        raise ValueError("Duplicate template in browse index.")
    return by_id


def lookup(source, item, indexes):
    if source not in indexes:
        try:
            indexes[source] = browse_index(download(source, "browse/templates.json"))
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


def local_references(library, skill_path, item):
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
    return metadata, images


def check_identity(metadata, images):
    digest = asset_digest(zip(metadata["reference_assets"], images))
    if metadata["id"] != "tpl-" + digest[:20] or metadata.get("sha256", digest) != digest:
        raise ValueError("Local reference images disagree with the template ID.")


def local_pages(library, skill_path, item, *, template_root=None):
    local = local_references(template_root or library, skill_path, item)
    if not local:
        return None
    metadata, images = local
    targets = [checked_child(library, ".designx-cache/local/" + preview_path(item, page))
               for page in range(1, len(images) + 1)]
    missing = [(path, image) for path, image in zip(targets, images) if not cached(path)]
    if missing:
        check_identity(metadata, images)
        for path, image in missing:
            store(path, image=image)
    return targets


def verified_bundle(source, row, bundle=None):
    """Verify the source-relative path before downloading, and all members before use."""
    platform, repo, _, _ = source
    item, name = row["id"], row["download"]
    official = platform == "hf" and repo.casefold() == HF_DATASET.casefold()
    if (not re.fullmatch(r"tpl-[0-9a-f]{20}", item)
            or not re.fullmatch(rf"items/[a-z0-9]+(?:-[a-z0-9]+)*/{item}", row["source_path"])
            or not bundle_path_matches(name, item, legacy_shards=official)
            or (platform == "ms" and name != f"bundles/{item}.zip")
            or type(row["pages"]) is not int or row["pages"] < 1):
        raise ValueError("Invalid template bundle path or page count.")
    commands = str(ROOT / COMMANDS[platform] / "commands")
    if commands not in sys.path:
        sys.path.insert(0, commands)
    from push.package_files import validate_bundle

    if bundle is None:
        bundle = download(source, name)
    validate_bundle(bundle, row)
    return bundle


def legacy_pages(source, row, targets, missing):
    """An old multi-page row only hosts a cover. Recover all pages from its verified ZIP."""
    bundle = verified_bundle(source, row)
    prefix = row["source_path"]
    with ZipFile(bundle) as archive:
        refs = json.loads(archive.read(f"{prefix}/metadata.json"))["reference_assets"]
        for i in missing:
            with archive.open(f"{prefix}/assets/{refs[i]}") as image:
                store(targets[i], image=image)


def revision_cache(library, source):
    platform, _, revision, _ = source
    cache = ".designx-cache/modelscope" if platform == "ms" else ".designx-cache"
    return checked_child(library, f"{cache}/{revision}")


def cache_paths(library, source, item, pages):
    cache = revision_cache(library, source)
    return [checked_child(cache, str(source[3] / preview_path(item, page)))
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
    names = row_preview_names(row, allow_shards=platform == "hf", legacy_shards=official)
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
    """Rank once. For each match, finish one source before falling back to the next."""
    sources = TemplateSources(library, meta) if not local_only else None
    indexes, index_lock = {}, Lock()

    def resolve(result):
        skill_path = result["skill_path"]
        item = skill_path.rsplit("/", 1)[-1]
        if not re.fullmatch(r"tpl-[a-f0-9]{20}", item):
            return
        problem, partial = None, None
        try:
            for path in local_skill_paths(library, item, skill_path):
                try:
                    local = local_pages(library, path, item)
                    if local:
                        result.update(pages=len(local), previews=list(map(str, local)))
                        return
                except ERRORS as error:
                    problem = str(error)
        except ERRORS as error:
            problem = str(error)
        if sources:
            try:
                candidates = sources.ordered(item)
            except ERRORS as error:
                candidates, problem = [], str(error)
            # A complete local copy from any known revision beats a remote Dev lookup.
            pages = result["pages"]
            for source in candidates:
                if source[2] is None:
                    continue
                try:
                    local = local_pages(library, skill_path, item, template_root=revision_cache(library, source))
                    if local:
                        result.update(pages=len(local), previews=list(map(str, local)))
                        return
                    if type(pages) is int and 0 < pages <= 10000:
                        paths = cache_paths(library, source, item, pages)
                        if all(cached(path) for path in paths):
                            result["previews"] = list(map(str, paths))
                            return
                except ERRORS as error:
                    problem = str(error)
            for candidate in candidates:
                try:
                    # Only the shared indexes are serialized. Page downloads stay concurrent.
                    with index_lock:
                        source = sources.pin(candidate)
                        row = lookup(source, item, indexes)
                    if not row:
                        problem = problem or "Template absent from pinned browse indexes."
                        continue
                    found = remote_pages(library, source, row, pages, downloads)
                    if "preview_error" not in found:
                        result.update(found)
                        return
                    if partial is None or len(found["previews"]) > len(partial["previews"]):
                        partial = found
                except ERRORS as error:
                    problem = str(error)
        if partial:
            result.update(partial)
        elif problem:
            result.update(previews=[], preview_error=problem)

    with ThreadPoolExecutor(max_workers=6) as downloads, ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(resolve, results))

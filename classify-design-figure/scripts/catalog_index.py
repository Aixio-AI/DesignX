"""Stage and install catalog, offline index, and local author events together."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys

from library_paths import checked_child, template_directory, template_paths_by_id


INDEX_SCHEMA = "designx-search-index-v1"
INDEX_ROW_LIMIT = 1024 * 1024
INDEX_LABEL_LISTS = (
    "subject_path", "visual_styles", "color_palettes", "aspect_ratios",
    "aspect_ratio_keywords",
)
INDEX_FIELDS = (*INDEX_LABEL_LISTS, "image_geometry", "structure", "content_keywords", "style", "content")


def search_document(metadata):
    data = json.dumps({name: metadata[name] for name in INDEX_FIELDS if name in metadata},
                      ensure_ascii=False, separators=(",", ":"))
    if len(data.encode("utf-8")) > INDEX_ROW_LIMIT:
        raise ValueError("Template search metadata exceeds the search index row limit.")
    return data


def _initial_ledger(library, meta):
    """An offline library may be unbound. Never impersonate a source or reset a personal history."""
    from clone.clone_records import empty_author_log
    from dataset_platform import OFFICIAL

    if checked_child(library, ".designx/sync-base.json").exists():
        raise ValueError("Restore operations.json from the personal Dataset before archiving.")
    origin = meta.get("designx_catalog_source") or meta.get("designx_source")
    for marker in ("catalog-source.json", "upstream-source.json"):
        source = checked_child(library, ".designx/" + marker)
        if source.exists():
            origin = json.loads(source.read_text(encoding="utf-8-sig"))
            break
    if origin is None:
        return {"base": {}, "operations": []}
    if (not isinstance(origin, dict) or not isinstance(origin.get("repo_id"), str)
            or origin["repo_id"].casefold() not in OFFICIAL
            or not all(isinstance(origin.get(k), str) for k in ("revision", "path"))):
        raise ValueError("Restore the original operations.json or verify the pinned official source before archiving.")
    return empty_author_log(origin)


def _stage_additions(library, stage, previous, additions, meta):
    from clone.clone_records import validate_operations
    from operations import append_entries, operation_time
    from pull.log_merge import read_log
    from pull.pull_records import encoded

    log = checked_child(library, "operations.json")
    if log.exists():
        ledger, history = read_log(library)
        if ledger["base"]:
            validate_operations(log)
        elif _initial_ledger(library, meta)["base"]:
            raise ValueError("Restore the original operations.json for this pinned library before archiving.")
        # Inherited catalog entries need no author event. Existing recorded events
        # must agree with the pre-archive state, including delete/re-add sequences.
        by_id = template_paths_by_id(previous)
        for item, event in {row["item_id"]: row for row in history}.items():
            expected = event["path"] if event["op"] == "add" else None
            if by_id.get(item) != expected:
                raise ValueError(f"Reconcile operations.json with the catalog for {item} before archiving.")
    else:
        ledger = _initial_ledger(library, meta)

    entries = [{"op": "add", "item_id": path.rsplit("/", 1)[1], "path": path} for path in additions]
    if append_entries(ledger, entries, operation_time(None), official=False) != len(entries):
        raise ValueError("The author log already contains one of the proposed additions.")
    (stage / log.name).write_bytes(encoded(ledger))
    if ledger["base"]:
        validate_operations(stage / log.name)
    read_log(stage)
    return ledger["operations"][-len(entries):]


def _local_documents(library, paths):
    """Bootstrap a complete local index only when every old path can be resolved."""
    from search_catalog import valid_search_metadata

    for path in sorted(paths):
        metadata = checked_child(template_directory(library, path), "metadata.json")
        if not metadata.is_file():
            raise ValueError(f"Restore search-index.sqlite3 before archiving. Missing metadata for {path}.")
        record = json.loads(metadata.read_text(encoding="utf-8-sig"))
        if not valid_search_metadata(record) or record.get("id", path.rsplit("/", 1)[1]) != path.rsplit("/", 1)[1]:
            raise ValueError(f"Cannot reconstruct a valid search document for {path}.")
        yield path, search_document(record)


def _stage_index(library, stage, index, documents, previous, rebuild):
    destination = stage / index.name
    if index.exists():
        shutil.copyfile(index, destination)
    with closing(sqlite3.connect(destination)) as db, db:
        db.execute("PRAGMA trusted_schema = OFF")
        if db.execute("SELECT 1 FROM sqlite_schema WHERE type='trigger' LIMIT 1").fetchone():
            raise ValueError("Refusing to modify a search index with unexpected triggers.")
        if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise ValueError("Cannot prepare a standalone search index.")
        if not index.exists():
            db.execute("CREATE TABLE header(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.executemany("INSERT INTO header VALUES(?, ?)", [
                ("schema_version", INDEX_SCHEMA), ("catalog_sha256", "")])
            db.execute("CREATE TABLE templates(path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID")
            db.executemany("INSERT INTO templates VALUES(?, ?)", _local_documents(library, previous))
        elif rebuild:
            header = dict(db.execute("SELECT key, value FROM header"))
            if header.get("schema_version") != INDEX_SCHEMA:
                raise ValueError("Unsupported search index schema.")
            db.execute("DELETE FROM templates")
        db.executemany("INSERT INTO templates(path, document) VALUES (?, ?)", documents.items())
        digest = hashlib.sha256((stage / "catalog.json").read_bytes()).hexdigest()
        if db.execute("UPDATE header SET value=? WHERE key='catalog_sha256'", (digest,)).rowcount != 1:
            raise ValueError("Expected one search index catalog hash.")


def install_catalog(catalog_path, staged_catalog, paths, documents, *, rebuild=False, additions=()):
    """Under archive_lock, stage and verify all records before moving any new templates.

    Additions are new template paths relative to the staging directory, in batch order.
    A facet rebuild only refreshes an existing index and never appends author events.
    """
    library = catalog_path.parent
    index = checked_child(library, "search-index.sqlite3")
    if not index.exists() and not additions:
        staged_catalog.replace(catalog_path)
        return []
    from dataset_platform import COMMANDS, workspace_platform

    platform = workspace_platform(library) or "hf"
    previous_path = sys.path[:]
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / COMMANDS[platform] / "commands"))
    try:
        from clone.clone_records import catalog_paths, validate_catalog_index
        from pull.pull_records import JOURNAL, install_records
    finally:
        sys.path[:] = previous_path

    if checked_child(library, JOURNAL).exists():
        raise ValueError("Recover the interrupted workspace synchronization before editing this catalog.")
    for suffix in ("-wal", "-journal"):
        sidecar = checked_child(library, index.name + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("Finish the pending search index transaction before editing this catalog.")
    stage = staged_catalog.parent
    expected = set(paths)
    if index.exists() and not rebuild:
        validate_catalog_index(library)
    events = []
    names = [catalog_path.name, index.name]
    if additions:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
        previous = catalog_paths(catalog)
        if (previous.intersection(additions) or previous.union(additions) != expected
                or set(additions) != set(documents)):
            raise ValueError("The staged additions do not match the catalog and search documents.")
        events = _stage_additions(library, stage, previous, additions, catalog["_meta"])
        names.append("operations.json")
    else:
        previous = set()
    _stage_index(library, stage, index, documents, previous, rebuild)
    validate_catalog_index(stage)
    checked_child(library, ".designx").mkdir(exist_ok=True)
    moved = []
    try:
        for path in additions:
            source = template_directory(stage, path)
            target = template_directory(library, path)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise ValueError(f"Refusing to replace existing template files at {target}.")
            source.rename(target)
            moved.append((source, target))
        install_records(library, stage, names)
    except BaseException:
        for source, target in reversed(moved):
            target.rename(source)
        raise
    return events

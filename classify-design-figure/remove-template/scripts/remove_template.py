#!/usr/bin/env python3
"""Remove one exact ID from the three local DesignX records, keeping its assets."""
import argparse
from contextlib import closing, nullcontext
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "skills" / "designx" / "scripts"))
from dataset_platform import COMMANDS, workspace_platform
from portable_files import checked_child


def matching_leaves(catalog, item_id):
    """Walk a validated v5 tree without searching metadata or changing its vocabulary."""
    def visit(nodes, depth):
        if depth == 7:
            for path in nodes:
                if path.rsplit("/", 1)[-1] == item_id:
                    yield nodes, path
            return
        for node in nodes:
            yield from visit(next(iter(node.values())), depth + 1)

    for label, nodes in catalog.items():
        if label != "_meta":
            yield from visit(nodes, 1)


def stage_index(source, output, path, digest):
    # Copy the index itself, never the template files or a writable hard link.
    shutil.copyfile(source, output)
    with closing(sqlite3.connect(output)) as db, db:
        if db.execute("PRAGMA journal_mode=DELETE").fetchone()[0] != "delete":
            raise ValueError("Cannot prepare a standalone SQLite index.")
        if db.execute("DELETE FROM templates WHERE path = ?", (path,)).rowcount != 1:
            raise ValueError("Expected exactly one matching index entry.")
        if db.execute("UPDATE header SET value = ? WHERE key = 'catalog_sha256'", (digest,)).rowcount != 1:
            raise ValueError("Expected exactly one catalog hash in the index.")


def remove(library, item_id, dry_run):
    if not library.is_dir() or library.is_symlink():
        raise ValueError(f"Expected a local DesignX library at {library}.")
    # Load the same offline record validators and recovery journal as this workspace's sync commands.
    platform = workspace_platform(library) or "hf"
    sys.path.insert(0, str(ROOT / COMMANDS[platform] / "commands"))
    from clone.clone_records import RECORDS, read_object, validate_catalog_index, validate_operations
    from operations import TEMPLATE_ID, append_entries, matches, new_event_id, operation_time
    from pull.log_merge import read_log
    from pull.pull_records import JOURNAL, encoded, install_records, locked_workspace

    if not matches(item_id, TEMPLATE_ID):
        raise ValueError("Use a full template ID: tpl- followed by 20 lowercase hexadecimal digits.")
    for name in RECORDS:
        if not checked_child(library, name).is_file():
            raise ValueError(f"Missing local library record: {library / name}")
    if dry_run:
        # Preview must not create state or trigger recovery of an interrupted sync.
        if checked_child(library, JOURNAL).exists():
            raise ValueError("Finish recovering the previous library update before previewing.")
        for suffix in ("-wal", "-journal"):
            sidecar = checked_child(library, "search-index.sqlite3" + suffix)
            if sidecar.exists() and sidecar.stat().st_size:
                raise ValueError(f"Finish the pending SQLite transaction first: {sidecar}")

    with nullcontext() if dry_run else locked_workspace(library):
        validate_catalog_index(library)
        ledger, _ = read_log(library)
        if ledger["base"]:  # A new, unbound local library has an empty base.
            validate_operations(library / "operations.json")
        catalog = read_object((library / "catalog.json").read_text(encoding="utf-8"))
        found = list(matching_leaves(catalog, item_id))
        if not found:
            return {"status": "not-found", "item_id": item_id}
        if len(found) != 1:
            raise ValueError(f"Multiple catalog entries share ID {item_id}.")
        leaf, path = found[0]
        leaf.remove(path)
        sources = catalog["_meta"].get("designx_item_sources", {})
        if not isinstance(sources, dict):
            raise ValueError("Invalid per-template source map in catalog.json.")
        sources.pop(item_id, None)
        event = {"op": "delete", "item_id": item_id, "path": path, "event_id": new_event_id()}
        append_entries(ledger, [event], operation_time(None), official=False)
        result = {"item_id": item_id, "path": path}
        if dry_run:
            return {"status": "dry-run", **result}

        with tempfile.TemporaryDirectory(prefix=".remove-", dir=library) as tmp:
            stage = Path(tmp)
            data = encoded(catalog)
            (stage / "catalog.json").write_bytes(data)
            (stage / "operations.json").write_bytes(encoded(ledger))
            index = "search-index.sqlite3"
            stage_index(library / index, stage / index, path, hashlib.sha256(data).hexdigest())
            validate_catalog_index(stage)
            read_log(stage)
            install_records(library, stage)
        return {"status": "removed", **result, "event_id": event["event_id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("item_id", help="One complete template ID (tpl- and 20 lowercase hex digits)")
    parser.add_argument("--library", type=Path, default=ROOT, help="Local author library (default: this checkout)")
    parser.add_argument("--dry-run", action="store_true", help="Check and preview the removal without writing")
    args = parser.parse_args()
    try:
        result = remove(args.library.absolute(), args.item_id, args.dry_run)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"Cannot remove template: {exc}\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

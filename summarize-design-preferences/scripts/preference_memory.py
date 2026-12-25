#!/usr/bin/env python3
"""Record explicit template choices and aggregate contextual preferences."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import unicodedata


DEFAULT_LIBRARY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DEFAULT_LIBRARY / "classify-design-figure" / "scripts"))
sys.path.insert(0, str(DEFAULT_LIBRARY / "skills" / "designx" / "scripts"))
from portable_files import (checked_child, is_portable_path, portable_path_key,
                            sqlite_read_uri, template_paths_by_id)
from preference_features import FACETS, _MAX_LABELS as MAX_LABELS, normalize_profile
from preference_model import normalize_context
from stdio_utf8 import configure_utf8


DEFAULT_DB = DEFAULT_LIBRARY / ".designx-state" / "preferences.sqlite3"
CONTEXT_FIELDS = ("type", "scenario", "purpose")
SCHEMA = """
CREATE TABLE IF NOT EXISTS designx_preference_choices (
    event_id TEXT PRIMARY KEY,
    type_key TEXT NOT NULL,
    scenario_key TEXT NOT NULL,
    purpose_key TEXT NOT NULL,
    template_path TEXT NOT NULL,
    traits_json TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)
"""
SUMMARY_SCHEMA = """
CREATE TABLE IF NOT EXISTS designx_preference_summaries (
    type_key TEXT NOT NULL,
    scenario_key TEXT NOT NULL,
    purpose_key TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    PRIMARY KEY (type_key, scenario_key, purpose_key)
) WITHOUT ROWID
"""
CASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS designx_preference_cases (
    event_id TEXT PRIMARY KEY REFERENCES designx_preference_choices(event_id) ON DELETE CASCADE,
    context_json TEXT NOT NULL,
    profile_json TEXT NOT NULL,
    shown_json TEXT NOT NULL,
    position INTEGER CHECK (position BETWEEN 1 AND 10)
) WITHOUT ROWID
"""


def label(value):
    if not isinstance(value, str):
        raise ValueError("Expected a text label")
    value = " ".join(unicodedata.normalize("NFKC", value).split())
    if not value or len(value) > 160 or any(not char.isprintable() for char in value):
        raise ValueError("Labels must contain 1 to 160 printable characters")
    return value


def key(value):
    return label(value).casefold()


def template_path(value):
    parts = value.split("/")
    if (
        len(parts) < 3 or parts[0] != "items" or not is_portable_path(value)
        or any(not char.isprintable() for char in value)
    ):
        raise ValueError("Use a catalog-relative template path under items/")
    return value


def selection_input(args):
    payload = {}
    if args.selection is not None:
        raw = sys.stdin.read() if args.selection == "-" else Path(args.selection).read_text(encoding="utf-8-sig")
        payload = json.loads(raw)
        if not isinstance(payload, dict) or payload.keys() - {"context", "shown"}:
            raise ValueError("--selection expects a JSON object with context and optional shown")
    context = payload.get("context", {})
    if not isinstance(context, dict):
        raise ValueError("selection.context must be an object")
    for name in CONTEXT_FIELDS:
        flag = getattr(args, name)
        if flag is None and name not in context:
            raise ValueError(f"Supply --{name} or selection.context.{name}")
        if flag is not None:
            if name in context and key(context[name]) != key(flag):
                raise ValueError(f"--{name} conflicts with selection.context.{name}")
            context.setdefault(name, flag)
    context = normalize_context(context)
    if "shown" not in payload:
        return context, [], None

    shown, seen, position = [], set(), None
    rows = payload["shown"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 10:
        raise ValueError("selection.shown must list 1 to 10 templates in display order")
    chosen = portable_path_key(template_path(args.template_path).rsplit("/", 1)[-1])
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict) or row.keys() - {"id", "traits", "features"}:
            raise ValueError(f"Shown template {number} needs id and optional traits or features")
        item = row.get("id")
        if not is_portable_path(item) or not item.isprintable() or item != item.strip():
            raise ValueError(f"Invalid template ID or relative path for shown template {number}")
        if "/" in item:
            template_path(item)
        identity = portable_path_key(item.rsplit("/", 1)[-1])
        if identity in seen:
            raise ValueError(f"Duplicate template ID in selection.shown at position {number}")
        seen.add(identity)
        if identity == chosen:
            position = number
        try:
            profile = normalize_profile(row.get("traits", {}), row.get("features", {}))
        except ValueError as error:
            raise ValueError(f"Invalid traits or features for shown template {number}: {error}") from error
        shown.append({"id": item, "profile": profile})
    if position is None:
        raise ValueError("selection.shown must include the selected template")
    return context, shown, position


def indexed_choice(library, selected):
    """Use the same read-only index checks as search, without its partial-results fallback."""
    from archive_template import iter_skill_paths
    from search_catalog import indexed_metadata, open_search_index

    catalog_path = checked_child(library, "catalog.json")
    if not catalog_path.is_file() or not checked_child(library, "search-index.sqlite3").is_file():
        raise ValueError("Need the local template or a matching catalog.json and search-index.sqlite3")
    for suffix in ("-wal", "-journal"):
        sidecar = checked_child(library, "search-index.sqlite3" + suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("Finish the pending search index transaction before recording a choice")

    raw = catalog_path.read_bytes()
    catalog = json.loads(raw.decode("utf-8-sig"))
    meta = catalog.get("_meta") if isinstance(catalog, dict) else None
    if not isinstance(meta, dict) or meta.get("schema_version") != "5.0":
        raise ValueError("Expected a DesignX catalog with schema version 5.0")
    paths = template_paths_by_id(
        path for kind, tree in catalog.items() if kind != "_meta" for path in iter_skill_paths(tree)
    )
    item = selected.rsplit("/", 1)[-1]
    if selected.count("/") != 2 or paths.get(portable_path_key(item)) != selected:
        raise ValueError("Selected template path is absent from the current catalog")

    index = open_search_index(catalog_path, hashlib.sha256(raw).hexdigest(), catalog=catalog)
    if index is None:
        raise ValueError("Could not verify search-index.sqlite3 against the selected catalog.json")
    with closing(index):
        data = indexed_metadata(index, selected)
    if data is None or data.get("id", item) != item:
        raise ValueError("Missing or invalid search metadata for the selected template")
    structure = data.get("structure", {})
    forms = structure.get("forms", []) if isinstance(structure, dict) else None
    if not isinstance(forms, list) or any(not isinstance(form, str) for form in forms):
        raise ValueError("Invalid layout tags in the selected index entry")
    return data


def inspected_traits(library, selected, flags):
    library = library.resolve()
    directory = checked_child(library, template_path(selected))
    metadata = checked_child(directory, "metadata.json")
    skill = checked_child(directory, "SKILL.en.md")
    data = None
    if metadata.is_file():
        data = json.loads(metadata.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or data.get("id") != directory.name:
            raise ValueError("Template metadata does not match the selected catalog entry")
    use_index = data is None or not skill.is_file()
    if use_index:
        data = indexed_choice(library, selected)

    values = defaultdict(dict)

    def add(facet, value):
        value = label(value)
        normalized = key(value)
        values[facet][normalized] = min(value, values[facet].get(normalized, value))

    structure = data.get("structure")
    for facet, tags in (
        ("visual_style", data.get("visual_styles")),
        ("color_palette", data.get("color_palettes")),
        ("layout", structure.get("forms") if isinstance(structure, dict) else None),
    ):
        if isinstance(tags, list):
            for value in tags:
                if isinstance(value, str) and value.strip():
                    add(facet, value)
    if use_index and not values:
        raise ValueError("No usable style, palette or layout tags in the selected index entry")
    for flag in flags:
        facet, separator, value = flag.partition("=")
        if not separator or facet not in FACETS:
            raise ValueError(f"Use --trait NAME=VALUE with one of {', '.join(sorted(FACETS))}")
        add(facet, value)
    return {facet: [tags[k] for k in sorted(tags)] for facet, tags in sorted(values.items())}


def check_windows_privacy(database, *, create=False, directory_only=False):
    """Check or create private storage, optionally stopping before the database file."""
    if not os.environ.get("SystemRoot"):
        raise ValueError("Cannot locate the Windows system directory to check private storage")
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Elevated tokens can default to Administrators as the owner. Set an explicit
    # user owner and protected DACL at creation, never change an existing ACL.
    script = """
    $ErrorActionPreference = "Stop"
    $sidType = [System.Security.Principal.SecurityIdentifier]
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    # Current user, Owner Rights, SYSTEM and local Administrators.
    $allowed = $user, "S-1-3-4", "S-1-5-18", "S-1-5-32-544"
    function Assert-PrivateStorage($path, $directory) {
        if ([IO.File]::GetAttributes($path) -band [IO.FileAttributes]::ReparsePoint) { exit 11 }
        if ($directory) { $acl = [IO.Directory]::GetAccessControl($path) }
        else { $acl = [IO.File]::GetAccessControl($path) }
        if ($acl.GetOwner($sidType).Value -ne $user) { exit 12 }
        $rules = $acl.GetAccessRules($true, $true, $sidType)
        if (!$rules.Count) { exit 13 }
        foreach ($rule in $rules) {
            if ($rule.AccessControlType -eq "Allow" -and $rule.IdentityReference.Value -notin $allowed) {
                exit 14
            }
        }
    }
    $dir = $env:DX_STATE_DIR
    $file = $env:DX_STATE_FILE
    $create = $env:DX_STATE_CREATE -eq "1"
    if ($create -and ![IO.Directory]::Exists($dir)) {
        $security = [System.Security.AccessControl.DirectorySecurity]::new()
        $security.SetSecurityDescriptorSddlForm("O:$($user)D:P(A;OICI;FA;;;$user)")
        [void][IO.Directory]::CreateDirectory($dir, $security)
    }
    Assert-PrivateStorage $dir $true
    if (!$file) { exit 0 }
    if ($create -and ![IO.File]::Exists($file)) {
        $security = [System.Security.AccessControl.FileSecurity]::new()
        $security.SetSecurityDescriptorSddlForm("O:$($user)D:P(A;;FA;;;$user)")
        try {
            $stream = [IO.FileStream]::new($file, [IO.FileMode]::CreateNew,
                [System.Security.AccessControl.FileSystemRights]::FullControl,
                [IO.FileShare]::None, 4096, [IO.FileOptions]::None, $security)
            $stream.Dispose()
        } catch [IO.IOException] {
            # Another first write may already have created this file.
            if (($_.Exception.HResult -band 65535) -notin 80, 183) { throw }
        }
    }
    Assert-PrivateStorage $file $false
    """
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, "DX_STATE_DIR": str(database.parent),
             "DX_STATE_FILE": "" if directory_only else str(database),
             "DX_STATE_CREATE": "1" if create else "0"},
        capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        reason = {11: "reparse point", 12: "unexpected owner", 13: "empty access rules",
                  14: "shared access"}.get(result.returncode, "access control check failed")
        raise ValueError(f"Could not verify private, user-owned Windows storage at {database.parent} ({reason})")


def init_state(database):
    """Prepare a private directory before a client writes recommendation JSON."""
    directory = database.parent
    if os.name == "nt":
        check_windows_privacy(database, create=True, directory_only=True)
    else:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise ValueError(f"Expected a private, user-owned directory at {directory}")
    return directory


def check_database(path, *, for_write=False):
    """Existing state must be private and stored as a regular file."""
    if path.parent.is_symlink():
        raise ValueError("Preference storage must use a regular directory")
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not for_write or os.name != "nt":
            return False
        check_windows_privacy(path, create=True)
        info = path.lstat()
    else:
        if os.name == "nt":
            check_windows_privacy(path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Preference database must be a regular file")
    if os.name != "nt" and (info.st_mode & 0o077 or info.st_uid != os.geteuid()):
        raise ValueError("Preference database must be a private, owner-controlled regular file")
    return True


def has_table(connection, name):
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def has_timestamps(connection):
    return any(row[1] == "recorded_at" for row in connection.execute("PRAGMA table_info(designx_preference_choices)"))


def legacy_profile(raw_traits):
    """Recover valid evidence independently from old, unbounded label lists."""
    try:
        traits = json.loads(raw_traits)
    except (ValueError, TypeError):
        return {}
    if not isinstance(traits, dict):
        return {}
    result = {}
    for facet, tags in traits.items():
        if facet not in FACETS or not isinstance(tags, list):
            continue
        try:
            result.update(normalize_profile({facet: tags}, {}))
        except ValueError:
            valid = set()
            for value in tags:
                try:
                    detail = normalize_profile({facet: [value]}, {})[facet]
                except ValueError:
                    continue
                valid.update(detail["tags"])
                if len(valid) == MAX_LABELS:
                    break
            if valid:
                result[facet] = {"tags": sorted(valid)}
    return result


def load_cases(database: Path, context: dict):
    """Read this type's confirmed choices newest first, including pre-case events."""
    type_key = key(normalize_context(context)["type"])
    database = database.expanduser().absolute()
    if not check_database(database):
        return []
    cases = []
    with closing(sqlite3.connect(sqlite_read_uri(database), uri=True, timeout=15)) as db:
        if not has_table(db, "designx_preference_choices"):
            return []
        # A left join also covers events written by an older client after the upgrade.
        columns, join = "NULL, NULL, NULL, NULL", ""
        if has_table(db, "designx_preference_cases"):
            columns = "d.context_json, d.profile_json, d.shown_json, d.position"
            join = "LEFT JOIN designx_preference_cases d USING(event_id)"
        stamp = "c.recorded_at" if has_timestamps(db) else "NULL"
        rows = db.execute(
            "SELECT c.type_key, c.scenario_key, c.purpose_key, c.template_path, c.traits_json, "
            f"{stamp} AS chosen_at, {columns} FROM designx_preference_choices c {join} "
            "WHERE c.type_key=? ORDER BY chosen_at DESC, c.rowid DESC", (type_key,)
        )
        for kind, scenario, purpose, path, raw_traits, recorded_at, saved, profile, shown, position in rows:
            displayed, alternatives = None, []
            if saved is None:
                brief = {"type": kind, "scenario": scenario, "purpose": purpose}
                chosen = legacy_profile(raw_traits)
            else:
                brief, chosen = json.loads(saved), json.loads(profile)
                for number, row in enumerate(json.loads(shown), 1):
                    if number == position:
                        displayed = row["profile"]
                    else:
                        alternatives.append(row["profile"])
            cases.append({"context": brief, "id": path, "profile": chosen, "displayed_profile": displayed,
                          "alternatives": alternatives, "position": position, "recorded_at": recorded_at})
    return cases


def aggregate(selected):
    facet_counts = Counter()
    counts = Counter()
    trait_counts = defaultdict(Counter)
    trait_labels = defaultdict(dict)
    for path, raw_traits in selected:
        counts[path] += 1
        for facet, values in json.loads(raw_traits).items():
            # A verified description or measurement can contribute a sample without a label.
            facet_counts[facet] += 1
            for value in values:
                normalized = key(value)
                trait_counts[facet][normalized] += 1
                names = trait_labels[facet]
                names[normalized] = min(value, names.get(normalized, value))

    def ordered(counts):
        return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))

    return {
        "selection_count": sum(counts.values()),
        "facet_counts": dict(facet_counts),
        "templates": [{"template_path": path, "count": n} for path, n in ordered(counts)],
        "traits": {
            facet: [{"value": trait_labels[facet][value], "count": n} for value, n in ordered(counts)]
            for facet, counts in sorted(trait_counts.items())
        },
    }


def scope_summary(connection, keys, *, refresh=False):
    # Empty keys denote the whole scenario or type. User labels cannot be empty.
    where, params = "WHERE type_key=?", keys[:1]
    if keys[1]:
        where, params = where + " AND scenario_key=?", keys[:2]
    if keys[2]:
        where, params = where + " AND purpose_key=?", keys
    if not refresh:
        count = connection.execute(
            "SELECT count(*) FROM designx_preference_choices " + where, params
        ).fetchone()[0]
        if not count:
            return None
        if has_table(connection, "designx_preference_summaries"):
            row = connection.execute(
                "SELECT summary_json FROM designx_preference_summaries "
                "WHERE type_key=? AND scenario_key=? AND purpose_key=?", keys
            ).fetchone()
            if row:
                cached = json.loads(row[0])
                # Older clients can still append events without updating the summary.
                if cached["selection_count"] == count and "facet_counts" in cached:
                    return cached

    summary = aggregate(connection.execute(
        "SELECT template_path, traits_json FROM designx_preference_choices " + where, params
    ))
    if refresh:
        connection.execute(
            "INSERT OR REPLACE INTO designx_preference_summaries "
            "(type_key,scenario_key,purpose_key,summary_json) VALUES (?,?,?,?)",
            (*keys, json.dumps(summary, ensure_ascii=False)),
        )
    return summary


def summarize(connection, context, *, refresh=False):
    result = None
    if connection is not None and has_table(connection, "designx_preference_choices"):
        kind, scenario, purpose = (key(context[field]) for field in CONTEXT_FIELDS)
        for scope, keys in (("exact", (kind, scenario, purpose)), ("same_scenario", (kind, scenario, "")),
                            ("same_type", (kind, "", ""))):
            summary = scope_summary(connection, keys, refresh=refresh)
            if summary and result is None:
                result = {"scope": scope, "context": context, **summary}
                if not refresh:
                    break
    return result or {"scope": "none", "context": context, **aggregate([])}


def record(database, library, context, args, *, shown=(), position=None):
    event_id = args.event_id
    if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,256}", event_id):
        raise ValueError("Event ID must be a stable token of up to 256 letters, digits or ._:/-")
    selected = template_path(args.template_path)
    identity = (*(key(context[field]) for field in CONTEXT_FIELDS), selected)
    if os.name != "nt":
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_database(database, for_write=True)
    with closing(sqlite3.connect(database, timeout=15)) as connection:
        with connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(SCHEMA)
            connection.execute(SUMMARY_SCHEMA)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS designx_preference_choices_context "
                "ON designx_preference_choices(type_key,scenario_key,purpose_key)"
            )
            existing = connection.execute(
                "SELECT type_key,scenario_key,purpose_key,template_path "
                "FROM designx_preference_choices WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing is not None and existing != identity:
                raise ValueError("Event ID already belongs to a different choice")
            if existing is None:
                inspected = inspected_traits(library, selected, args.trait)
                supplied = shown[position - 1]["profile"] if position else {}
                profile = normalize_profile(inspected, supplied)
                # Retain imposed traits in the full case, but do not count them as preferences.
                forced = context.get("forced_facets", ())
                traits = {}
                for facet, detail in profile.items():
                    if facet not in forced:
                        labels = {key(value): value for value in inspected.get(facet, ())}
                        traits[facet] = [labels.get(tag, tag) for tag in detail.get("tags", ())]
                if not has_timestamps(connection):
                    # Historic timestamps are unknown. Only new confirmations get a date.
                    connection.execute("ALTER TABLE designx_preference_choices ADD COLUMN recorded_at TEXT")
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS designx_preference_choices_history "
                    "ON designx_preference_choices(type_key,recorded_at)"
                )
                connection.execute(
                    "INSERT INTO designx_preference_choices "
                    "(event_id,type_key,scenario_key,purpose_key,template_path,traits_json,recorded_at) "
                    "VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)",
                    (event_id, *identity, json.dumps(traits, ensure_ascii=False)),
                )
                connection.execute(CASE_SCHEMA)
                connection.execute(
                    "INSERT INTO designx_preference_cases "
                    "(event_id,context_json,profile_json,shown_json,position) VALUES (?,?,?,?,?)",
                    (event_id, json.dumps(context, ensure_ascii=False), json.dumps(profile, ensure_ascii=False),
                     json.dumps(shown, ensure_ascii=False), position),
                )
            # The event, its presentation details and all three summaries commit together.
            result = summarize(connection, context, refresh=existing is None)
        return {"recorded": existing is None, **result}


def default_database():
    """Resolve one private history for both ranking and recording, independently of the catalog."""
    return Path(os.environ.get("DESIGNX_PREFERENCE_DB") or DEFAULT_DB)


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--db", type=Path, default=default_database(),
                        help="Private preferences file (default: DESIGNX_PREFERENCE_DB or checkout state)")
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-state", help="Create or verify the private directory without opening the database")
    for command in ("read", "record"):
        sub = commands.add_parser(command)
        for name in CONTEXT_FIELDS:
            sub.add_argument("--" + name, required=command == "read")
        if command == "record":
            sub.add_argument("--selection", metavar="FILE",
                             help="UTF-8 JSON with context and optional ordered shown templates. Use - for stdin.")
            sub.add_argument("--event-id", required=True)
            sub.add_argument("--template-path", required=True)
            sub.add_argument("--trait", action="append", default=[], metavar="NAME=VALUE")
    args = parser.parse_args(argv)
    database = args.db.expanduser().absolute()
    try:
        if args.command == "init-state":
            result = {"state_dir": str(init_state(database))}
        elif args.command == "record":
            context, shown, position = selection_input(args)
            old_mask = os.umask(0o077)
            try:
                result = record(database, args.library.expanduser(), context, args, shown=shown, position=position)
            finally:
                os.umask(old_mask)
        else:
            context = normalize_context({name: getattr(args, name) for name in CONTEXT_FIELDS})
            if check_database(database):
                with closing(sqlite3.connect(sqlite_read_uri(database), uri=True, timeout=15)) as connection:
                    result = summarize(connection, context)
            else:
                result = summarize(None, context)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"Preference memory: {error}\n")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    configure_utf8(stdin=True)
    main()

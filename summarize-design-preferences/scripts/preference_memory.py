#!/usr/bin/env python3
"""Record explicit template choices and aggregate contextual preferences."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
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
sys.path.insert(0, str(DEFAULT_LIBRARY / "skills" / "designx" / "scripts"))
from portable_files import checked_child, is_portable_path, sqlite_read_uri
from stdio_utf8 import configure_utf8

DEFAULT_DB = DEFAULT_LIBRARY / ".designx-state" / "preferences.sqlite3"
FACETS = {
    "visual_style", "color_palette", "layout", "typography", "imagery",
    "information_density", "text_capacity",
}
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


def label(value):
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


def inspected_traits(library, selected, flags):
    directory = checked_child(library.resolve(), template_path(selected))
    metadata = checked_child(directory, "metadata.json")
    skill = checked_child(directory, "SKILL.en.md")
    if not all(path.is_file() for path in (metadata, skill)):
        raise ValueError("Template path must identify an existing canonical catalog entry")
    data = json.loads(metadata.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("id") != directory.name:
        raise ValueError("Template metadata does not match the selected catalog entry")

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
    for flag in flags:
        facet, separator, value = flag.partition("=")
        if not separator or facet not in FACETS:
            raise ValueError(f"Use --trait NAME=VALUE with one of {', '.join(sorted(FACETS))}")
        add(facet, value)
    return {facet: [tags[k] for k in sorted(tags)] for facet, tags in sorted(values.items())}


def check_windows_privacy(database, *, create=False):
    """Create missing state privately on request and check both objects before using SQLite."""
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
        env={**os.environ, "DX_STATE_DIR": str(database.parent), "DX_STATE_FILE": str(database),
             "DX_STATE_CREATE": "1" if create else "0"},
        capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        reason = {11: "reparse point", 12: "unexpected owner", 13: "empty access rules",
                  14: "shared access"}.get(result.returncode, "access control check failed")
        raise ValueError(f"Could not verify private, user-owned Windows storage at {database.parent} ({reason})")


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


def summarize(connection, context):
    selected = []
    scope = "none"
    if connection is not None and connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='designx_preference_choices'"
    ).fetchone():
        scenario = (key(context["type"]), key(context["scenario"]))
        query = (
            "SELECT template_path, traits_json FROM designx_preference_choices "
            "WHERE type_key=? AND scenario_key=?"
        )
        selected = connection.execute(
            query + " AND purpose_key=?", (*scenario, key(context["purpose"]))
        ).fetchall()
        if selected:
            scope = "exact"
        else:
            selected = connection.execute(query, scenario).fetchall()
            if selected:
                scope = "same_scenario"
    counts = Counter()
    trait_counts = defaultdict(Counter)
    trait_labels = defaultdict(dict)
    for path, raw_traits in selected:
        counts[path] += 1
        for facet, values in json.loads(raw_traits).items():
            for value in values:
                normalized = key(value)
                trait_counts[facet][normalized] += 1
                names = trait_labels[facet]
                names[normalized] = min(value, names.get(normalized, value))

    def ordered(counts):
        return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))

    return {
        "scope": scope,
        "context": context,
        "selection_count": len(selected),
        "templates": [{"template_path": path, "count": n} for path, n in ordered(counts)],
        "traits": {
            facet: [{"value": trait_labels[facet][value], "count": n} for value, n in ordered(counts)]
            for facet, counts in sorted(trait_counts.items())
        },
    }


def record(database, library, context, args):
    event_id = args.event_id
    if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,256}", event_id):
        raise ValueError("Event ID must be a stable token of up to 256 letters, digits or ._:/-")
    selected = template_path(args.template_path)
    identity = (*(key(context[field]) for field in ("type", "scenario", "purpose")), selected)
    if os.name != "nt":
        database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    check_database(database, for_write=True)
    with closing(sqlite3.connect(database, timeout=15)) as connection:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(SCHEMA)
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
                traits = inspected_traits(library, selected, args.trait)
                connection.execute(
                    "INSERT INTO designx_preference_choices "
                    "(event_id,type_key,scenario_key,purpose_key,template_path,traits_json) "
                    "VALUES (?,?,?,?,?,?)",
                    (event_id, *identity, json.dumps(traits, ensure_ascii=False)),
                )
            result = summarize(connection, context)
        return {"recorded": existing is None, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(os.environ.get("DESIGNX_PREFERENCE_DB") or DEFAULT_DB))
    parser.add_argument("--library", type=Path, default=DEFAULT_LIBRARY)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("read", "record"):
        sub = commands.add_parser(command)
        sub.add_argument("--type", required=True)
        sub.add_argument("--scenario", required=True)
        sub.add_argument("--purpose", required=True)
        if command == "record":
            sub.add_argument("--event-id", required=True)
            sub.add_argument("--template-path", required=True)
            sub.add_argument("--trait", action="append", default=[], metavar="NAME=VALUE")
    args = parser.parse_args()
    database = args.db.expanduser().absolute()
    try:
        context = {field: label(getattr(args, field)) for field in ("type", "scenario", "purpose")}
        if args.command == "record":
            old_mask = os.umask(0o077)
            try:
                result = record(database, args.library.expanduser(), context, args)
            finally:
                os.umask(old_mask)
        elif check_database(database):
            with closing(sqlite3.connect(sqlite_read_uri(database), uri=True, timeout=15)) as connection:
                result = summarize(connection, context)
        else:
            result = summarize(None, context)
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"Preference memory: {error}\n")
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    configure_utf8()
    main()

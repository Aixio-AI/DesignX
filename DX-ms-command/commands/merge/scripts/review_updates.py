"""Record verified official merges in the maintainer's private review database copy."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'designx-dataset-release' / 'scripts'))
from operations import matches, new_event_id, operation_time, validate_entry
from portable_files import sqlite_read_uri


SHA = r'[0-9a-f]{40}'
ACCOUNT = r'[A-Za-z0-9][A-Za-z0-9._-]*'
SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS official_update_batches (
        applied_commit TEXT PRIMARY KEY,
        round INTEGER NOT NULL UNIQUE CHECK (round > 0),
        timestamp TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS official_updates (
        event_id TEXT PRIMARY KEY,
        applied_commit TEXT NOT NULL REFERENCES official_update_batches(applied_commit),
        contributor TEXT NOT NULL COLLATE NOCASE,
        op TEXT NOT NULL,
        item_id TEXT NOT NULL,
        path TEXT NOT NULL,
        bundle_path TEXT NOT NULL,
        bundle_sha256 TEXT NOT NULL,
        discussion_url TEXT NOT NULL,
        source_repo TEXT NOT NULL COLLATE NOCASE,
        source_revision TEXT NOT NULL,
        source_path TEXT NOT NULL,
        source_event_id TEXT,
        UNIQUE (source_repo, source_revision, source_path, op, item_id),
        UNIQUE (contributor, source_event_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS official_updates_discussion ON official_updates(discussion_url)",
    "CREATE INDEX IF NOT EXISTS official_updates_item ON official_updates(contributor, item_id)",
)
SELECT = """
SELECT u.*, b.round, b.timestamp
FROM official_updates AS u
JOIN official_update_batches AS b USING (applied_commit)
"""
FILTERS = {
    'contributor': 'contributor',
    'discussion_url': 'discussion_url',
    'source_repo': 'source_repo',
    'source_revision': 'source_revision',
    'source_path': 'source_path',
    'source_event_id': 'source_event_id',
    'item_id': 'item_id',
    'official_commit': 'applied_commit',
    'event_id': 'event_id',
}


def validate_batch(entries, contributor, official_commit, at):
    if not matches(contributor, ACCOUNT):
        raise ValueError('Use the contributor account from the verified ModelScope issue.')
    if not matches(official_commit, SHA):
        raise ValueError('Use the full verified official commit SHA.')
    if not isinstance(entries, list) or not entries:
        raise ValueError('The entries file must be a nonempty JSON array.')
    for position, entry in enumerate(entries, 1):
        validate_entry(entry, position, official=True)
    return operation_time(at)


def open_for_append(path, *, exclusive=False):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Use a regular SQLite working copy for the private review database.')
    if exclusive or not path.exists():
        try:
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if exclusive:
                raise ValueError('A working copy already exists. Use a new path to initialize a ledger.') from None
        else:
            os.close(descriptor)
    database = sqlite3.connect(path)
    database.row_factory = sqlite3.Row
    database.execute('PRAGMA foreign_keys = ON')
    return database


def existing_update(database, entry, contributor):
    source = entry['source']
    candidates = database.execute(
        SELECT + """
        WHERE u.event_id = ?
           OR (u.contributor = ? AND u.source_event_id = ?)
           OR (u.source_repo = ? AND u.source_revision = ? AND u.source_path = ? AND u.op = ? AND u.item_id = ?)
        """,
        (entry.get('event_id'), contributor, source.get('event_id'), source['repo_id'],
         source['revision'], source['operations_path'], entry['op'], entry['item_id']),
    ).fetchall()
    if not candidates:
        return None
    row = candidates[0]
    same_origin = (source['repo_id'].casefold(), source['revision'], source['operations_path']) == (
        row['source_repo'].casefold(), row['source_revision'], row['source_path'],
    )
    same_author_event = source.get('event_id') is not None and source['event_id'] == row['source_event_id']
    if (len(candidates) != 1 or contributor.casefold() != row['contributor'].casefold()
            or any(entry[key] != row[key] for key in ('op', 'item_id', 'path', 'bundle_path', 'bundle_sha256'))
            or entry.get('event_id', row['event_id']) != row['event_id']
            or not (same_origin or same_author_event)
            or (source.get('event_id') and row['source_event_id'] and not same_author_event)):
        raise ValueError(f"Conflicting applied update for {entry['item_id']}.")
    return row


def reserve_batch(database, official_commit, timestamp):
    existing = database.execute(
        'SELECT timestamp FROM official_update_batches WHERE applied_commit = ?', (official_commit,)
    ).fetchone()
    if existing is not None:
        if existing['timestamp'] != timestamp:
            raise ValueError('The verified commit already has a different effective merge time.')
        return
    database.execute(
        'INSERT INTO official_update_batches '
        'SELECT ?, COALESCE(MAX(round), 0) + 1, ? FROM official_update_batches',
        (official_commit, timestamp),
    )


def append_updates(path, entries, contributor, official_commit, at):
    timestamp = validate_batch(entries, contributor, official_commit, at)
    with closing(open_for_append(path)) as database, database:
        database.execute('BEGIN IMMEDIATE')
        for statement in SCHEMA:
            database.execute(statement)
        recorded = []
        previously_applied = []
        added = 0
        for entry in entries:
            previous = existing_update(database, entry, contributor)
            if previous is not None:
                if previous['applied_commit'] == official_commit:
                    recorded.append(previous)
                else:
                    previously_applied.append(as_operation(previous))
                continue
            if added == 0:
                reserve_batch(database, official_commit, timestamp)
            source = entry['source']
            event_id = entry.get('event_id') or new_event_id()
            database.execute(
                """
                INSERT INTO official_updates
                    (event_id, applied_commit, contributor, op, item_id, path, bundle_path, bundle_sha256,
                     discussion_url, source_repo, source_revision, source_path, source_event_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (event_id, official_commit, contributor, entry['op'], entry['item_id'], entry['path'],
                 entry['bundle_path'], entry['bundle_sha256'], entry['discussion_url'],
                 source['repo_id'], source['revision'], source['operations_path'], source.get('event_id')),
            )
            added += 1
            recorded.append(database.execute(SELECT + ' WHERE u.event_id = ?', (event_id,)).fetchone())
        return {
            'added': added,
            'operations': [as_operation(row) for row in recorded],
            'previously_applied': previously_applied,
        }


def as_operation(row):
    result = {key: row[key] for key in (
        'event_id', 'applied_commit', 'round', 'timestamp', 'contributor', 'op', 'item_id', 'path',
        'bundle_path', 'bundle_sha256', 'discussion_url',
    )}
    source = {
        'repo_id': row['source_repo'],
        'revision': row['source_revision'],
        'operations_path': row['source_path'],
    }
    if row['source_event_id'] is not None:
        source['event_id'] = row['source_event_id']
    result['source'] = source
    return result


def list_updates(path, filters):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Use an existing SQLite working copy of the private review database.')
    with closing(sqlite3.connect(sqlite_read_uri(path), uri=True)) as database:
        database.row_factory = sqlite3.Row
        if database.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'official_updates'"
        ).fetchone() is None:
            return {'operations': []}
        conditions = [f'u.{FILTERS[key]} = ?' for key in filters]
        where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
        rows = database.execute(SELECT + where + ' ORDER BY b.round, u.rowid', tuple(filters.values()))
        return {'operations': [as_operation(row) for row in rows]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True, help='Private review-decisions.sqlite3 working copy')
    action = parser.add_subparsers(dest='action', required=True)
    append = action.add_parser('append', help='Record one verified official commit')
    append.add_argument('--entries', type=Path, required=True)
    append.add_argument('--contributor', required=True)
    append.add_argument('--official-commit', required=True)
    append.add_argument('--at', required=True, help='Effective merge time with an explicit RFC 3339 offset')
    query = action.add_parser('list', help='List verified applied rows, with optional source and issue filters')
    for name in FILTERS:
        query.add_argument('--' + name.replace('_', '-'))
    arguments = parser.parse_args()
    try:
        if arguments.action == 'append':
            entries = json.loads(arguments.entries.read_text(encoding='utf-8'))
            result = append_updates(arguments.database, entries, arguments.contributor,
                                    arguments.official_commit, arguments.at)
        else:
            filters = {key: getattr(arguments, key) for key in FILTERS if getattr(arguments, key) is not None}
            result = list_updates(arguments.database, filters)
    except (OSError, ValueError, OverflowError, sqlite3.Error) as error:
        parser.exit(1, f'Error: {error}\n')
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


if __name__ == '__main__':
    main()

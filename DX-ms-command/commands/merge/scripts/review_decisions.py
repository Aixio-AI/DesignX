"""Record maintainer decisions and filter new templates for private review."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from review_updates import ACCOUNT, SHA, SCHEMA as UPDATE_SCHEMA, open_for_append

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from clone.clone_records import catalog_paths
from portable_files import sqlite_read_uri
from iteration import is_relative_path, read_object, require
from operations import DISCUSSION, REPO_ID, TEMPLATE_ID, matches, operation_time, validate_event_id


SCHEMA = """
CREATE TABLE IF NOT EXISTS review_decisions (
    reviewer TEXT NOT NULL COLLATE NOCASE,
    contributor TEXT NOT NULL COLLATE NOCASE,
    item_id TEXT NOT NULL,
    content_sha256 TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected')),
    timestamp TEXT NOT NULL,
    discussion_url TEXT NOT NULL,
    source_repo TEXT NOT NULL COLLATE NOCASE,
    source_revision TEXT NOT NULL,
    source_operations_path TEXT NOT NULL,
    source_event_id TEXT,
    reason TEXT,
    PRIMARY KEY (reviewer, item_id, content_sha256, contributor, source_repo,
                 source_revision, source_operations_path)
)
"""
FIND_DECISION = """
SELECT * FROM review_decisions
WHERE reviewer = :reviewer AND item_id = :item_id AND content_sha256 = :content_sha256
  AND contributor = :contributor AND source_repo = :source_repo
  AND source_revision = :source_revision AND source_operations_path = :source_operations_path
"""
INSERT_DECISION = """
INSERT INTO review_decisions (
    reviewer, contributor, item_id, content_sha256, decision, timestamp, discussion_url,
    source_repo, source_revision, source_operations_path, source_event_id, reason
) VALUES (
    :reviewer, :contributor, :item_id, :content_sha256, :decision, :timestamp, :discussion_url,
    :source_repo, :source_revision, :source_operations_path, :source_event_id, :reason
)
"""


def validate_entry(reviewer, entry, position):
    label = f'Entry {position}'
    require(isinstance(entry, dict), f'{label}: expected an object')
    for key, pattern in (
        ('contributor', ACCOUNT), ('item_id', TEMPLATE_ID), ('content_sha256', r'[0-9a-f]{64}'),
        ('discussion_url', DISCUSSION), ('source_repo', REPO_ID), ('source_revision', SHA),
    ):
        require(matches(entry.get(key), pattern), f'{label}: invalid {key}')
    require(entry.get('decision') in ('approved', 'rejected'), f'{label}: expected approved or rejected')
    require(is_relative_path(entry.get('source_operations_path')), f'{label}: invalid source_operations_path')
    require(entry.get('timestamp') is not None, f'{label}: provide the decision timestamp')
    event_id = entry.get('source_event_id')
    if event_id is not None:
        validate_event_id(event_id)
    reason = entry.get('reason')
    require(reason is None or isinstance(reason, str), f'{label}: reason must be text')
    if reason is not None:
        reason = reason.strip() or None
    return {
        **entry,
        'reviewer': reviewer,
        'timestamp': operation_time(entry['timestamp']),
        'source_event_id': event_id,
        'reason': reason,
    }


def check_database(database):
    require([row[0] for row in database.execute('PRAGMA quick_check')] == ['ok'],
            'The private review database failed its SQLite integrity check.')


def table_exists(database, name):
    return database.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,),
    ).fetchone() is not None


def initialize_ledger(path):
    # Only the explicit init command may treat a missing read source as a new ledger.
    with closing(open_for_append(path, exclusive=True)) as database, database:
        database.execute('BEGIN IMMEDIATE')
        database.execute(SCHEMA)
        for statement in UPDATE_SCHEMA:
            database.execute(statement)
    return {'initialized': True}


def read_history(path, reviewer):
    require(not path.is_symlink() and path.is_file(),
            'Use an existing SQLite working copy of the private review database.')
    with closing(sqlite3.connect(sqlite_read_uri(path), uri=True)) as database:
        database.row_factory = sqlite3.Row
        database.execute('BEGIN')
        check_database(database)
        decisions = []
        if table_exists(database, 'review_decisions'):
            decisions = [dict(row) for row in database.execute(
                'SELECT * FROM review_decisions WHERE reviewer = ? ORDER BY timestamp, rowid', (reviewer,),
            )]
        applied = set()
        if table_exists(database, 'official_updates'):
            applied = {row[0] for row in database.execute("SELECT item_id FROM official_updates WHERE op = 'add'")}
        return decisions, applied


def record_decisions(path, reviewer, entries):
    require(isinstance(entries, list) and entries, 'Use a nonempty JSON array of review decisions.')
    entries = [validate_entry(reviewer, entry, position) for position, entry in enumerate(entries, 1)]
    with closing(open_for_append(path)) as database, database:
        database.execute('BEGIN IMMEDIATE')
        check_database(database)
        database.execute(SCHEMA)
        recorded = []
        added = 0
        for entry in entries:
            saved = database.execute(FIND_DECISION, entry).fetchone()
            if saved is None:
                database.execute(INSERT_DECISION, entry)
                saved = database.execute(FIND_DECISION, entry).fetchone()
                added += 1
            elif saved['decision'] != entry['decision']:
                raise ValueError(f'Conflicting review decision for {entry["item_id"]}.')
            elif saved['reason'] != entry['reason']:
                raise ValueError(f'Conflicting review reason for {entry["item_id"]}. '
                                 'Confirmed decisions and reasons are read-only. Recheck the saved review.')
            recorded.append(dict(saved))
    return {'added': added, 'decisions': recorded}


def filter_candidates(path, reviewer, catalog, candidates):
    require(isinstance(candidates, list) and all(matches(item, TEMPLATE_ID) for item in candidates),
            'Use a JSON array of template IDs.')
    require(len(set(candidates)) == len(candidates), 'Candidate template IDs must be unique.')
    official = {name.rsplit('/', 1)[-1] for name in catalog_paths(catalog)}
    decisions, applied = read_history(path, reviewer)
    reviewed = {row['item_id'] for row in decisions}
    excluded = (('in_main', official), ('already_reviewed', reviewed), ('already_applied', applied))
    result = {key: [] for key, _ in excluded}
    result['eligible_ids'] = []
    for item_id in candidates:
        reason = next((key for key, ids in excluded if item_id in ids), 'eligible_ids')
        result[reason].append(item_id)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', type=Path, required=True, help='Private review-decisions.sqlite3 working copy')
    commands = parser.add_subparsers(dest='action', required=True)
    commands.add_parser('init', help='Initialize a confirmed new ledger at an unused path')
    listing = commands.add_parser('list', help='Read previous decisions by reviewer')
    record = commands.add_parser('record', help='Save explicit review decisions')
    shortlist = commands.add_parser('filter', help='Find candidates absent from master and the private ledger')
    for command in (listing, record, shortlist):
        command.add_argument('--reviewer', required=True)
    record.add_argument('--entries', type=Path, required=True)
    shortlist.add_argument('--catalog', type=Path, required=True)
    shortlist.add_argument('--candidates', type=Path, required=True)
    args = parser.parse_args()

    try:
        if args.action != 'init':
            require(matches(args.reviewer, ACCOUNT), 'Use the authenticated maintainer account as reviewer.')
        if args.action == 'init':
            result = initialize_ledger(args.database)
        elif args.action == 'record':
            entries = json.loads(args.entries.read_text(encoding='utf-8'))
            result = record_decisions(args.database, args.reviewer, entries)
        elif args.action == 'filter':
            catalog = read_object(args.catalog.read_text(encoding='utf-8'))
            candidates = json.loads(args.candidates.read_text(encoding='utf-8'))
            result = filter_candidates(args.database, args.reviewer, catalog, candidates)
        else:
            decisions, _ = read_history(args.database, args.reviewer)
            result = {'decisions': decisions}
    except (OSError, ValueError, OverflowError, sqlite3.Error) as error:
        parser.exit(1, f'Error: {error}\n')
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


if __name__ == '__main__':
    main()

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
import uuid

from fetch_catalog import DEFAULT_SOURCE, HUB
from iteration import is_relative_path
from preview_paths import bundle_path_matches


MERGE_TIME = r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])'
REPO_ID = r'[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*'
DISCUSSION = re.escape(f'{HUB}/datasets/{DEFAULT_SOURCE}/discussions/') + r'[1-9][0-9]*'
TEMPLATE_ID = r'tpl-[0-9a-f]{20}'
EVENT_ID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def new_event_id():
    return str(uuid.uuid4())


def validate_event_id(value):
    if not matches(value, EVENT_ID):
        raise ValueError(f'Invalid event_id: {value!r}. Use a lowercase, hyphenated UUID.')
    return value


def event_payload(row):
    return {key: value for key, value in row.items()
            if key not in ('event_id', 'round', 'timestamp', 'published_at')}


def operation_time(value):
    if value is None:
        moment = datetime.now(timezone.utc)
    else:
        if not matches(value, MERGE_TIME):
            raise ValueError('--at must be RFC 3339 with seconds and an explicit offset, e.g. 2026-12-08T20:30:00+08:00')
        normalized = value[:-1] + '+00:00' if value.endswith('Z') else value
        moment = datetime.fromisoformat(normalized).astimezone(timezone.utc)
    return moment.isoformat(timespec='seconds').replace('+00:00', 'Z')


def validate_entry(entry, index, official):
    label = f'Entry {index}'
    if not isinstance(entry, dict) or any(key in entry for key in ('round', 'timestamp', 'published_at')):
        raise ValueError(f'{label}: stage the operation without round, timestamp or published_at')
    if 'event_id' in entry:
        validate_event_id(entry['event_id'])
    source = entry.get('source')
    if isinstance(source, dict) and 'event_id' in source:
        validate_event_id(source['event_id'])
        if entry.get('event_id') == source['event_id']:
            raise ValueError(f'{label}: the merge event must have its own event_id')
    action, item_id, path = entry.get('op'), entry.get('item_id'), entry.get('path')
    if action not in ('add', 'delete') or not matches(item_id, TEMPLATE_ID):
        raise ValueError(f'{label}: expected add or delete and a valid item_id')
    if not matches(path, rf'items/[a-z0-9]+(?:-[a-z0-9]+)*/{item_id}'):
        raise ValueError(f'{label}: path must be items/<type-slug>/{item_id}')
    if not official:
        return

    if action != 'add' or not bundle_path_matches(entry.get('bundle_path'), item_id):
        raise ValueError(f'{label}: official submissions require add and a matching ZIP path for {item_id}')
    if not matches(entry.get('bundle_sha256'), r'[0-9a-f]{64}'):
        raise ValueError(f'{label}: expected a lowercase bundle_sha256')
    if (not isinstance(source, dict) or not matches(source.get('repo_id'), REPO_ID)
            or not matches(source.get('revision'), r'[0-9a-f]{40}')
            or not is_relative_path(source.get('operations_path'))):
        raise ValueError(f'{label}: source must identify the pinned author repository, revision, and operations_path')
    if not matches(entry.get('discussion_url'), DISCUSSION):
        raise ValueError(f'{label}: expected a DesignX Discussion URL')
    if 'applied_commit' in entry:
        raise ValueError(f'{label}: the commit that will contain this operation does not exist yet')


def official_identity(entry):
    source = entry.get('source')
    if not isinstance(source, dict):
        return None
    fields = (source.get('repo_id'), source.get('revision'), source.get('operations_path'),
              entry.get('op'), entry.get('item_id'))
    return fields if all(isinstance(value, str) for value in fields) else None


def bundle_fields(entry):
    return tuple(entry.get(field) for field in ('path', 'bundle_path', 'bundle_sha256'))


def source_event_key(row):
    source = row.get('source')
    if isinstance(source, dict) and 'event_id' in source:
        return (source.get('repo_id'), validate_event_id(source['event_id']))
    return None


def number_history(history):
    last_round = 0
    rounds_by_merge = {}
    merges_by_round = {}
    for position, row in enumerate(history, start=1):
        commit = row.get('applied_commit')
        known_merge = matches(commit, r'[0-9a-f]{40}')
        known_round = rounds_by_merge.get(commit) if known_merge else None
        number = row.setdefault('round', known_round if known_round is not None else last_round + 1)
        if type(number) is not int or not max(last_round, 1) <= number <= last_round + 1:
            raise ValueError(f'Operation {position}: round must start at 1 and continue or advance by one')
        if known_merge:
            recorded_round = rounds_by_merge.setdefault(commit, number)
            recorded_merge = merges_by_round.setdefault(number, commit)
            if recorded_round != number or recorded_merge != commit:
                raise ValueError(f'Operation {position}: round disagrees with the historical merge commit')
        last_round = number
    return last_round


def append_entries(ledger, entries, timestamp, official):
    if not isinstance(ledger, dict) or not isinstance(ledger.get('base'), dict):
        raise ValueError('The input ledger requires a base object')
    history = ledger.get('operations')
    if not isinstance(history, list) or not all(isinstance(row, dict) for row in history):
        raise ValueError('The input ledger requires an operations array of objects')
    if not isinstance(entries, list) or not entries:
        raise ValueError('The entries file must be a nonempty JSON array')

    batch_round = number_history([dict(row) for row in history]) + 1
    prior = {}
    by_event = {}
    by_source_event = {}
    for row in history:
        if 'event_id' in row:
            identity = validate_event_id(row['event_id'])
            if identity in by_event:
                raise ValueError(f'Operation history contains duplicate event_id {identity}')
            by_event[identity] = row
        key = official_identity(row) if official else row.get('item_id')
        if key is None or (not official and not isinstance(key, str)):
            continue
        if official and key in prior and bundle_fields(prior[key]) != bundle_fields(row):
            raise ValueError(f'Official history has conflicting rows for {row.get("item_id")}')
        prior[key] = row
        if official:
            source_key = source_event_key(row)
            if source_key:
                if source_key in by_source_event and bundle_fields(by_source_event[source_key]) != bundle_fields(row):
                    raise ValueError(f'Conflicting official content for author event {source_key[1]}')
                by_source_event[source_key] = row

    added = []
    for index, entry in enumerate(entries, start=1):
        validate_entry(entry, index, official)
        event_id = entry.get('event_id')
        if event_id in by_event:
            if event_payload(by_event[event_id]) != event_payload(entry):
                raise ValueError(f'Entry {index}: event_id {event_id} has different operation data')
            continue
        key = official_identity(entry) if official else entry['item_id']
        source_key = source_event_key(entry) if official else None
        saved = prior.get(key)
        if source_key and source_key in by_source_event:
            saved = by_source_event[source_key]
        if saved is not None:
            if official:
                if (bundle_fields(saved) != bundle_fields(entry)
                        or (source_key and source_event_key(saved) not in (None, source_key))):
                    raise ValueError(f'Entry {index}: prior official content differs for {entry["item_id"]}')
                continue
            if not event_id and event_payload(saved) == event_payload(entry):
                continue  # Preserve the existing ID on a retry without an explicit ID.

        identity = event_id or new_event_id()
        row = {**entry, 'event_id': identity, 'timestamp': timestamp, 'round': batch_round}
        added.append(row)
        by_event[identity] = row
        prior[key] = row
        if source_key:
            by_source_event[source_key] = row
    history.extend(added)
    return len(added)


def write_atomic(output, content):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as file:
            temporary = Path(file.name)
            file.write(content)
        temporary.replace(output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description='Stage numbered, timestamped entries in a DesignX operations.json file.')
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--entries', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--at', help='Operation time with an explicit RFC 3339 offset')
    parser.add_argument('--official', action='store_true', help='Stage reviewed additions to the official Dataset')
    arguments = parser.parse_args()
    if arguments.official and arguments.at is None:
        parser.error('--official requires --at with the maintainer-selected merge time')

    try:
        if arguments.output.resolve() in {arguments.input.resolve(), arguments.entries.resolve()}:
            raise ValueError('--output must be a separate staging file')
        timestamp = operation_time(arguments.at)
        original = arguments.input.read_bytes()
        ledger = json.loads(original)
        entries = json.loads(arguments.entries.read_text(encoding='utf-8'))
        count = append_entries(ledger, entries, timestamp, arguments.official)
        content = original
        if count:
            content = (json.dumps(ledger, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf-8')
        write_atomic(arguments.output, content)
    except (OSError, ValueError, OverflowError) as error:
        parser.exit(1, f'Error: {error}\n')


if __name__ == '__main__':
    main()

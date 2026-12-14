"""Merge append-only DesignX operation logs while retaining the remote's batch numbering."""

from collections import defaultdict
from itertools import groupby
from operator import itemgetter
import json
import shutil

from clone.clone_records import read_object
from operations import (MERGE_TIME, TEMPLATE_ID, event_payload, matches, number_history, operation_time,
                        validate_entry, validate_event_id)


def read_log(directory):
    path = directory / 'operations.json'
    ledger = read_object(path.read_text(encoding='utf-8'))
    rows = ledger.get('operations')
    if not isinstance(ledger.get('base'), dict) or not isinstance(rows, list):
        raise ValueError(f'Invalid DesignX operation log in {path}.')

    # Normalize legacy round numbers for comparisons without rewriting source rows.
    normalized = []
    seen = set()
    for n, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f'{path}: operation {n} must be an object.')
        if 'event_id' in row:
            event_id = validate_event_id(row['event_id'])
            if event_id in seen:
                raise ValueError(f'{path}: repeated event_id {event_id}.')
            seen.add(event_id)
        payload = {k: v for k, v in row.items() if k not in ('timestamp', 'round', 'published_at')}
        if row.get('op') == 'delete' and 'path' not in row:
            if not matches(row.get('item_id'), TEMPLATE_ID):
                raise ValueError(f'{path}: invalid item_id in legacy deletion {n}.')
        else:
            validate_entry(payload, n, official=False)
        for field in ('timestamp', 'published_at'):
            if field not in row:
                continue
            stamp = row[field]
            if not matches(stamp, MERGE_TIME):
                raise ValueError(f'{path}: invalid {field} in operation {n}.')
            # Validate calendar date and offset on older Python versions too.
            # Keep the full timestamp (including fractional seconds) in the ledger.
            zone = 'Z' if stamp.endswith('Z') else stamp[-6:]
            operation_time(stamp[:19] + zone)
        normalized.append(dict(row))
    number_history(normalized)
    return ledger, normalized


def merge_headers(base, local, remote):
    if base['base'] != local['base'] or base['base'] != remote['base']:
        raise ValueError('operations.json conflict: the logs identify different historical bases.')
    missing = object()
    result = {}
    for key in dict.fromkeys([*remote, *local, *base]):
        if key == 'operations':
            continue
        ancestor, left, right = (ledger.get(key, missing) for ledger in (base, local, remote))
        if left == ancestor or left == right:
            value = right
        elif right == ancestor:
            value = left
        else:
            raise ValueError(f'operations.json conflict: both sides changed field {key!r}.')
        if value is not missing:
            result[key] = value
    return result


def same_event(left, right):
    left_id, right_id = left.get('event_id'), right.get('event_id')
    if left_id and right_id and left_id != right_id:
        return False
    return event_payload(left) == event_payload(right)


def merge_remote_event(remote, *copies):
    # Only identity can be supplied by another copy of a legacy event. Its
    # operation and publication times continue to belong to the remote ledger.
    event_ids = {row['event_id'] for row in (remote, *copies) if 'event_id' in row}
    if len(event_ids) > 1:
        raise ValueError(f"operations.json conflict: incompatible event IDs for {remote['item_id']}.")
    if event_ids and 'event_id' not in remote:
        return {**remote, 'event_id': next(iter(event_ids))}
    return remote


def matches_history(rows, ancestor):
    if len(rows) < len(ancestor):
        return False
    last_by_item = {}
    for row, old in zip(rows, ancestor):
        if not same_event(row, old):
            return False
        last_by_item[row['item_id']] = (row, old)
    # A mixed ID/legacy match at the prefix boundary needs to be unique.
    # A later re-add after a deletion still has a distinct occurrence.
    for index in range(len(ancestor), len(rows)):
        row = rows[index]
        previous = last_by_item.pop(row['item_id'], None)
        if previous:
            current, old = previous
            if ('event_id' in current) != ('event_id' in old) and event_payload(current) == event_payload(row):
                return False
    return True


def delta(rows, ancestor, side):
    if not matches_history(rows, ancestor):
        raise ValueError(f'operations.json conflict: {side} rewrote or removed common history.')
    return rows[len(ancestor):]


def compare_events(local_delta, remote_delta, author_witness):
    # Explicit event IDs anchor per-template sequences. Within each interval
    # between anchors, old logs use business content and occurrence order.
    remote_items = defaultdict(list)
    remote_ids = {}
    for i, row in enumerate(remote_delta):
        item = row['item_id']
        if 'event_id' in row:
            remote_ids[row['event_id']] = (row, len(remote_items[item]))
        remote_items[item].append(i)
    local_items = defaultdict(list)
    for i, row in enumerate(local_delta):
        local_items[row['item_id']].append(i)

    shared = {}
    matched_local = set()
    paired = 0
    for item, local_positions in local_items.items():
        remote_positions = remote_items[item]
        anchors = []
        for pos, index in enumerate(local_positions):
            local = local_delta[index]
            found = remote_ids.get(local.get('event_id'))
            if found is None:
                continue
            remote, remote_pos = found
            if event_payload(local) != event_payload(remote):
                raise ValueError(f"operations.json conflict: event_id {local['event_id']} has different contents.")
            anchors.append((pos, remote_pos))
        left = right = 0
        for stop_left, stop_right in [*anchors, (len(local_positions), len(remote_positions))]:
            if stop_right < right:
                raise ValueError(f'operations.json conflict: event order changed for {item}.')
            has_anchor = stop_left < len(local_positions)
            local_gap = local_positions[left:stop_left]
            remote_gap = remote_positions[right:stop_right]
            if has_anchor and len(local_gap) > len(remote_gap):
                raise ValueError(f'operations.json conflict: unpublished events precede a shared event for {item}.')
            # Two append-only streams can each record distinct redundant additions
            # at their tail. Keep both IDs when all those events have the same effect.
            same_effect = False
            if not has_anchor and local_gap and remote_gap:
                effect = event_payload(local_delta[local_gap[0]])
                same_effect = (all(event_payload(local_delta[i]) == effect for i in local_gap)
                               and all(event_payload(remote_delta[i]) == effect for i in remote_gap))
            for n, (li, ri) in enumerate(zip(local_gap, remote_gap)):
                local, remote = local_delta[li], remote_delta[ri]
                if same_event(local, remote):
                    if ('event_id' in local) != ('event_id' in remote):
                        effect = event_payload(local)
                        another_local = n + 1 < len(local_gap) and event_payload(local_delta[local_gap[n + 1]]) == effect
                        another_remote = n + 1 < len(remote_gap) and event_payload(remote_delta[remote_gap[n + 1]]) == effect
                        if another_local != another_remote:
                            raise ValueError(f'operations.json conflict: ambiguous legacy event for {item}.')
                    shared[ri] = local
                    matched_local.add(li)
                    continue
                if same_effect:
                    continue
                if (not has_anchor and ri == remote_positions[-1] and author_witness is not None
                        and local.get('source') and local.get('discussion_url') and 'source' not in remote
                        and local['op'] == remote['op'] == 'add' and local['path'] == remote['path']
                        and author_witness(local, remote)):
                    paired += 1
                    continue
                raise ValueError(f'operations.json conflict for {item}: incompatible concurrent events.')
            if has_anchor:
                li, ri = local_positions[stop_left], remote_positions[stop_right]
                shared[ri] = local_delta[li]
                matched_local.add(li)
            left, right = stop_left + 1, stop_right + 1
    pending = [row for i, row in enumerate(local_delta) if i not in matched_local]
    remote_only = [row for i, row in enumerate(remote_delta) if i not in shared]
    return pending, remote_only, shared, paired


def summaries(rows):
    return [{key: row[key] for key in ('event_id', 'op', 'item_id', 'path', 'round', 'timestamp', 'published_at') if key in row}
            for row in rows]


def merge_logs(base_dir, local_dir, remote_dir, output_dir, *, author_witness=None, allow_official_rebase=False):
    base, base_rows = read_log(base_dir)
    local, local_rows = read_log(local_dir)
    remote, remote_rows = read_log(remote_dir)
    original_local = local
    if allow_official_rebase and not base_rows and local['base'] != remote['base']:
        # The caller verified two official origins and their earlier catalog
        # snapshot. There is no shared public operation stream to rebase over.
        base = {**base, 'base': remote['base']}
        local = {**local, 'base': remote['base']}
    merged = merge_headers(base, local, remote)
    local_delta = delta(local_rows, base_rows, 'the local workspace')
    remote_delta = delta(remote_rows, base_rows, 'the remote Dataset')
    pending, remote_only, shared, paired = compare_events(local_delta, remote_delta, author_witness)

    appended = []
    if not remote_delta:
        # No remote batches to rebase over. Retain even legacy rows without rounds.
        appended = local['operations'][len(base_rows):]
    elif pending:
        last_round = remote_rows[-1]['round'] if remote_rows else 0
        recorded = {row['applied_commit']: row['round'] for row in remote_rows
                    if matches(row.get('applied_commit'), r'[0-9a-f]{40}')}
        for _, grouped in groupby(pending, key=itemgetter('round')):
            batch = list(grouped)
            known_rounds = {recorded[row['applied_commit']] for row in batch
                            if isinstance(row.get('applied_commit'), str) and row['applied_commit'] in recorded}
            if not known_rounds:
                last_round += 1
            elif known_rounds != {last_round}:
                raise ValueError('operations.json conflict: an official batch would reopen an earlier remote round.')
            appended.extend({**row, 'round': last_round} for row in batch)

    # The remote copy is authoritative, including timestamps on shared operations.
    rows = list(remote['operations'])
    for i, old in enumerate(base_rows):
        rows[i] = merge_remote_event(rows[i], local_rows[i], old)
    for position, local_row in shared.items():
        i = len(base_rows) + position
        rows[i] = merge_remote_event(rows[i], local_row)
    rows.extend(appended)
    event_ids = [row['event_id'] for row in rows if 'event_id' in row]
    if len(event_ids) != len(set(event_ids)):
        raise ValueError('operations.json conflict: an event_id occurs more than once after merging.')
    merged['operations'] = rows
    output = output_dir / 'operations.json'
    if merged == remote:
        shutil.copyfile(remote_dir / 'operations.json', output)
    elif merged == original_local:
        shutil.copyfile(local_dir / 'operations.json', output)
    else:
        number_history([dict(row) for row in merged['operations']])
        output.write_text(json.dumps(merged, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                          encoding='utf-8', newline='\n')

    return {
        'base_count': len(base_rows), 'shared': len(shared), 'verified_review_pairs': paired,
        'local_only': len(appended), 'remote_only': len(remote_only),
        'local_changes': summaries(appended), 'remote_changes': summaries(remote_only),
    }

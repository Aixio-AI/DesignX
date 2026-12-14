"""Prepare and reconcile operation history for personal uploads."""
import json
from collections import defaultdict
from itertools import groupby
from operator import itemgetter
from pathlib import Path, PurePosixPath
import shutil
from tempfile import TemporaryDirectory

from clone.clone_records import DEFAULT_SOURCE, HUB, RECORDS
from iteration import is_relative_path
from operations import event_payload, matches, new_event_id, number_history, operation_time
from pull.log_merge import compare_events, matches_history, merge_remote_event, read_log
from pull.pull_records import (
    SOURCE_RECORD, SYNC_RECORD, common_base, encoded, get_snapshot, read_origin, repo_url, same_records,
)


def align_published_history(local, remote):
    """Keep the exact remote events, followed by any unpublished local events."""
    local_log, local_rows = read_log(local)
    remote_log, remote_rows = read_log(remote)
    if local_log['base'] != remote_log['base']:
        raise ValueError('The operation histories have different origins. Run `dx pull` before pushing.')
    known = len(remote_rows)
    if matches_history(local_rows, remote_rows):
        published = [merge_remote_event(row, local_rows[i]) for i, row in enumerate(remote_log['operations'])]
        pending = local_log['operations'][known:]
    else:
        # Across different templates, equivalent histories can have a different
        # row order. Per-template occurrence order distinguishes re-additions.
        try:
            new_rows, remote_only, shared, _ = compare_events(local_rows, remote_rows, None)
        except ValueError as error:
            raise ValueError(f'{error} Run `dx pull` before pushing.') from error
        if remote_only:
            raise ValueError('The remote has additional operations. Run `dx pull` before pushing.')
        published = [merge_remote_event(row, shared[i]) for i, row in enumerate(remote_log['operations'])]
        pending = []
        last = remote_rows[-1]['round'] if remote_rows else 0
        for _, group in groupby(new_rows, key=itemgetter('round')):
            last += 1
            pending.extend({**row, 'round': last} for row in group)

    aligned = {**local_log, 'operations': published + pending}
    number_history([dict(row) for row in aligned['operations']])
    staged = local / 'operations.json'
    if aligned == remote_log:
        shutil.copyfile(remote / 'operations.json', staged)
    elif aligned != local_log:
        staged.write_bytes(encoded(aligned))
    return known


def submission_matches(selected, published):
    """Match a selection against a full ledger without requiring unrelated history."""
    by_id = {row['event_id']: i for i, row in enumerate(published) if 'event_id' in row}
    by_payload = defaultdict(list)
    for i, row in enumerate(published):
        by_payload[json.dumps(event_payload(row), sort_keys=True)].append(i)
    found = {}
    used = set()
    for i, row in enumerate(selected):
        position = by_id.get(row.get('event_id'))
        if position is not None:
            reference = published[position]
            if event_payload(row) != event_payload(reference):
                raise ValueError(f"Published event {row['event_id']} has different contents.")
            found[i] = reference
            used.add(position)

    legacy = {}
    for i, row in enumerate(selected):
        if i in found:
            continue
        key = json.dumps(event_payload(row), sort_keys=True)
        candidates = [j for j in by_payload.get(key, ()) if j not in used
                      and ('event_id' not in row or 'event_id' not in published[j])]
        if not candidates:
            continue
        if len(candidates) != 1 or candidates[0] in legacy:
            raise ValueError(f"Ambiguous publication for legacy event {row['item_id']}.")
        legacy[candidates[0]] = i
    found.update((i, published[j]) for j, i in legacy.items())
    return found


def prepare_submission_log(api, repo, expected_parent, folder, staged, prior_folders=()):
    """Prepare the selected ledger for a guarded author commit at expected_parent."""
    from huggingface_hub import hf_hub_download

    if not matches(expected_parent, r'[0-9a-f]{40}'):
        raise ValueError('Submission preparation needs the full SHA of the expected parent.')
    if repo.split('/', 1)[0].casefold() != api.whoami()['name'].casefold() or repo.casefold() == DEFAULT_SOURCE.casefold():
        raise ValueError('Choose a personal author Dataset for the review files.')
    folders = list(dict.fromkeys([folder, '.', *prior_folders]))
    if any(path != '.' and not is_relative_path(path) for path in folders):
        raise ValueError('Submission folders must be repository-relative paths or a single dot.')
    paths = {str(PurePosixPath(path) / 'operations.json'): path for path in folders}
    target_prefix = PurePosixPath(folder)
    other_records = {str(target_prefix / name) for name in RECORDS if name != 'operations.json'}
    entries = api.get_paths_info(repo, paths=[*paths, *sorted(other_records)], revision=expected_parent, repo_type='dataset')
    entry_paths = {entry.path for entry in entries if hasattr(entry, 'blob_id')}
    if len(entry_paths) != len(entries):
        raise ValueError('A directory occupies a submission record path.')
    if entry_paths & other_records and str(target_prefix / 'operations.json') not in entry_paths:
        raise ValueError('The target has existing records but its operations.json is missing. Restore its history first.')
    staged = Path(staged)
    with TemporaryDirectory(prefix='.designx-submit-', dir=staged) as tmp:
        scratch = Path(tmp)
        local = scratch / 'local'
        local.mkdir()
        shutil.copyfile(staged / 'operations.json', local / 'operations.json')
        sources = {}
        for i, (path, source_folder) in enumerate(paths.items()):
            if path not in entry_paths:
                if source_folder in prior_folders:
                    raise ValueError(f'Missing prior publication log at {path} in the expected parent.')
                continue
            cache = hf_hub_download(repo, filename=path, repo_type='dataset', revision=expected_parent,
                                    endpoint=HUB, token=api.token)
            source = scratch / str(i)
            source.mkdir()
            shutil.copyfile(cache, source / 'operations.json')
            sources[source_folder] = source

        target = sources.pop(folder, None)
        known = align_published_history(local, target) if target else 0
        ledger, _ = read_log(local)
        rows = list(ledger['operations'])
        verified = set(range(known))
        for source in sources.values():
            _, published = read_log(source)
            for i, reference in submission_matches(rows, published).items():
                current = rows[i]
                if i in verified:
                    # Preserve the first canonical copy, but never silently
                    # reconcile conflicting IDs across two legacy matches.
                    rows[i] = merge_remote_event(current, reference)
                else:
                    canonical = dict(merge_remote_event(reference, current))
                    canonical.pop('round', None)
                    if 'round' in current:
                        canonical['round'] = current['round']
                    rows[i] = canonical
                verified.add(i)

        if len(verified) < len(rows):
            uploaded_at = operation_time(None)
            for i, row in enumerate(rows):
                if i not in verified:
                    rows[i] = {**row, 'published_at': uploaded_at}
                    if 'event_id' not in row:
                        rows[i]['event_id'] = new_event_id()
        if rows != ledger['operations']:
            ledger['operations'] = rows
            (local / 'operations.json').write_bytes(encoded(ledger))
        read_log(local)
        (local / 'operations.json').replace(staged / 'operations.json')


def check_workspace_base(repo, revision, folder, directory, staged, scratch, destination_has_records):
    """Prevent a workspace push from replacing changes made since its last sync."""
    if not destination_has_records:
        catalog_path = str(PurePosixPath(folder) / 'catalog.json')
        for marker in (SYNC_RECORD, SOURCE_RECORD):
            previous = directory / marker
            if previous.exists():
                origin = read_origin(previous)
                if origin['repo_id'].casefold() == repo.casefold() and origin['path'] == catalog_path:
                    raise ValueError(f'Restore the records removed from {repo}/{folder} before pushing.')
        return
    remote = scratch / 'remote'
    origin = get_snapshot(repo_url(repo, revision, folder), remote)
    align_published_history(staged, remote)
    if not same_records(staged, remote):
        base = common_base(directory, remote, origin, scratch / 'base')
        if not same_records(base, remote):
            raise ValueError('Remote records changed since the synchronization baseline. Run `dx pull`, '
                             'resolve any conflicts, then retry `dx push`.')

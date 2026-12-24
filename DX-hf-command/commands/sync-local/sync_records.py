"""Merge the public DesignX catalog and search index into a local workspace."""
from contextlib import nullcontext
import filecmp
from importlib import import_module
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

from clone.clone_records import (
    DEFAULT_SOURCE, HUB, OFFICIAL_RECORDS, RECORDS, SOURCE_RECORD, empty_author_log, is_official,
    validate_catalog_index,
)
from dataset_platform import choose_platform
from shard_sources import fetch_manifest, load_local_manifest, manifest_name, strip_item_sources
from iteration import require
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from pull.pull_records import (
    SYNC_RECORD, UPSTREAM_RECORD, encoded, get_snapshot, install, local_copy, locked_workspace, pinned_url, read_origin,
)

upstream_merge = import_module('sync-upstream.merge_records')
upstream_baseline = import_module('sync-upstream.baseline')
upstream_sync = import_module('sync-upstream.sync_records')
SHA = r'[0-9a-f]{40}'
CATALOG = 'catalog.json'


def configured_origin(directory, name):
    path = directory / name
    require(not path.is_symlink() and (not path.exists() or path.is_file()),
            f'Use a regular file for {name}.')
    return read_origin(path) if path.exists() else None


def find_local_base(api, directory, staged, official, upstream, scratch, manual):
    """Resolve the latest known ancestor without replacing personal sync metadata."""
    if upstream_merge.same_public_records(staged, official):
        return upstream

    last_upstream = configured_origin(directory, UPSTREAM_RECORD)
    clone_origin = configured_origin(directory, SOURCE_RECORD)
    personal = configured_origin(directory, SYNC_RECORD)
    metadata = read_origin(staged / CATALOG)['_meta']
    catalog_origin = metadata.get('designx_catalog_source') or metadata.get('designx_source')
    candidates = set()
    for origin in (last_upstream, clone_origin, catalog_origin):
        if not isinstance(origin, dict):
            continue
        repo = origin.get('repo_id')
        if isinstance(repo, str) and is_official(repo) and origin.get('path') == CATALOG:
            revision = origin['revision']
            require(isinstance(revision, str) and re.fullmatch(SHA, revision),
                    'A local source marker contains an invalid official commit SHA.')
            candidates.add(revision)
    checkpoint = metadata.get('designx_upstream_revision')
    if checkpoint is not None:
        require(isinstance(checkpoint, str) and re.fullmatch(SHA, checkpoint),
                'The catalog upstream marker must be an official commit SHA.')
        candidates.add(checkpoint)
    if upstream in candidates:
        return upstream

    history = [commit.commit_id for commit in api.list_repo_commits(DEFAULT_SOURCE, revision=upstream, repo_type='dataset')]
    require(candidates <= set(history), 'A local upstream marker is absent from the current official main history.')
    if manual:
        require(manual in history, 'The supplied baseline is absent from the current official main history.')
        return manual

    personal = personal or clone_origin
    if personal and not is_official(personal['repo_id']) and personal['path'] == CATALOG:
        from huggingface_hub.errors import HfHubHTTPError

        remote = scratch / 'personal-baseline'
        try:
            get_snapshot(pinned_url(personal), remote)
            candidates.add(upstream_baseline.find_base_revision(
                api, personal['repo_id'], personal['revision'], upstream, personal_dir=remote,
            ))
        except (HfHubHTTPError, ValueError):
            # Workspace-native provenance remains usable if a personal
            # snapshot is no longer accessible or cannot be identified.
            pass

    for sha in history:
        if sha in candidates:
            return sha
    recovered = upstream_baseline.imported_base(staged, history) if (staged / 'operations.json').exists() else None
    require(recovered, 'Could not establish an official baseline for this workspace. '
            'Supply its verified official commit with --base-revision.')
    return recovered


def sync_local(directory, *, base_revision=None, dry_run=False, expected_upstream=None):
    from huggingface_hub import HfApi

    directory = Path(directory).expanduser().absolute()
    require(not directory.is_symlink() and (not directory.exists() or directory.is_dir()),
            f'Use a regular DesignX workspace directory at {directory}.')
    require(base_revision is None or (isinstance(base_revision, str) and re.fullmatch(SHA, base_revision)),
            '--base-revision requires the full lowercase official commit SHA.')

    choose_platform(directory, 'hf')
    # Preview a snapshot without creating state directories or lock files.
    require(not (directory / '.designx').is_symlink(), 'Use a regular .designx state directory.')
    api = HfApi(endpoint=HUB)
    if expected_upstream is not None:
        # Reject stale previews before creating or recovering workspace files.
        upstream_sync.verify_preview(DEFAULT_SOURCE, upstream_sync.main_revision(api, DEFAULT_SOURCE), expected_upstream)
    if not dry_run:
        directory.mkdir(parents=True, exist_ok=True)
    lock = nullcontext() if dry_run else locked_workspace(directory)
    with lock, TemporaryDirectory(prefix='.designx-sync-local-', dir=None if dry_run else directory) as temp:
        scratch = Path(temp)
        local, official, base, output = (scratch / name for name in ('local', 'official', 'base', 'output'))
        present = {name for name in RECORDS if (directory / name).exists() or (directory / name).is_symlink()}
        require(not present or set(OFFICIAL_RECORDS) <= present,
                'The local workspace has incomplete records. Restore the catalog and search index before syncing.')
        has_author_log = 'operations.json' in present

        upstream = expected_upstream or upstream_sync.main_revision(api, DEFAULT_SOURCE)
        origin = upstream_merge.official_snapshot(upstream, official)
        upstream_sync.verify_preview(DEFAULT_SOURCE, origin['revision'], expected_upstream)
        if present:
            if has_author_log:
                local_copy(directory, local)
                read_log(local)
            else:
                local.mkdir()
                for name in OFFICIAL_RECORDS:
                    original = directory / name
                    require(original.is_file() and not original.is_symlink(), f'Expected a regular file at {original}.')
                    shutil.copyfile(original, local / name)
                validate_catalog_index(local)
            current = read_snapshot(local)
            baseline = find_local_base(api, directory, local, official, upstream, scratch, base_revision)
            if baseline == upstream:
                output = local
            else:
                upstream_merge.official_snapshot(baseline, base)
                personal_origin = configured_origin(directory, SYNC_RECORD) or configured_origin(directory, SOURCE_RECORD)
                if personal_origin and is_official(personal_origin['repo_id']):
                    personal_origin = None
                verifier = import_module('sync-upstream.asset_identity')
                witness = verifier.asset_witness(
                    local, official, origin, workspace=directory, personal_origin=personal_origin,
                )
                upstream_merge.merge_upstream(
                    base, local, official, output, origin, same_asset=witness, record_checkpoint=False,
                )
                if has_author_log:
                    shutil.copyfile(local / 'operations.json', output / 'operations.json')
            merged = read_snapshot(output)
            added = sorted(merged.items.keys() - current.items.keys())
            removed = sorted(current.items.keys() - merged.items.keys())
            revised = sorted(item for item in current.items.keys() & merged.items.keys()
                             if current.items[item] != merged.items[item])
        else:
            # Clone-compatible initialization from one public revision.
            output = official
            baseline = None
            added = sorted(read_snapshot(output).items)
            removed, revised = [], []

        strip_item_sources(output)
        if not has_author_log:
            (output / 'operations.json').write_bytes(encoded(empty_author_log(origin)))
        updated = [name for name in (OFFICIAL_RECORDS if has_author_log else RECORDS)
                   if not (directory / name).is_file()
                   or not filecmp.cmp(directory / name, output / name, shallow=False)]
        manifest = fetch_manifest(DEFAULT_SOURCE, upstream, api=api)
        if manifest is not None and manifest != load_local_manifest(directory, DEFAULT_SOURCE):
            updated.append(manifest_name(DEFAULT_SOURCE))
        if not dry_run:
            install(directory, output, origin, record_sync=False,
                    manifests=[manifest] if manifest is not None else [])
        return {
            'status': 'dry-run' if dry_run else 'merged' if updated else 'up-to-date',
            'directory': str(directory), 'source': origin, 'base_revision': baseline, 'updated': updated,
            'added': added, 'removed': removed, 'changed': revised,
        }


def run_sync_local(args):
    try:
        from huggingface_hub.errors import HfHubHTTPError
    except ImportError as error:
        raise SystemExit('Error: Install huggingface_hub to read official DesignX records.') from error

    try:
        result = sync_local(args.directory, base_revision=args.base_revision, dry_run=args.dry_run,
                            expected_upstream=args.expected_upstream)
    except (HfHubHTTPError, KeyError, OSError, ValueError, sqlite3.Error) as error:
        raise SystemExit(f'Error: {error}') from error
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


def configure_sync_local(parser):
    parser.add_argument('--directory', type=Path, default=Path(__file__).resolve().parents[3],
                        help='Local DesignX workspace (default: this checkout)')
    parser.add_argument('--base-revision', help='Verified official commit used as the workspace baseline')
    parser.add_argument('--expected-upstream', type=upstream_sync.commit_sha,
                        help='Require official main to match the preview source.revision')
    parser.add_argument('--dry-run', action='store_true', help='Preview without writing workspace files')
    parser.set_defaults(handler=run_sync_local)

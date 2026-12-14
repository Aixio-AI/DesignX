"""Sync the official catalog and index from master to the signed-in user's personal fork."""
import argparse
import filecmp
import json
from pathlib import Path
import re
import sqlite3
import sys
from tempfile import TemporaryDirectory

from clone.clone_records import DEFAULT_SOURCE, HUB, OFFICIAL_RECORDS, parse_source
from pull.log_merge import read_log
from pull.pull_records import get_snapshot, repo_url
from .asset_identity import asset_witness
from .baseline import SHA, find_base_revision, sync_message
from .merge_records import merge_upstream, official_snapshot, same_public_records


def commit_sha(value):
    if not re.fullmatch(SHA, value):
        raise argparse.ArgumentTypeError('Use the full lowercase commit SHA from the preview.')
    return value


def verify_preview(repo, revision, expected):
    if expected is not None and revision != expected:
        raise ValueError(f'{repo} resolved to {revision}, expected {expected}. Run a new --dry-run before syncing.')


def main_revision(api, repo):
    revision = api.dataset_info(repo, revision='master', expand=['sha']).sha
    if not re.fullmatch(SHA, revision or ''):
        raise ValueError(f'Could not resolve {repo}/master to a commit.')
    return revision


def sync_upstream(repo=None, base_revision=None, dry_run=False, *, expected_upstream=None, expected_head=None):
    try:
        from ms_hub import FileAddition, ModelScopeApi, get_token, RepositoryNotFoundError
    except ImportError as error:
        raise ValueError('Install modelscope-hub to use dx sync-upstream.') from error

    token = get_token()
    if not token:
        raise ValueError('Run `ms-hub login --endpoint https://www.modelscope.cn` on this machine, then retry `dx sync-upstream`.')
    api = ModelScopeApi(endpoint=HUB, token=token)
    user = api.whoami()['name']
    repo_id, branch, folder = parse_source(repo or f'{user}/DesignX-dev')
    if branch not in (None, 'master') or folder:
        raise ValueError('The destination must be the root of the personal Dataset on master.')
    if repo_id.casefold() == DEFAULT_SOURCE.casefold() or repo_id.split('/')[0].casefold() != user.casefold():
        raise ValueError(f'Choose a personal Dataset owned by {user} and distinct from the official Dataset.')
    try:
        head = main_revision(api, repo_id)
    except RepositoryNotFoundError as error:
        if getattr(error.response, 'status_code', None) != 404:
            raise
        raise ValueError(f'Personal Dataset {repo_id} is missing. Initialize it with `dx push` from a local workspace or `dx fork` from the official snapshot.') from error
    verify_preview(repo_id, head, expected_head)
    upstream = main_revision(api, DEFAULT_SOURCE)
    verify_preview(DEFAULT_SOURCE, upstream, expected_upstream)
    result = {'status': 'up-to-date', 'repo_id': repo_id, 'revision': head,
              'upstream_revision': upstream, 'files': []}
    with TemporaryDirectory(prefix='designx-sync-upstream-') as temp:
        scratch = Path(temp)
        personal, official, base, out = (scratch / name for name in ('personal', 'official', 'base', 'out'))
        personal_origin = get_snapshot(repo_url(repo_id, head), personal)
        verify_preview(repo_id, personal_origin['revision'], expected_head)
        read_log(personal)
        base_sha = find_base_revision(api, repo_id, head, upstream, base_revision, personal_dir=personal)
        result['base_revision'] = base_sha
        if base_sha == upstream:
            return result
        official_origin = official_snapshot(upstream, official)
        verify_preview(DEFAULT_SOURCE, official_origin['revision'], expected_upstream)
        official_snapshot(base_sha, base)
        if same_public_records(base, official):
            return result

        witness = asset_witness(personal, official, official_origin, personal_origin=personal_origin)
        merge_upstream(base, personal, official, out, official_origin, same_asset=witness)
        changed = [n for n in OFFICIAL_RECORDS if not filecmp.cmp(personal / n, out / n, shallow=False)]
        if not changed:
            return result
        result['files'] = changed
        if dry_run:
            return {**result, 'status': 'dry-run'}
        commit = api.create_commit(
            repo_id=repo_id, repo_type='dataset', revision='master', parent_commit=head,
            operations=[FileAddition(path_in_repo=n, path_or_fileobj=out / n) for n in changed],
            commit_message=sync_message(upstream),
        )
        verified = scratch / 'verified'
        get_snapshot(repo_url(repo_id, commit.oid), verified)
        if (not same_public_records(out, verified)
                or not filecmp.cmp(personal / 'operations.json', verified / 'operations.json', shallow=False)):
            raise ValueError(f'Could not verify synchronized catalog, index and preserved author log at {repo_id}@{commit.oid}.')
        return {**result, 'status': 'synced', 'revision': commit.oid}


def run_sync_upstream(args):
    try:
        result = sync_upstream(args.repo, args.base_revision, args.dry_run,
                               expected_upstream=args.expected_upstream, expected_head=args.expected_head)
    except Exception as error:
        status = getattr(getattr(error, 'response', None), 'status_code', None)
        if status in (401, 403):
            message = 'Check `ms-hub login --endpoint https://www.modelscope.cn` and the Dataset write permission on the personal fork.'
        elif status in (409, 412):
            message = 'Personal master changed during synchronization. Run a new `dx sync-upstream --dry-run` before retrying.'
        elif status:
            message = f'ModelScope returned HTTP {status}.'
        elif isinstance(error, (OSError, ValueError, sqlite3.Error)):
            message = str(error)
        else:
            raise
        raise SystemExit(f'Error: {message}') from error
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


def configure_sync_upstream(parser):
    parser.add_argument('--repo', help='Personal Dataset (default: <signed-in-user>/DesignX-dev)')
    parser.add_argument('--base-revision', help='Full official commit SHA used as the original base of an unmarked fork')
    parser.add_argument('--expected-upstream', type=commit_sha,
                        help='Require official master to match the preview upstream_revision')
    parser.add_argument('--expected-head', type=commit_sha, help='Require personal master to match the preview revision')
    parser.add_argument('--dry-run', action='store_true', help='Preview the merge without publishing it')
    parser.set_defaults(handler=run_sync_upstream)

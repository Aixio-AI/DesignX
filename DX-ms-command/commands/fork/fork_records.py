import hashlib
import json
import sys
import re
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from clone.clone_records import DEFAULT_SOURCE, HUB, RECORDS, clone_records, validate_operations


LOGIN_HINT = 'Run `ms-hub login --endpoint https://www.modelscope.cn` on this machine with your ModelScope account, then retry `dx fork`.'


def missing_records(api, repo_id, revision, directory, *, preserve_personal_log=False):
    entries = api.get_paths_info(repo_id, list(RECORDS), revision=revision, repo_type='dataset')
    paths = {entry.path for entry in entries}
    for entry in entries:
        local = directory / entry.path
        matches = False
        if getattr(entry, 'size', None) == local.stat().st_size and hasattr(entry, 'blob_id'):
            data = local.read_bytes()
            if getattr(entry, 'lfs', None):
                matches = hashlib.sha256(data).hexdigest() == entry.lfs.sha256
            else:
                blob = hashlib.sha1(f'blob {len(data)}\0'.encode())
                blob.update(data)
                matches = blob.hexdigest() == entry.blob_id
        if not matches and preserve_personal_log and entry.path == 'operations.json' and paths == set(RECORDS):
            from ms_hub import download_file

            existing = download_file(repo_id, filename=entry.path, revision=revision, repo_type='dataset',
                                       endpoint=HUB, token=api.token)
            validate_operations(Path(existing))
            matches = True
        if not matches:
            raise ValueError(f'{repo_id} already has different content at {entry.path}. '
                             'Choose another Dataset name with --name to create a new fork.')
    return [name for name in RECORDS if name not in paths]


def fork_records(name, *, source_revision=None):
    try:
        from ms_hub import FileAddition, ModelScopeApi, get_token, validate_repo_id
    except ImportError as error:
        raise ValueError('Install modelscope-hub to use dx fork.') from error

    if '/' in name:
        raise ValueError('--name takes a Dataset name within your own account (for example, DesignX-dev).')
    if source_revision is not None and not re.fullmatch(r'[0-9a-f]{40}', source_revision):
        raise ValueError('Use a full official commit SHA to initialize the personal fork.')
    token = get_token()
    if not token:
        raise ValueError(LOGIN_HINT)
    api = ModelScopeApi(endpoint=HUB, token=token)
    user = api.whoami()['name']
    repo_id = f'{user}/{name}'
    validate_repo_id(repo_id)
    if repo_id.casefold() == DEFAULT_SOURCE.casefold():
        raise ValueError('Choose a personal fork name distinct from the official Dataset.')

    with TemporaryDirectory(prefix='designx-fork-') as scratch:
        directory = Path(scratch)
        source_url = (f'{HUB}/datasets/{DEFAULT_SOURCE}/tree/{source_revision}' if source_revision
                      else DEFAULT_SOURCE)
        source = clone_records(directory, source_url)['source']
        api.create_repo(repo_id=repo_id, repo_type='dataset', private=False, exist_ok=True)
        info = api.dataset_info(repo_id, expand=['sha', 'private', 'gated'])
        if info.private is not False or info.gated:
            raise ValueError(f'{repo_id} is private or gated. Choose a public Dataset name with --name.')
        revision = info.sha
        if not revision or not re.fullmatch(r'[0-9a-f]{40}', revision):
            raise ValueError(f'Could not determine the current master revision of {repo_id}.')
        missing = missing_records(api, repo_id, revision, directory, preserve_personal_log=True)
        if missing:
            commit = api.create_commit(
                repo_id=repo_id, repo_type='dataset', revision='master', parent_commit=revision,
                operations=[FileAddition(path_in_repo=path, path_or_fileobj=directory / path)
                            for path in missing],
                commit_message=f"Fork DesignX records from {source['repo_id']} at {source['revision']}",
            )
            revision = commit.oid
            if missing_records(api, repo_id, revision, directory):
                raise ValueError(f'Could not verify the catalog, search index, and author log at {repo_id}@{revision}.')
    return {'status': 'forked' if missing else 'reused', 'repo_id': repo_id, 'url': f'{HUB}/datasets/{repo_id}',
            'revision': revision, 'source': source, 'uploaded': missing}


def run_fork(args):
    try:
        result = fork_records(args.name)
    except Exception as error:
        status = getattr(getattr(error, 'response', None), 'status_code', None)
        if status == 401:
            message = LOGIN_HINT
        elif status == 403:
            message = 'ModelScope denied access. Run `ms-hub login --endpoint https://www.modelscope.cn` with Dataset write access and retry.'
        elif status in (409, 412):
            message = 'The destination changed during the fork. Run `dx fork` again to check its current records.'
        elif status:
            message = f'ModelScope returned HTTP {status}.'
        elif isinstance(error, (OSError, ValueError, sqlite3.Error)):
            message = str(error)
        else:
            raise
        raise SystemExit(f'Error: {message}') from error
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


def configure_fork(parser):
    parser.add_argument('--name', default='DesignX-dev',
                        help='Public Dataset name in your ModelScope account (default: DesignX-dev)')
    parser.set_defaults(handler=run_fork)

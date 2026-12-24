"""Publish a validated template package to a personal DesignX Dataset."""
from contextlib import ExitStack
import hashlib
import json
import sys
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from clone.clone_records import DEFAULT_SOURCE, HUB, RECORDS, parse_source
from dataset_platform import choose_platform
from iteration import is_relative_path, require
from preview_paths import row_preview_names
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from pull.pull_records import encoded, install, locked_workspace, repo_url, selected_source
from .push_records import check_workspace_base, prepare_submission_log


BROWSE = 'browse/templates.json'
INDEXES = (BROWSE, BROWSE + '.gz', 'browse/templates.parquet')


def local_hashes(path):
    size = path.stat().st_size
    sha256 = hashlib.sha256()
    blob = hashlib.sha1(f'blob {size}\0'.encode())
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            sha256.update(chunk)
            blob.update(chunk)
    return size, sha256.hexdigest(), blob.hexdigest()


def same_blob(entry, digests):
    size, sha256, blob = digests
    lfs = getattr(entry, 'lfs', None)
    return entry.size == size and (lfs.sha256 == sha256 if lfs else entry.blob_id == blob)


def remote_entries(api, repo, revision, folder, names):
    paths = {str(PurePosixPath(folder) / name): name for name in names}
    full = list(paths)
    files = {}
    for start in range(0, len(full), 100):
        entries = api.get_paths_info(repo, paths=full[start:start + 100], repo_type='dataset', revision=revision)
        for entry in entries:
            require(getattr(entry, 'blob_id', None), f'A directory occupies the package file {entry.path}.')
            files[paths[entry.path]] = entry
    return files


def download(api, repo, revision, entry):
    from ms_hub import download_file
    return Path(download_file(repo, filename=entry.path, revision=revision, repo_type='dataset',
                                endpoint=HUB, token=api.token))


def browse_rows(file):
    rows = json.loads(file.read_bytes())
    require(isinstance(rows, list), 'Expected an array in browse/templates.json.')
    result = {}
    for row in rows:
        require(isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'] not in result,
                'Expected unique template IDs in browse/templates.json.')
        result[row['id']] = row
    return result


def preserve_catalog(api, repo, head, entries, package, scratch, deletions):
    """Keep every existing template; identify a purely additive catalog/index change."""
    if 'catalog.json' not in entries:
        return True
    previous = scratch / 'previous'
    previous.mkdir()
    for name in ('catalog.json', 'search-index.sqlite3'):
        shutil.copyfile(download(api, repo, head, entries[name]), previous / name)
    old, new = read_snapshot(previous), read_snapshot(package)
    for item in old.items.keys() - new.items.keys():
        require(item in deletions and deletions[item].get('path', old.items[item][1]) == old.items[item][1],
                f'The staged catalog omits existing template {item}. '
                'Carry it forward, record its removal, or upload to a fresh subfolder.')
    return (old.header == new.header and old.catalog['_meta'] == new.catalog['_meta']
            and old.branches.keys() <= new.branches.keys()
            and all(new.items.get(item) == value for item, value in old.items.items()))


def preserve_log_headers(original, target, expected_head):
    remote = json.loads(original.read_bytes())
    staged = json.loads(target.read_bytes())
    merged = dict(staged)
    for key, value in remote.items():
        if key == 'operations':
            continue
        if key in staged and staged[key] != value:
            require(expected_head, f'The package changes operation log header {key!r}. '
                    'Prepare it against the target head and pass --expected-parent.')
        merged.setdefault(key, value)
    if merged == remote:
        shutil.copyfile(original, target)
    elif merged != staged:
        target.write_bytes(encoded(merged))


def row_assets(row):
    yield row['download']
    yield from row_preview_names(row)


def retained_files(api, repo, head, rows, local, remote):
    """Verify assets referenced by unchanged browse rows but omitted from local staging."""
    retained = {}
    for row in rows.values():
        for name in row_assets(row):
            if name in local:
                continue
            entry = remote.get(name)
            require(entry is not None and entry.size > 0, f'Missing previously hosted asset {name}.')
            if name == row['download']:
                require(entry.size == row['bytes'], f'The existing bundle size differs at {name}.')
                lfs = getattr(entry, 'lfs', None)
                digest = lfs.sha256 if lfs else local_hashes(download(api, repo, head, entry))[1]
                require(digest == row['sha256'], f'The existing bundle hash differs at {name}.')
            retained[name] = entry
    return retained


def stage_package(directory, staged, from_workspace, previous):
    from .package_files import validate_package
    from .stage_workspace import stage_workspace

    if from_workspace:
        stage_workspace(directory, staged, previous.values())
    else:
        for name in validate_package(directory, existing_rows=previous.values()):
            dest = staged / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(directory / name, dest)


def push_package(directory, repo=None, path=None, expected_parent=None, prior_folders=()):
    from .package_files import require_pyarrow, validate_package
    require_pyarrow()

    from ms_hub import FileAddition, ModelScopeApi, get_token, RepositoryNotFoundError

    directory = Path(directory).expanduser().absolute()
    require(directory.is_dir() and not directory.is_symlink(), 'Supply a DesignX workspace or prepared template package directory.')
    require(expected_parent is None or re.fullmatch(r'[0-9a-f]{40}', expected_parent),
            '--expected-parent requires the full personal Dataset commit SHA.')
    from_workspace = not any((directory / name).exists() for name in INDEXES)
    choose_platform(directory, 'ms', repo)
    token = get_token()
    require(token, 'Run `ms-hub login --endpoint https://www.modelscope.cn` on this machine and retry `dx push`.')
    api = ModelScopeApi(endpoint=HUB, token=token)
    user = api.whoami()['name']
    checkout = Path(__file__).resolve().parents[3]
    config_root = directory if from_workspace else checkout
    repo_id, branch, saved_path = parse_source(selected_source(config_root, repo, username=user))
    branch = branch or 'master'
    folder = path if path is not None else saved_path or '.'
    for value in (folder, *prior_folders):
        require(value == '.' or is_relative_path(value), 'Use a repository-relative folder or a single dot.')
    require(repo_id.split('/')[0].casefold() == user.casefold() and repo_id.casefold() != DEFAULT_SOURCE.casefold(),
            f'Choose a personal Dataset owned by {user} for dx push.')

    with ExitStack() as stack:
        if from_workspace:
            stack.enter_context(locked_workspace(directory))
        temp = stack.enter_context(TemporaryDirectory(prefix='.designx-push-', dir=directory if from_workspace else None))
        scratch = Path(temp)
        staged = scratch / 'package'
        staged.mkdir()

        staged_for_new_repo = False
        try:
            head = api.dataset_info(repo_id, revision=branch, expand=['sha']).sha
        except RepositoryNotFoundError as error:
            if getattr(error.response, 'status_code', None) != 404 or expected_parent is not None or branch != 'master':
                raise
            stage_package(directory, staged, from_workspace, {})
            validate_package(staged)
            api.create_repo(repo_id=repo_id, repo_type='dataset', private=False, exist_ok=True)
            info = api.dataset_info(repo_id, revision=branch, expand=['sha', 'private', 'gated'])
            require(info.private is False and not info.gated,
                    f'{repo_id} must be a public Dataset for automatic initialization.')
            head = info.sha
            staged_for_new_repo = True
        require(isinstance(head, str) and re.fullmatch(r'[0-9a-f]{40}', head), 'Could not pin the personal Dataset head.')
        headers = remote_entries(api, repo_id, head, folder, (*RECORDS, *INDEXES, 'README.md'))
        for group in (RECORDS, INDEXES):
            found = set(group) & headers.keys()
            require(not found or found == set(group), 'Incomplete existing records or browse indexes at the target path.')
        previous = browse_rows(download(api, repo_id, head, headers[BROWSE])) if BROWSE in headers else {}

        if not staged_for_new_repo:
            stage_package(directory, staged, from_workspace, previous)
        elif from_workspace and previous:
            # Another publisher populated the Dataset while we were staging.
            shutil.rmtree(staged)
            staged.mkdir()
            stage_package(directory, staged, from_workspace, previous)
        if from_workspace and (expected_parent is None or expected_parent == head):
            check_workspace_base(repo_id, head, '' if folder == '.' else folder, directory, staged, scratch,
                                 'catalog.json' in headers)
        names = validate_package(staged, existing_rows=previous.values())
        if 'README.md' in names and (folder != '.' or 'README.md' in headers):
            names = [name for name in names if name != 'README.md']
        rows = browse_rows(staged / BROWSE)
        prepare_submission_log(api, repo_id, head, folder, staged, prior_folders)
        pinned = from_workspace or expected_parent == head
        if 'operations.json' in headers:
            original = download(api, repo_id, head, headers['operations.json'])
            preserve_log_headers(original, staged / 'operations.json', pinned)
        _, events = read_log(staged)
        latest = {event['item_id']: event for event in events}
        deletions = {item: row for item, row in latest.items() if pinned and row['op'] == 'delete'}
        for item in previous.keys() - rows.keys():
            require(item in deletions and deletions[item].get('path', previous[item]['source_path']) ==
                    previous[item]['source_path'],
                    f'The package would drop hosted template {item}. Record its removal or carry it forward.')
        hashes = {name: local_hashes(staged / name) for name in names}
        paths = set(names)
        paths.update(name for row in rows.values() for name in row_assets(row))
        remote = remote_entries(api, repo_id, head, folder, sorted(paths))
        retained = retained_files(api, repo_id, head, rows, hashes, remote)
        changed = [name for name in names if name not in remote or not same_blob(remote[name], hashes[name])]
        revision = head
        if changed:
            require(expected_parent is None or expected_parent == head,
                    'The personal branch moved. Rebuild the package against its new head and retry.')
            additive = preserve_catalog(api, repo_id, head, headers, staged, scratch, deletions)
            if not pinned:
                old_assets = [n for n in changed if n in remote and n.startswith(('bundles/', 'previews/'))]
                require(additive and not old_assets and all(rows[k] == v for k, v in previous.items()),
                        'This upload revises existing content. Prepare it against the target head and pass --expected-parent.')
            additions = [FileAddition(path_in_repo=str(PurePosixPath(folder) / n), path_or_fileobj=staged / n)
                         for n in changed]
            commit = api.create_commit(repo_id=repo_id, repo_type='dataset', revision=branch, parent_commit=head,
                                       operations=additions, commit_message='Upload DesignX template package')
            revision = commit.oid
            require(isinstance(revision, str) and re.fullmatch(r'[0-9a-f]{40}', revision),
                    'Could not verify the new personal commit SHA.')
            verified = remote_entries(api, repo_id, revision, folder, sorted(paths))
            require(all(n in verified and same_blob(verified[n], digest) for n, digest in hashes.items())
                    and all(n in verified and verified[n].blob_id == old.blob_id for n, old in retained.items()),
                    f'Package verification failed at {repo_id}@{revision}.')
        if from_workspace:
            origin = {'platform': 'ms', 'repo_id': repo_id, 'revision': revision,
                      'path': str(PurePosixPath(folder) / 'catalog.json')}
            install(directory, staged, origin)
        return {'status': 'uploaded' if changed else 'up-to-date', 'repo_id': repo_id, 'revision': revision,
                'url': repo_url(repo_id, revision, '' if folder == '.' else folder),
                'uploaded': [str(PurePosixPath(folder) / n) for n in changed]}


def run_push(args):
    try:
        if args.directory and args.directory_option:
            raise ValueError('Pass one directory as a positional argument or with --directory.')
        directory = args.directory or args.directory_option or Path(__file__).resolve().parents[3]
        result = push_package(directory, args.repo, args.path, args.expected_parent, args.prior_folder)
    except Exception as error:
        status = getattr(getattr(error, 'response', None), 'status_code', None)
        if status in (401, 403):
            message = 'Run `ms-hub login --endpoint https://www.modelscope.cn` on this machine with write access to the personal Dataset.'
        elif status in (409, 412):
            message = 'The personal branch moved. Check the published files and prepare against the new head before retrying.'
        elif status:
            message = f'ModelScope returned HTTP {status}.'
        elif isinstance(error, ImportError):
            message = f'Missing upload dependency: {error}'
        elif isinstance(error, (ValueError, OSError, sqlite3.Error)):
            message = str(error)
        else:
            raise
        raise SystemExit(f'Error: {message}') from error
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


def configure_push(parser):
    parser.add_argument('directory', type=Path, nargs='?', help='DesignX workspace or prepared template package')
    parser.add_argument('--directory', dest='directory_option', type=Path, help='DesignX workspace or prepared template package')
    parser.add_argument('--repo', help='Personal Dataset ID or tree URL (default: saved destination or your DesignX-dev)')
    parser.add_argument('--path', help='Destination folder in the personal Dataset, or . for the root')
    parser.add_argument('--expected-parent', help='Personal commit used while preparing this package')
    parser.add_argument('--prior-folder', action='append', default=[], help='Earlier publication folder for these events')
    parser.set_defaults(handler=run_push)

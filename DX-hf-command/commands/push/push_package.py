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

from clone.clone_records import DEFAULT_SOURCE, HUB, OFFICIAL_RECORDS, RECORDS, parse_source
from dataset_platform import choose_platform
from iteration import is_relative_path, read_object, require
from preview_paths import asset_prefix, row_preview_names
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from pull.pull_records import encoded, install, locked_workspace, repo_url, selected_source
from shard_sources import load_local_manifest, manifest_name, strip_item_sources
from .push_records import check_workspace_base, prepare_submission_log
from .shards import LEGACY_MANIFEST, validate_manifest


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
    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(repo, filename=entry.path, revision=revision, repo_type='dataset',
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
    yield from row_preview_names(row, allow_shards=True, legacy_shards=False)


def retired_indexes(previous, staged, name):
    """Remove only the generated indexes for a shard with no remaining active templates."""
    if previous is None:
        return set()
    current = read_object((staged / name).read_text(encoding='utf-8'))
    retired = {group['path'] for group in previous['shards']} - {group['path'] for group in current['shards']}
    return {folder + name for folder in retired for name in (*OFFICIAL_RECORDS, *INDEXES)}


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


def stage_package(directory, staged, from_workspace, repo_id, previous, previous_manifest=None):
    from .package_files import read_manifest, validate_package
    from .stage_workspace import stage_workspace, write_json

    if from_workspace:
        stage_workspace(directory, staged, previous.values(), previous_manifest=previous_manifest, repo_id=repo_id)
    else:
        names = validate_package(directory, existing_rows=previous.values(), previous_manifest=previous_manifest,
                                 repo_id=repo_id, legacy_input=True)
        current = manifest_name(repo_id)
        for name in names:
            if name in (LEGACY_MANIFEST, current):
                # A commit cannot contain its own SHA. Only the local verified copy gets that pin.
                data = read_manifest(directory / name, name, repo_id)
                data.pop('revision', None)
                write_json(staged / current, {'repo_id': repo_id, **data})
                continue
            dest = staged / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(directory / name, dest)
        strip_item_sources(staged)


def push_package(directory, repo=None, path=None, expected_parent=None, prior_folders=(), *, private=False):
    from .package_files import read_manifest, select_manifest, require_pyarrow, validate_package
    require_pyarrow()

    from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi, get_token
    from huggingface_hub.errors import RepositoryNotFoundError

    directory = Path(directory).expanduser().absolute()
    require(directory.is_dir() and not directory.is_symlink(), 'Supply a DesignX workspace or prepared template package directory.')
    require(expected_parent is None or re.fullmatch(r'[0-9a-f]{40}', expected_parent),
            '--expected-parent requires the full personal Dataset commit SHA.')
    # Local workspaces may contain manifests for several repositories but no published browse indexes.
    from_workspace = not any((directory / name).exists() for name in INDEXES)
    choose_platform(directory, 'hf', repo)
    token = get_token()
    require(token, 'Run `hf auth login` on this machine and retry `dx push`.')
    api = HfApi(endpoint=HUB, token=token)
    user = api.whoami()['name']
    checkout = Path(__file__).resolve().parents[3]
    config_root = directory if from_workspace else checkout
    repo_id, branch, saved_path = parse_source(selected_source(config_root, repo, username=user))
    branch = branch or 'main'
    folder = path if path is not None else saved_path or '.'
    for value in (folder, *prior_folders):
        require(value == '.' or is_relative_path(value), 'Use a repository-relative folder or a single dot.')
    require(repo_id.split('/')[0].casefold() == user.casefold() and repo_id.casefold() != DEFAULT_SOURCE.casefold(),
            f'Choose a personal Dataset owned by {user} for dx push.')
    manifest = manifest_name(repo_id)

    with ExitStack() as stack:
        if from_workspace:
            stack.enter_context(locked_workspace(directory))
            load_local_manifest(directory, repo_id)  # Detect colliding filenames before any remote write.
        temp = stack.enter_context(TemporaryDirectory(prefix='.designx-push-', dir=directory if from_workspace else None))
        scratch = Path(temp)
        staged = scratch / 'package'
        staged.mkdir()

        staged_for_new_repo = False
        try:
            info = api.dataset_info(repo_id, revision=branch, expand=['sha', 'private'] if private else ['sha'])
            require(not private or info.private is True, f'--private requires a private Dataset. Check {repo_id}.')
            head = info.sha
        except RepositoryNotFoundError as error:
            if getattr(error.response, 'status_code', None) != 404 or expected_parent is not None or branch != 'main':
                raise
            stage_package(directory, staged, from_workspace, repo_id, {})
            validate_package(staged, repo_id=repo_id)
            api.create_repo(repo_id=repo_id, repo_type='dataset', private=private, exist_ok=True)
            info = api.dataset_info(repo_id, revision=branch, expand=['sha', 'private', 'gated'])
            require(info.private is private and not info.gated,
                    f'Unexpected visibility or gated access during initialization of {repo_id}.')
            head = info.sha
            staged_for_new_repo = True
        require(isinstance(head, str) and re.fullmatch(r'[0-9a-f]{40}', head), 'Could not pin the personal Dataset head.')
        headers = remote_entries(api, repo_id, head, folder,
                                 (*RECORDS, *INDEXES, manifest, LEGACY_MANIFEST, 'README.md'))
        for group in (RECORDS, INDEXES):
            found = set(group) & headers.keys()
            require(not found or found == set(group), 'Incomplete existing records or browse indexes at the target path.')
        previous = browse_rows(download(api, repo_id, head, headers[BROWSE])) if BROWSE in headers else {}
        previous_manifest = None
        source = select_manifest(headers, repo_id)
        if source:
            require(BROWSE in headers, 'Missing browse indexes for the existing shard manifest.')
            prior = download(api, repo_id, head, headers[source])
            previous_manifest = read_manifest(prior, source, repo_id)
            validate_manifest(previous_manifest, previous.values())
        else:
            require(not any(asset_prefix(row.get('download')) for row in previous.values()),
                    f'Existing sharded paths require a pinned {manifest}.')

        if not staged_for_new_repo:
            stage_package(directory, staged, from_workspace, repo_id, previous, previous_manifest)
        elif from_workspace and (previous or previous_manifest is not None):
            # Another publisher populated the Dataset while we were staging.
            shutil.rmtree(staged)
            staged.mkdir()
            stage_package(directory, staged, from_workspace, repo_id, previous, previous_manifest)
        if from_workspace and (expected_parent is None or expected_parent == head):
            check_workspace_base(repo_id, head, '' if folder == '.' else folder, directory, staged, scratch,
                                 'catalog.json' in headers)
        names = validate_package(staged, existing_rows=previous.values(), previous_manifest=previous_manifest,
                                 repo_id=repo_id)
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
        obsolete = retired_indexes(previous_manifest, staged, manifest)
        if source == LEGACY_MANIFEST:
            obsolete.add(LEGACY_MANIFEST)
        paths = set(names) | obsolete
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
                old_assets = [n for n in changed if n in remote
                              and n.removeprefix(asset_prefix(n)).startswith(('bundles/', 'previews/'))]
                require(additive and not old_assets and all(rows[k] == v for k, v in previous.items()),
                        'This upload revises existing content. Prepare it against the target head and pass --expected-parent.')
            additions = [CommitOperationAdd(path_in_repo=str(PurePosixPath(folder) / n), path_or_fileobj=staged / n)
                         for n in changed]
            removals = [CommitOperationDelete(path_in_repo=str(PurePosixPath(folder) / n))
                        for n in sorted(obsolete & remote.keys())]
            commit = api.create_commit(repo_id=repo_id, repo_type='dataset', revision=branch, parent_commit=head,
                                       operations=additions + removals, commit_message='Upload DesignX template package')
            revision = commit.oid
            require(isinstance(revision, str) and re.fullmatch(r'[0-9a-f]{40}', revision),
                    'Could not verify the new personal commit SHA.')
            verified = remote_entries(api, repo_id, revision, folder, sorted(paths))
            require(obsolete.isdisjoint(verified)
                    and all(n in verified and same_blob(verified[n], digest) for n, digest in hashes.items())
                    and all(n in verified and verified[n].blob_id == old.blob_id for n, old in retained.items()),
                    f'Package verification failed at {repo_id}@{revision}.')
        if from_workspace:
            origin = {'repo_id': repo_id, 'revision': revision,
                      'path': str(PurePosixPath(folder) / 'catalog.json')}
            manifests = []
            if manifest in names:
                data = read_manifest(staged / manifest, manifest, repo_id)
                if folder != '.':
                    data['folder'] = folder
                manifests.append({**data, 'revision': revision})
            install(directory, staged, origin, manifests=manifests)
        return {'status': 'uploaded' if changed else 'up-to-date', 'repo_id': repo_id, 'revision': revision,
                'url': repo_url(repo_id, revision, '' if folder == '.' else folder),
                'uploaded': [str(PurePosixPath(folder) / n) for n in changed]}


def run_push(args):
    try:
        if args.directory and args.directory_option:
            raise ValueError('Pass one directory as a positional argument or with --directory.')
        directory = args.directory or args.directory_option or Path(__file__).resolve().parents[3]
        result = push_package(directory, args.repo, args.path, args.expected_parent, args.prior_folder,
                              private=args.private)
    except Exception as error:
        status = getattr(getattr(error, 'response', None), 'status_code', None)
        if status in (401, 403):
            message = 'Run `hf auth login` on this machine with write access to the personal Dataset.'
        elif status in (409, 412):
            message = 'The personal branch moved. Check the published files and prepare against the new head before retrying.'
        elif status:
            message = f'Hugging Face returned HTTP {status}.'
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
    parser.add_argument('--private', action='store_true',
                        help='Create a missing Dataset as private and refuse to push to a public Dataset')
    parser.add_argument('--path', help='Destination folder in the personal Dataset, or . for the root')
    parser.add_argument('--expected-parent', help='Personal commit used while preparing this package')
    parser.add_argument('--prior-folder', action='append', default=[], help='Earlier publication folder for these events')
    parser.set_defaults(handler=run_push)

import argparse
from contextlib import closing, suppress
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
from urllib.parse import quote

# Reuse the shared Dataset helpers from the checkout that supplies this command.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'designx-dataset-release' / 'scripts'))

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'skills' / 'designx' / 'scripts'))

from dataset_platform import choose_platform
from workspace_lock import archive_lock
from shard_sources import fetch_manifest, load_local_manifest, manifest_name, save_local_manifest, strip_item_sources
from portable_files import install_new, sqlite_read_uri, template_paths_by_id
from fetch_catalog import DEFAULT_SOURCE, HUB, download_record, parse_source
from iteration import is_relative_path, read_object, require


OFFICIAL_RECORDS = ('catalog.json', 'search-index.sqlite3')
RECORDS = ('catalog.json', 'operations.json', 'search-index.sqlite3')
SOURCE_RECORD = '.designx/catalog-source.json'


def is_official(repo_id):
    return repo_id.casefold() == DEFAULT_SOURCE.casefold()


def empty_author_log(origin):
    return {'base': {'repo_id': origin['repo_id'], 'revision': origin['revision'],
                     'catalog_path': origin['path']},
            'operations': []}


def download_records(source, existing=()):
    repo_id, revision, folder = parse_source(source)
    records = OFFICIAL_RECORDS if is_official(repo_id) else RECORDS
    remote_paths = {name: f'{folder}/{name}' if folder else name for name in records}
    try:
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError as error:
        raise ValueError('Install huggingface_hub to initialize from the Hub.') from error
    from huggingface_hub.errors import EntryNotFoundError, HfHubHTTPError, LocalEntryNotFoundError

    downloads = {}
    if 'catalog.json' not in existing:
        downloads['catalog.json'], sha = download_record(repo_id, revision, remote_paths['catalog.json'])
    else:
        sha = revision if revision and re.fullmatch(r'[0-9a-f]{40}', revision) else HfApi(
            endpoint=HUB,
        ).dataset_info(repo_id, revision=revision, expand=['sha']).sha
        require(isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{40}', sha),
                f'Could not resolve a commit for Dataset {repo_id}.')
    for name in records:
        if name in downloads or name in existing:
            continue
        try:
            downloads[name] = Path(hf_hub_download(
                repo_id, filename=remote_paths[name], revision=sha, repo_type='dataset', endpoint=HUB,
            ))
        except LocalEntryNotFoundError as error:
            raise ValueError(f'Could not download {remote_paths[name]} from {repo_id} at {sha}.') from error
        except EntryNotFoundError as error:
            raise ValueError(f'Missing {remote_paths[name]} in {repo_id} at {sha}.') from error
        except HfHubHTTPError as error:
            status = getattr(error.response, 'status_code', 'unknown')
            raise ValueError(f'Could not read {remote_paths[name]} from {repo_id} at {sha} (HTTP {status}).') from error
    origin = {'repo_id': repo_id, 'revision': sha, 'path': remote_paths['catalog.json']}
    return downloads, origin


def materialize_records(downloads, origin, directory, existing):
    for name, downloaded in downloads.items():
        shutil.copyfile(downloaded, directory / name)
    for name, path in existing.items():
        if name not in downloads:
            install_new(path, directory / name)
    if is_official(origin['repo_id']) and 'operations.json' not in existing:
        log = json.dumps(empty_author_log(origin), ensure_ascii=False, indent=2) + '\n'
        (directory / 'operations.json').write_text(log, encoding='utf-8', newline='\n')
    validate(directory)


def snapshot_manifests(directory, snapshot, origin, *, api=None):
    """Pin each inventory independently, including the official base of a personal Dataset."""
    repo = DEFAULT_SOURCE if is_official(origin['repo_id']) else origin['repo_id']
    folder = origin['path'].rpartition('/')[0] or '.'
    own = fetch_manifest(repo, origin['revision'], folder, api=api)
    if own is not None:
        yield own
    if is_official(repo):
        return
    base = read_object((snapshot / 'operations.json').read_text(encoding='utf-8'))['base']
    if not is_official(base['repo_id']) or base['catalog_path'] != 'catalog.json':
        return
    current = load_local_manifest(directory, DEFAULT_SOURCE)
    meta = read_object((snapshot / 'catalog.json').read_text(encoding='utf-8'))['_meta']
    checkpoint = meta.get('designx_upstream_revision')
    if current is not None:
        # A personal pull must not roll an independently synced official source back.
        if not checkpoint or checkpoint == current.get('revision'):
            return
        local = directory / 'catalog.json'
        if local.is_file():
            prior = read_object(local.read_text(encoding='utf-8'))['_meta']
            if prior.get('designx_upstream_revision') == checkpoint:
                return
    revision = checkpoint or base['revision']
    upstream = fetch_manifest(DEFAULT_SOURCE, revision, api=api)
    if upstream is None or upstream == current:
        return
    if current and current.get('revision'):
        from huggingface_hub import HfApi
        history = (api or HfApi(endpoint=HUB)).list_repo_commits(
            DEFAULT_SOURCE, revision=revision, repo_type='dataset',
        )
        if not any(commit.commit_id == current['revision'] for commit in history):
            return
    yield upstream


def stage_manifests(directory, stage, manifests):
    """Check for filename collisions before adding sidecars to the workspace transaction."""
    names = []
    for data in manifests:
        repo = data['repo_id']
        name = manifest_name(repo)
        load_local_manifest(directory, repo)  # Reject a conflicting owner/name or symlink.
        require(name not in names, f'Duplicate manifest at {name}.')
        save_local_manifest(stage, data)
        names.append(name)
    return names


def catalog_paths(catalog):
    metadata = catalog.get('_meta')
    require(isinstance(metadata, dict) and metadata.get('schema_version') == '5.0',
            'Expected DesignX catalog schema version 5.0.')
    paths = []

    def collect(nodes, remaining):
        require(isinstance(nodes, list), 'Invalid DesignX catalog tree.')
        if remaining == 0:
            paths.extend(nodes)
            return
        for child in nodes:
            require(isinstance(child, dict) and len(child) == 1, 'Invalid DesignX catalog facet.')
            collect(next(iter(child.values())), remaining - 1)

    for kind, children in catalog.items():
        if kind != '_meta':
            collect(children, 6)
    return set(template_paths_by_id(paths).values())


def validate_operations(path):
    log = read_object(path.read_text(encoding='utf-8'))
    base = log.get('base')
    operations = log.get('operations')
    require(isinstance(base, dict), 'The operations log is missing its base object.')
    repo_id, revision = base.get('repo_id'), base.get('revision')
    require(isinstance(repo_id, str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo_id)
            and is_relative_path(repo_id), 'The operations log has an invalid base repository.')
    require(isinstance(revision, str) and re.fullmatch(r'[0-9a-f]{40}', revision),
            'The operations log base must identify a full commit SHA.')
    require(is_relative_path(base.get('catalog_path')), 'The operations log has an invalid base catalog path.')
    require(isinstance(operations, list) and all(isinstance(row, dict) for row in operations),
            'The operations log must contain an operations array of objects.')


def validate_catalog_index(stage):
    catalog = (stage / 'catalog.json').read_bytes()
    paths = catalog_paths(read_object(catalog.decode('utf-8')))

    index_url = sqlite_read_uri(stage / 'search-index.sqlite3', immutable=True)
    with closing(sqlite3.connect(index_url, uri=True)) as index:
        require(index.execute('PRAGMA integrity_check').fetchall() == [('ok',)],
                'The DesignX search index failed its SQLite integrity check.')
        header = dict(index.execute('SELECT key, value FROM header'))
        require(header.get('schema_version') == 'designx-search-index-v1', 'Invalid DesignX search index schema.')
        require(header.get('catalog_sha256') == hashlib.sha256(catalog).hexdigest(),
                'The search index does not match the downloaded catalog bytes.')
        indexed_paths = [path for (path,) in index.execute('SELECT path FROM templates')]
        require(len(indexed_paths) == len(paths) and set(indexed_paths) == paths,
                'The search index template paths do not match the catalog.')


def validate(stage):
    validate_catalog_index(stage)
    validate_operations(stage / 'operations.json')


def install(directory, stage, origin, *, replace_source=False, manifests=()):
    state = directory / '.designx'
    require(not state.is_symlink() and (not state.exists() or state.is_dir()),
            f'Use a regular state directory at {state}.')

    pending = []
    source_update = None
    for name in (*RECORDS, SOURCE_RECORD, *manifests):
        target = directory / name
        require(not target.is_symlink(), f'Refusing to write through a symbolic link at {target}.')
        if not target.exists():
            pending.append(name)
            continue
        require(target.is_file(), f'Expected a regular file at {target}.')
        if name == SOURCE_RECORD:
            saved = read_object(target.read_text(encoding='utf-8'))
            matches = saved == origin
            if not matches and replace_source:
                require(all(saved[k] == origin[k] for k in ('repo_id', 'revision', 'path')),
                        'Refusing to replace the saved workspace source during recovery.')
                source_update = target
                continue
        elif name == 'operations.json' and is_official(origin['repo_id']):
            # A repeat of an official clone may already have an author history.
            validate_operations(target)
            matches = True
        else:
            matches = target.read_bytes() == (stage / name).read_bytes()
        require(matches, f'{target} differs from this snapshot. Choose a new directory or keep the existing workspace.')

    created = []
    state_created = False
    try:
        if SOURCE_RECORD in pending and not state.exists():
            state.mkdir()
            state_created = True
        for name in pending:
            staged = stage / name
            target = directory / name
            created.append((install_new(staged, target), target))
        if source_update is not None:
            os.replace(stage / SOURCE_RECORD, source_update)
    except BaseException:
        for identity, target in reversed(created):
            with suppress(FileNotFoundError):
                if os.path.samestat(identity, target.lstat()):
                    target.unlink()
        if state_created:
            with suppress(OSError):
                state.rmdir()
        raise
    return pending + ([SOURCE_RECORD] if source_update is not None else [])


def local_records(directory):
    state = directory / '.designx'
    require(not state.is_symlink() and (not state.exists() or state.is_dir()),
            f'Use a regular state directory at {state}.')
    result = {}
    for name in (*RECORDS, SOURCE_RECORD):
        target = directory / name
        require(not target.is_symlink() and (not target.exists() or target.is_file()),
                f'Use a regular file at {target}.')
        if target.is_file():
            result[name] = target
    source = result.pop(SOURCE_RECORD, None)
    origin = read_object(source.read_text(encoding='utf-8')) if source else None
    if origin is not None:
        revision = origin.get('revision')
        repo = origin.get('repo_id')
        require(isinstance(repo, str) and parse_source(repo) == (repo, None, '')
                and isinstance(revision, str) and re.fullmatch(r'[0-9a-f]{40}', revision)
                and is_relative_path(origin.get('path')), f'Invalid catalog source in {source}.')
    return result, origin


def cached_official_pair(directory, existing, revision):
    # Cache directories contain only a commit ID. An unbound cache may belong
    # to a different Dataset, even if its catalog and index agree.
    path = directory / '.designx-cache' / revision
    downloads = {name: path / name for name in OFFICIAL_RECORDS}
    if not all(file.is_file() for file in downloads.values()):
        return None
    if any(file.read_bytes() != downloads[name].read_bytes()
           for name, file in existing.items() if name in downloads):
        return None
    try:
        validate_catalog_index(path)
    except (OSError, ValueError, sqlite3.Error):
        return None
    return {name: file for name, file in downloads.items() if name not in existing}, {
        'repo_id': DEFAULT_SOURCE, 'revision': revision, 'path': 'catalog.json',
    }


def select_records(directory, source, existing, origin):
    repo, revision, folder = parse_source(source)
    default = source == DEFAULT_SOURCE
    catalog_path = f'{folder}/catalog.json' if folder else 'catalog.json'
    if origin and not default:
        require((repo.casefold(), catalog_path) == (origin['repo_id'].casefold(), origin['path'])
                and (revision is None or not re.fullmatch(r'[0-9a-f]{40}', revision)
                     or revision == origin['revision']), 'The requested source differs from this workspace.')

    pair_present = all(name in existing for name in OFFICIAL_RECORDS)
    if pair_present:
        validate_catalog_index(directory)
    if 'operations.json' in existing:
        validate_operations(existing['operations.json'])
        if pair_present and (default or (origin is not None and revision in (None, origin['revision']))):
            return {}, origin, True

    if origin and (default or revision in (None, origin['revision'])):
        if pair_present and is_official(origin['repo_id']):
            return {}, origin, False
        # Recover missing records only from the saved Dataset and revision.
        repo, revision, catalog_path = origin['repo_id'], origin['revision'], origin['path']

    if is_official(repo) and catalog_path == 'catalog.json' and revision and re.fullmatch(r'[0-9a-f]{40}', revision):
        cached = cached_official_pair(directory, existing, revision)
        if cached is not None:
            downloads, pinned = cached
            return downloads, pinned, False

    if pair_present and 'operations.json' not in existing and is_official(repo) and origin is None:
        raise ValueError('Cannot initialize operations.json without a verified source for the existing catalog. '
                         'Provide the matching cached pair and its pinned Dataset URL with --source.')
    if revision is not None:
        prefix = catalog_path.removesuffix('catalog.json').rstrip('/')
        source = f'{HUB}/datasets/{repo}/tree/{quote(revision, safe="")}' + (f'/{quote(prefix)}' if prefix else '')
    # Without a source marker, verify a complete local snapshot against an explicit source.
    reusable = existing if origin is not None or not pair_present else ()
    downloads, pinned = download_records(source, reusable)
    return downloads, pinned, False


def clone_records(directory, source=DEFAULT_SOURCE):
    directory = directory.expanduser().absolute()
    require(not directory.is_symlink() and (not directory.exists() or directory.is_dir()),
            f'Use a regular workspace directory at {directory}.')
    choose_platform(directory, 'hf', source)
    workspace_created = not directory.exists()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with archive_lock(directory):
            choose_platform(directory, 'hf', source)
            existing, previous = local_records(directory)
            downloads, origin, reused = select_records(directory, source, existing, previous)
            created = []
            if not reused:
                with tempfile.TemporaryDirectory(prefix='.designx-clone-', dir=directory) as scratch:
                    stage = Path(scratch)
                    materialize_records(downloads, origin, stage, existing)
                    manifests = []
                    # A partial repair or a cache-only clone must still work offline.
                    cache = directory / '.designx-cache' / origin['revision']
                    if any(not path.is_relative_to(cache) for path in downloads.values()):
                        manifests = stage_manifests(directory, stage, snapshot_manifests(directory, stage, origin))
                    if existing.keys().isdisjoint(OFFICIAL_RECORDS):
                        strip_item_sources(stage)
                    state = stage / SOURCE_RECORD
                    state.parent.mkdir()
                    state.write_text(json.dumps(origin, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
                    replace_source = source == DEFAULT_SOURCE and not existing and previous is not None
                    created = install(directory, stage, origin, replace_source=replace_source,
                                      manifests=manifests)
    except BaseException:
        if workspace_created:
            with suppress(OSError):
                directory.rmdir()
        raise
    return {
        'status': 'cloned' if created else 'reused',
        'directory': str(directory),
        'source': origin,
        'created': created,
    }


def configure_clone(parser):
    checkout = Path(__file__).resolve().parents[3]
    parser.add_argument('--directory', type=Path, default=checkout,
                        help='Destination directory (default: the DesignX checkout containing this command)')
    parser.add_argument('--source', default=DEFAULT_SOURCE, help='Dataset repository ID, page URL, or tree URL')
    parser.set_defaults(handler=run_clone)


def run_clone(args):
    try:
        result = clone_records(args.directory, args.source)
    except (OSError, ValueError, sqlite3.Error) as error:
        raise SystemExit(f'Error: {error}') from error
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


def main():
    parser = argparse.ArgumentParser(description='Clone DesignX records from one pinned Dataset commit.')
    configure_clone(parser)
    run_clone(parser.parse_args())


if __name__ == '__main__':
    main()

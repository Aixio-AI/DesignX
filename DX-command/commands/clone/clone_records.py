import argparse
from contextlib import closing, suppress
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
import sys
import tempfile

# Reuse the shared Dataset helpers from the checkout that supplies this command.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'designx-dataset-release' / 'scripts'))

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


def download_records(source):
    repo_id, revision, folder = parse_source(source)
    records = OFFICIAL_RECORDS if is_official(repo_id) else RECORDS
    remote_paths = {name: f'{folder}/{name}' if folder else name for name in records}
    catalog, sha = download_record(repo_id, revision, remote_paths['catalog.json'])

    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import EntryNotFoundError, HfHubHTTPError, LocalEntryNotFoundError

    downloads = {'catalog.json': catalog}
    for name in records[1:]:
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


def materialize_records(downloads, origin, directory):
    directory.mkdir(parents=True, exist_ok=True)
    for name, downloaded in downloads.items():
        shutil.copyfile(downloaded, directory / name)
    if is_official(origin['repo_id']):
        log = json.dumps(empty_author_log(origin), ensure_ascii=False, indent=2) + '\n'
        (directory / 'operations.json').write_text(log, encoding='utf-8')
    validate(directory)


def catalog_paths(catalog):
    metadata = catalog.get('_meta')
    require(isinstance(metadata, dict) and metadata.get('schema_version') == '5.0',
            'Expected DesignX catalog schema version 5.0.')
    paths = set()

    def collect(nodes, remaining):
        require(isinstance(nodes, list), 'Invalid DesignX catalog tree.')
        if remaining == 0:
            for path in nodes:
                require(is_relative_path(path), f'Invalid relative template path: {path!r}')
                require(path not in paths, f'Duplicate template path: {path!r}')
                paths.add(path)
            return
        for child in nodes:
            require(isinstance(child, dict) and len(child) == 1, 'Invalid DesignX catalog facet.')
            collect(next(iter(child.values())), remaining - 1)

    for kind, children in catalog.items():
        if kind != '_meta':
            collect(children, 6)
    return paths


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

    index_url = (stage / 'search-index.sqlite3').resolve().as_uri() + '?mode=ro&immutable=1'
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


def install(directory, stage, origin):
    state = directory / '.designx'
    require(not state.is_symlink() and (not state.exists() or state.is_dir()),
            f'Use a regular state directory at {state}.')

    pending = []
    for name in (*RECORDS, SOURCE_RECORD):
        target = directory / name
        require(not target.is_symlink(), f'Refusing to write through a symbolic link at {target}.')
        if not target.exists():
            pending.append(name)
            continue
        require(target.is_file(), f'Expected a regular file at {target}.')
        if name == SOURCE_RECORD:
            matches = read_object(target.read_text(encoding='utf-8')) == origin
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
            os.link(staged, target)
            created.append((staged, target))
    except BaseException:
        for staged, target in reversed(created):
            with suppress(FileNotFoundError):
                if os.path.samestat(staged.stat(), target.lstat()):
                    target.unlink()
        if state_created:
            with suppress(OSError):
                state.rmdir()
        raise
    return pending


def clone_records(directory, source=DEFAULT_SOURCE):
    directory = directory.expanduser().absolute()
    require(not directory.is_symlink() and (not directory.exists() or directory.is_dir()),
            f'Use a regular workspace directory at {directory}.')
    downloads, origin = download_records(source)
    workspace_created = not directory.exists()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix='.designx-clone-', dir=directory) as scratch:
            stage = Path(scratch)
            materialize_records(downloads, origin, stage)
            state = stage / SOURCE_RECORD
            state.parent.mkdir()
            state.write_text(json.dumps(origin, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

            lock = directory / '.archive.lock'
            lock_fd = os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
            with os.fdopen(lock_fd, 'rb+') as lock_file:
                require(stat.S_ISREG(os.fstat(lock_file.fileno()).st_mode), f'Use a regular archive lock at {lock}.')
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                created = install(directory, stage, origin)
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
    print(json.dumps(result, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description='Clone DesignX records from one pinned Dataset commit.')
    configure_clone(parser)
    run_clone(parser.parse_args())


if __name__ == '__main__':
    main()

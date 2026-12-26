import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from iteration import is_relative_path, read_object

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'skills' / 'designx' / 'scripts'))
from dataset_platform import choose_platform
from first_use import MS_DATASET
from portable_files import install_new


HUB = 'https://www.modelscope.cn'
DEFAULT_SOURCE = MS_DATASET


def parse_source(source):
    url = urlsplit(source)
    if not url.scheme:
        repo_id, revision, folder = source, None, ''
    else:
        parts = [unquote(part) for part in url.path.strip('/').split('/')]
        if (url.scheme != 'https' or url.netloc.lower() not in {'www.modelscope.cn', 'modelscope.cn'}
                or parts[:1] != ['datasets'] or len(parts) < 3):
            raise ValueError('Use a ModelScope Dataset URL or owner/dataset.')
        repo_id = '/'.join(parts[1:3]).removesuffix('.git')
        query = parse_qs(url.query, keep_blank_values=True)
        revisions = query.get('revision', []) + query.get('Revision', [])
        folders = query.get('path', []) + query.get('Root', [])
        if len(revisions) > 1 or len(folders) > 1:
            raise ValueError('Ambiguous ModelScope revision or directory.')
        revision = revisions[0] if revisions else None
        folder = folders[0].strip('/') if folders else ''
        if len(parts) > 3 and parts[3:] != ['files']:
            if len(parts) < 5 or parts[3] != 'tree' or revisions or folders:
                raise ValueError('Use a ModelScope Dataset page, files page, or /tree/<revision>/<folder> URL.')
            revision, folder = parts[4], '/'.join(parts[5:])
        if folder and not is_relative_path(folder):
            raise ValueError('Invalid folder in the Dataset URL.')
        if revision is not None and (not is_relative_path(revision) or revision.startswith('-')):
            raise ValueError('Invalid revision in the Dataset URL.')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo_id) or not is_relative_path(repo_id):
        raise ValueError('Expected a Dataset repository ID in the form owner/dataset.')
    return repo_id, revision, folder


def download_record(repo_id, revision, record):
    try:
        from ms_hub import ModelScopeApi, download_file, EntryNotFoundError, HubError, LocalEntryNotFoundError
    except ImportError as error:
        raise ValueError('Install modelscope-hub to fetch a catalog from the Hub.') from error

    try:
        info = ModelScopeApi(endpoint=HUB).dataset_info(repo_id, revision=revision, expand=['sha'])
        if not info.sha or not re.fullmatch(r'[0-9a-f]{40}', info.sha):
            raise ValueError(f'Could not resolve a commit for Dataset {repo_id}.')
        path = download_file(repo_id, filename=record, revision=info.sha, repo_type='dataset', endpoint=HUB)
    except LocalEntryNotFoundError as error:
        raise ValueError(f'Could not download {record} from Dataset {repo_id}.') from error
    except EntryNotFoundError as error:
        raise ValueError(f'Dataset {repo_id} has no {record}. Supply the existing record path with --record.') from error
    except HubError as error:
        status = getattr(error.response, 'status_code', 'unknown')
        raise ValueError(f'Could not read the catalog from Dataset {repo_id} (HTTP {status}).') from error
    return Path(path), info.sha


def catalog_state(path, status):
    catalog = read_object(path.read_text(encoding='utf-8'))
    metadata = catalog.get('_meta', {})
    if not isinstance(metadata, dict):
        raise ValueError('The catalog _meta field must be an object.')
    return {
        'status': status,
        'path': str(path),
        'source': metadata.get('designx_catalog_source', metadata.get('designx_source')),
    }


def fetch_catalog(directory, source=DEFAULT_SOURCE, record='catalog.json'):
    choose_platform(directory, 'ms', source)
    existing = {entry.name: entry for entry in directory.iterdir()} if directory.is_dir() else {}
    for filename in ('catalog.json', 'Catalog.json'):
        target = existing.get(filename)
        if target is None:
            continue
        if target.is_symlink():
            raise ValueError(f'Use a regular working catalog instead of a symbolic link at {target}.')
        return catalog_state(target, 'reused')

    repo_id, revision, folder = parse_source(source)
    if not is_relative_path(record):
        raise ValueError('--record must be a relative path in the Dataset or linked folder.')
    record_path = '/'.join(part for part in (folder, record) if part)
    cached_record, sha = download_record(repo_id, revision, record_path)
    catalog = read_object(cached_record.read_text(encoding='utf-8'))
    metadata = catalog.setdefault('_meta', {})
    if not isinstance(metadata, dict):
        raise ValueError('The catalog _meta field must be an object.')
    origin = {'platform': 'ms', 'repo_id': repo_id, 'revision': sha, 'path': record_path}
    if metadata.setdefault('designx_source', origin) != origin or 'designx_catalog_source' in metadata:
        metadata['designx_catalog_source'] = origin

    directory.mkdir(parents=True, exist_ok=True)
    target = directory / 'catalog.json'
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        pending = Path(scratch) / target.name
        pending.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')
        try:
            install_new(pending, target)
        except FileExistsError:
            if target.is_symlink():
                raise ValueError(f'Use a regular working catalog instead of a symbolic link at {target}.')
            return catalog_state(target, 'reused')
    return {'status': 'downloaded', 'path': str(target), 'source': origin}


def main():
    parser = argparse.ArgumentParser(description='Fetch one DesignX catalog into an author workspace.')
    parser.add_argument('--directory', type=Path, required=True, help='Local author workspace')
    parser.add_argument('--source', default=DEFAULT_SOURCE, help='Dataset repository ID, page URL, or tree URL')
    parser.add_argument('--record', default='catalog.json', help='Catalog path relative to the linked folder')
    args = parser.parse_args()
    try:
        result = fetch_catalog(args.directory, args.source, args.record)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Error: {error}\n')
    print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8'))


if __name__ == '__main__':
    main()

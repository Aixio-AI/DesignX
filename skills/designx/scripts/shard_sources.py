"""Repository-scoped shard manifests, separate from the searchable catalog."""
from contextlib import closing
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
from tempfile import TemporaryDirectory

from portable_files import checked_child, is_portable_path


_SHA = re.compile(r'[0-9a-f]{40}')
_ID = re.compile(r'tpl-[0-9a-f]{20}')


def manifest_name(repo_id):
    """Use the declared source, never try to split a hyphenated filename."""
    if (not isinstance(repo_id, str) or not re.fullmatch(r'[\w.-]+/[\w.-]+', repo_id, re.ASCII)
            or not is_portable_path(repo_id)):
        raise ValueError('Expected a portable Dataset ID in the form owner/dataset.')
    return repo_id.replace('/', '-') + '-shards.json'


def validate_source(data, repo_id):
    manifest_name(repo_id)
    source = data.get('repo_id') if isinstance(data, dict) else None
    if not isinstance(source, str) or source.casefold() != repo_id.casefold():
        raise ValueError(f'Shard manifest source does not match {repo_id}.')
    if 'revision' in data and (not isinstance(data['revision'], str) or not _SHA.fullmatch(data['revision'])):
        raise ValueError('Expected the full asset revision in the shard manifest.')
    if 'folder' in data and not is_portable_path(data['folder']):
        raise ValueError('Invalid shard manifest folder.')
    return data


def _validate(data, repo_id):
    validate_source(data, repo_id)
    assignments = data.get('sequence_by_id')
    capacity = data.get('capacity')
    if (type(capacity) is not int or capacity < 1 or not isinstance(assignments, dict)
            or type(data.get('templates')) is not int or data['templates'] != len(assignments)
            or any(not isinstance(item, str) or not _ID.fullmatch(item) or type(seq) is not int or seq < 1
                   for item, seq in assignments.items())
            or len(set(assignments.values())) != len(assignments)):
        raise ValueError(f'Invalid shard assignments for {repo_id}.')
    return data


def shard_folder(data, item_id):
    sequence = data['sequence_by_id'].get(item_id)
    if sequence is None:
        return None
    return f"shards/{(sequence - 1) // data['capacity'] + 1}"


def load_local_manifest(directory, repo_id):
    path = checked_child(directory, manifest_name(repo_id))
    if not path.exists():
        return None
    return _validate(json.loads(path.read_bytes()), repo_id)


def local_manifests(directory):
    """A broken optional source must not hide a working library."""
    for file in sorted(Path(directory).glob('*-shards.json')):
        try:
            data = json.loads(checked_child(directory, file.name).read_bytes())
            source = data.get('repo_id') if isinstance(data, dict) else None
            if manifest_name(source).casefold() == file.name.casefold():
                yield _validate(data, source)
        except (OSError, ValueError):
            continue


def save_local_manifest(directory, data, revision=None, folder=None):
    data = dict(data)
    repo_id = data.get('repo_id')
    if revision is not None:
        data['revision'] = revision
    if folder not in (None, '', '.'):
        data['folder'] = folder
    _validate(data, repo_id)
    path = checked_child(directory, manifest_name(repo_id))
    if path.exists():
        # a-b/c and a/b-c both map to a-b-c-shards.json.
        validate_source(json.loads(path.read_bytes()), repo_id)
    raw = (json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    if not path.is_file() or path.read_bytes() != raw:
        with TemporaryDirectory(dir=directory) as tmp:
            staged = Path(tmp) / path.name
            staged.write_bytes(raw)
            staged.replace(path)
    return path


def fetch_manifest(repo_id, revision, folder='.', *, api=None):
    """Read one pinned inventory. Older flat repositories have no manifest."""
    from huggingface_hub import HfApi, hf_hub_download
    from huggingface_hub.errors import HfHubHTTPError

    name = manifest_name(repo_id)
    if not isinstance(revision, str) or not _SHA.fullmatch(revision):
        raise ValueError('Use a full commit SHA to fetch shard assignments.')
    if folder not in ('.', '') and not is_portable_path(folder):
        raise ValueError('Invalid Dataset folder.')
    api = api or HfApi(endpoint='https://huggingface.co')
    paths = [str(PurePosixPath(folder) / n) for n in (name, 'shards.json')]
    try:
        available = {e.path for e in api.get_paths_info(repo_id, paths=paths, repo_type='dataset', revision=revision)}
        selected = next((p for p in paths if p in available), None)
        if selected is None:
            return None
        file = hf_hub_download(repo_id, filename=selected, revision=revision, repo_type='dataset',
                               token=getattr(api, 'token', None), endpoint='https://huggingface.co')
    except HfHubHTTPError as error:
        status = getattr(error.response, 'status_code', 'unknown')
        raise ValueError(f'Cannot read the shard manifest at {repo_id}@{revision} (HTTP {status}).') from error
    data = json.loads(Path(file).read_bytes())
    if not isinstance(data, dict):
        raise ValueError(f'Invalid shard manifest at {selected}.')
    if selected == paths[1]:
        data.setdefault('repo_id', repo_id)
    data.setdefault('revision', revision)
    if 'folder' in data and data['folder'] != folder:
        raise ValueError(f'Unexpected source folder in {selected}.')
    if folder not in ('', '.'):
        data['folder'] = folder
    return _validate(data, repo_id)


def strip_item_sources(directory):
    """Normalize a staged legacy pair without mutating hard-linked workspace files."""
    catalog = checked_child(directory, 'catalog.json')
    index = checked_child(directory, 'search-index.sqlite3')
    original = catalog.read_bytes()
    obj = json.loads(original)
    if 'designx_item_sources' not in obj['_meta']:
        return False
    del obj['_meta']['designx_item_sources']
    raw = (json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n').encode()
    with TemporaryDirectory(dir=directory) as tmp:
        copy = Path(tmp) / index.name
        shutil.copyfile(index, copy)
        with closing(sqlite3.connect(copy)) as db, db:
            changed = db.execute("UPDATE header SET value=? WHERE key='catalog_sha256' AND value=?",
                                 (hashlib.sha256(raw).hexdigest(), hashlib.sha256(original).hexdigest()))
            if changed.rowcount != 1:
                raise ValueError('Search index does not match the original catalog.')
        staged = Path(tmp) / catalog.name
        staged.write_bytes(raw)
        copy.replace(index)
        staged.replace(catalog)
    return True

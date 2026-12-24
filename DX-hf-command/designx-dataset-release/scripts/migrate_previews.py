"""Stage the official Dataset's legacy covers as numbered per-page previews."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'commands'))

from clone.clone_records import DEFAULT_SOURCE, HUB
from iteration import read_object, require
from preview_paths import preview_path, row_preview_names, save_preview, validate_preview
from push.package_files import BROWSE, COLUMNS, browse_rows, read_manifest, select_manifest, validate_bundle
from push.push_package import local_hashes, remote_entries, same_blob
from push.shards import LEGACY_MANIFEST, validate_manifest
from push.stage_workspace import write_browse
from shard_sources import manifest_name
from templates import TEMPLATE_ID, matches


def inventory(api, revision, folder):
    return {entry.path: entry for entry in api.list_repo_tree(
        DEFAULT_SOURCE, path_in_repo=folder, recursive=True, repo_type='dataset', revision=revision)}


def fetch(revision, name):
    from huggingface_hub import hf_hub_download
    return Path(hf_hub_download(DEFAULT_SOURCE, filename=name, revision=revision, repo_type='dataset',
                                endpoint=HUB, token=False))


def stage_template(target, revision, row, old_entry):
    item = row['id']
    first = target / preview_path(item, 1)
    first.parent.mkdir(parents=True)
    if row['pages'] == 1:
        shutil.copyfile(fetch(revision, row['preview']), first)
        require(same_blob(old_entry, local_hashes(first)), f'{item}: old preview hash mismatch.')
    else:
        bundle = fetch(revision, row['download'])
        validate_bundle(bundle, row)
        prefix = row['source_path']
        with ZipFile(bundle) as archive:
            metadata = read_object(archive.read(f'{prefix}/metadata.json').decode('utf-8'))
            for page, name in enumerate(metadata['reference_assets'], 1):
                with archive.open(f'{prefix}/assets/{name}') as image:
                    save_preview(image, target / preview_path(item, page))
    row['preview'] = preview_path(item, 1)
    for name in row_preview_names(row):
        validate_preview(target / name)


def stage(api, revision, target):
    index = fetch(revision, BROWSE[0])
    published = remote_entries(api, DEFAULT_SOURCE, revision, '.',
                               (BROWSE[0], manifest_name(DEFAULT_SOURCE), LEGACY_MANIFEST))
    source = select_manifest(published, DEFAULT_SOURCE)
    require(BROWSE[0] in published and same_blob(published[BROWSE[0]], local_hashes(index)),
            'Browse inventory hash differs from the pinned revision.')
    rows = json.loads(index.read_bytes())
    require(isinstance(rows, list) and (rows or source), 'Expected the official browse inventory.')
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == set(COLUMNS), 'Unexpected browse columns.')
        item = row['id']
        require(matches(item, TEMPLATE_ID) and item not in seen, 'Invalid or duplicate template ID.')
        seen.add(item)
        require(type(row['pages']) is int and row['pages'] > 0
                and matches(row['source_path'], rf'items/[a-z0-9]+(?:-[a-z0-9]+)*/{item}'),
                f'{item}: invalid page count or source path.')
        if not source:
            require(row['download'] == f'bundles/{item}.zip',
                    f'{item}: expected an unsharded bundle path without a shard manifest.')
    if source:
        # Sequential shards already use numbered previews and have no root previews/ directory.
        manifest = fetch(revision, source)
        require(same_blob(published[source], local_hashes(manifest)),
                'Shard manifest hash differs from the pinned revision.')
        validate_manifest(read_manifest(manifest, source, DEFAULT_SOURCE), rows)
        return [], []
    entries = inventory(api, revision, 'previews')
    pending, obsolete = [], []
    for row in rows:
        item = row['id']
        for name in row_preview_names(row):
            require(name in entries and getattr(entries[name], 'blob_id', None), f'Missing preview: {name}.')
        if row['preview'] == preview_path(item, 1):
            continue
        require(f'previews/{item}' not in entries, f'{item}: preview destination already exists.')
        pending.append(row)
        obsolete.append(row['preview'])
    if not pending:
        return [], []

    with ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [pool.submit(stage_template, target, revision, row, entries[row['preview']]) for row in pending]
        for job in jobs:
            job.result()
    write_browse(target, rows)
    require(browse_rows(target) == rows, 'Staged browse indexes differ from expected rows.')
    return [*BROWSE, *(name for row in pending for name in row_preview_names(row))], obsolete


def publish(api, revision, target, names, obsolete):
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete

    hashes = {name: local_hashes(target / name) for name in names}
    operations = [CommitOperationAdd(path_in_repo=name, path_or_fileobj=target / name) for name in names]
    operations.extend(CommitOperationDelete(path_in_repo=name, is_folder=False) for name in obsolete)
    commit = api.create_commit(repo_id=DEFAULT_SOURCE, repo_type='dataset', revision='main',
                               parent_commit=revision, operations=operations,
                               commit_message='Organize DesignX previews by template and reference page')
    require(matches(commit.oid, '[0-9a-f]{40}'), 'Missing migration commit SHA.')
    verified = inventory(api, commit.oid, 'previews') | inventory(api, commit.oid, 'browse')
    require(not set(obsolete).intersection(verified)
            and all(name in verified and same_blob(verified[name], digest) for name, digest in hashes.items()),
            f'Preview migration verification failed at {DEFAULT_SOURCE}@{commit.oid}.')
    return commit.oid


def migrate(revision, output, *, do_publish=False):
    from huggingface_hub import HfApi

    require(matches(revision, '[0-9a-f]{40}'), 'Supply a full lowercase commit SHA with --revision.')
    api = HfApi(endpoint=HUB, token=do_publish)
    if do_publish:
        api.auth_check(DEFAULT_SOURCE, repo_type='dataset', write=True)
        require(api.dataset_info(DEFAULT_SOURCE, revision='main', expand=['sha']).sha == revision,
                'Official main has moved. Inspect the new revision before publishing.')
    result = {'repo_id': DEFAULT_SOURCE, 'revision': revision, 'status': 'up-to-date'}
    with TemporaryDirectory(prefix='designx-previews-') as tmp:
        target = Path(tmp)
        names, obsolete = stage(api, revision, target)
        if not obsolete:
            return result
        output = Path(output).expanduser().absolute()
        if output.exists() and any(output.iterdir()):
            require(all((output / name).is_file() and local_hashes(output / name) == local_hashes(target / name)
                        for name in names), 'Output differs from this migration. Choose an empty directory.')
        else:
            shutil.copytree(target, output, dirs_exist_ok=True)
        result.update(status='staged', output=str(output), templates=len(obsolete), previews=len(names) - len(BROWSE))
        if do_publish:
            result.update(status='published', revision=publish(api, revision, target, names, obsolete))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True, help=f'Pinned {DEFAULT_SOURCE} commit SHA')
    parser.add_argument('--output', type=Path, required=True, help='Local staging directory')
    parser.add_argument('--publish', action='store_true', help='Replace migrated flat covers on official main')
    args = parser.parse_args()
    try:
        print(json.dumps(migrate(args.revision, args.output, do_publish=args.publish)))
    except (OSError, ValueError, ImportError, BadZipFile) as error:
        raise SystemExit(f'Error: {error}') from error

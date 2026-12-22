"""Stage or check an official sequential DesignX release locally, without publishing it."""
import argparse
from contextlib import closing
import filecmp
from itertools import zip_longest
import json
from pathlib import Path
import re
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'commands'))

from clone.clone_records import DEFAULT_SOURCE, OFFICIAL_RECORDS, validate_catalog_index
from iteration import read_object, require
from portable_files import sqlite_read_uri
from pull.catalog_merge import copy_index, read_snapshot
from push.package_files import BROWSE, staged_file, validate_package
from push.push_package import browse_rows
from push.shards import MANIFEST, prefix, validate_manifest
from push.stage_workspace import stage_templates, write_json


def inventory(directory):
    metadata = read_object(staged_file(directory, MANIFEST).read_text(encoding='utf-8'))
    rows = browse_rows(staged_file(directory, BROWSE[0]))
    validate_manifest(metadata, rows.values())
    return metadata, rows


def same_index(left, right):
    """Compare headers and exact document strings independently of SQLite page layout."""
    with closing(sqlite3.connect(sqlite_read_uri(left, immutable=True), uri=True)) as old, \
            closing(sqlite3.connect(sqlite_read_uri(right, immutable=True), uri=True)) as new:
        if dict(old.execute('SELECT key, value FROM header')) != dict(new.execute('SELECT key, value FROM header')):
            return False
        query = 'SELECT path, document FROM templates ORDER BY path'
        return all(a == b for a, b in zip_longest(old.execute(query), new.execute(query)))


def reuse_indexes(previous, target, prior):
    # Writers may encode identical tables differently. Avoid uploading those changes.
    for folder in ('', *(group['path'] for group in prior['shards'])):
        current = target / folder
        if not current.is_dir():
            continue
        old = staged_file(previous, folder + BROWSE[0], optional=True)
        parquet = staged_file(previous, folder + BROWSE[2], optional=True)
        if old and parquet and filecmp.cmp(old, current / BROWSE[0], shallow=False):
            shutil.copyfile(parquet, current / BROWSE[2])
        db = staged_file(previous, folder + 'search-index.sqlite3', optional=True)
        index = current / 'search-index.sqlite3'
        if db and not filecmp.cmp(db, index, shallow=False) and same_index(db, index):
            shutil.copyfile(db, index)


def stage(workspace, target, previous=None, *, retire=(), refresh=()):
    """Build all indexes, carrying forward existing rows without copying hosted assets."""
    prior, existing = inventory(previous) if previous else (None, {})
    for name in OFFICIAL_RECORDS:
        staged_file(workspace, name)
    validate_catalog_index(workspace)
    catalog = read_snapshot(workspace)
    require(existing.keys() - catalog.items.keys() == set(retire),
            'The missing previous IDs must match the explicitly retired IDs.')
    require(set(refresh) <= (existing.keys() & catalog.items.keys()),
            'Refresh requires an existing, active template ID.')

    # A later commit will supply real asset revisions. Do not carry stale pins forward.
    catalog.catalog['_meta'].pop('designx_item_sources', None)
    write_json(target / 'catalog.json', catalog.catalog)
    copy_index(target, catalog, catalog.items)
    stage_templates(workspace, target, catalog, catalog.items, existing, prior, refresh=set(refresh))
    del catalog
    if prior:
        reuse_indexes(previous, target, prior)
    return validate_package(target, existing_rows=existing.values(), previous_manifest=prior, official=True)


def bind(directory, target, revision):
    """Prepare the root files after verifying the published shard commit."""
    require(re.fullmatch('[0-9a-f]{40}', revision), 'Use the full verified shard commit SHA.')
    names = validate_package(directory, official=True, indexes_only=True)
    for name in names:
        if name in (*BROWSE, MANIFEST, 'README.md'):
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(directory / name, target / name)
    metadata, _ = inventory(target)
    catalog = read_snapshot(directory)
    catalog.catalog['_meta']['designx_item_sources'] = {
        item: {'repo_id': DEFAULT_SOURCE, 'revision': revision, 'path': prefix(seq) + 'catalog.json'}
        for item, seq in metadata['sequence_by_id'].items()
    }
    write_json(target / 'catalog.json', catalog.catalog)
    copy_index(target, catalog, catalog.items)
    validate_catalog_index(target)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    build = commands.add_parser('stage', help='Build the official shard files and draft root indexes')
    build.add_argument('--workspace', type=Path, required=True, help='Complete merged catalog and local changes')
    source = build.add_mutually_exclusive_group(required=True)
    source.add_argument('--previous', type=Path, help='Pinned release containing shards.json and browse/templates.json')
    source.add_argument('--initial', action='store_true', help='Start an entirely new inventory at sequence 1')
    build.add_argument('--retire', action='append', default=[], metavar='ID', help='Confirm a removal, repeat per ID')
    build.add_argument('--refresh', action='append', default=[], metavar='ID', help='Repack an existing template')
    root = commands.add_parser('bind', help='Write root files pinned to a verified shard commit')
    root.add_argument('--assets-revision', required=True)
    check = commands.add_parser('check', help='Validate a complete release or only its indexes')
    check.add_argument('--indexes-only', action='store_true', help='Skip ZIP and WebP validation')
    for command in (check, root):
        command.add_argument('--directory', type=Path, required=True)
    for command in (build, root):
        command.add_argument('--output', type=Path, required=True, help='New staging folder')

    args = parser.parse_args()
    if args.action == 'check':
        validate_package(args.directory, official=True, indexes_only=args.indexes_only)
        directory = args.directory
        status = 'indexes-verified' if args.indexes_only else 'verified'
    else:
        directory, status = args.output, 'staged' if args.action == 'stage' else 'bound'
        require(not directory.exists() and not directory.is_symlink(), 'Choose a new staging folder.')
        directory.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory.parent) as scratch:
            target = Path(scratch) / 'package'
            target.mkdir()
            if args.action == 'stage':
                stage(args.workspace, target, args.previous, retire=args.retire, refresh=args.refresh)
            else:
                bind(args.directory, target, args.assets_revision)
            target.rename(directory)
    data, _ = inventory(directory)
    print(json.dumps({'status': status, 'directory': str(directory), 'templates': data['templates'],
                      'shards': len(data['shards']), 'pages': sum(g['pages'] for g in data['shards'])}))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, ImportError) as error:
        raise SystemExit(f'Error: {error}') from error

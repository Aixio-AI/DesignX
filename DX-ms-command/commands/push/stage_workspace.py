"""Build a personal upload package from an archived DesignX workspace."""
import gzip
import json
import re
import shutil
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from iteration import read_object, require
from portable_files import is_portable_path, portable_path_key
from preview_paths import preview_path, save_preview
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from pull.pull_records import local_copy
from templates import TEMPLATE_ID

from .package_files import (BROWSE, COLUMNS, FACETS, author_add, require_pyarrow,
                            staged_file, stream_hash, validate_identity)


def orientations(geometry):
    values = {entry['orientation'] for entry in geometry}
    return next(iter(values)) if len(values) == 1 else 'mixed'


def matches_browse(previous, route, path, document):
    geometry = document.get('image_geometry')
    keywords = document.get('content_keywords', previous['keywords'])
    return (previous['source_path'] == path and tuple(previous[key] for key in FACETS) == route
            and list(dict.fromkeys(keywords)) == previous['keywords']
            and (not geometry or (previous['pages'] == len(geometry)
                                  and previous['orientation'] == orientations(geometry))))


def write_bundle(workspace, target, item, members):
    bundle_name = f'bundles/{item}.zip'
    bundle = target / bundle_name
    with ZipFile(bundle, 'w') as archive:
        for name in members:
            entry = ZipInfo(name)
            entry.compress_type = ZIP_DEFLATED
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            with staged_file(workspace, name).open('rb') as source, archive.open(entry, 'w', force_zip64=True) as out:
                shutil.copyfileobj(source, out)
    with bundle.open('rb') as source:
        digest = stream_hash(source)
    return {'download': bundle_name, 'bytes': bundle.stat().st_size, 'sha256': digest}


def template_row(workspace, target, item, route, path, document, *, previous=None, authored=False):
    if previous is not None and not matches_browse(previous, route, path, document):
        previous = None
    migrate = previous is not None and previous['preview'] == f'previews/{item}.webp'
    if previous is not None and not (authored or migrate):
        return previous
    require(re.fullmatch(r'items/[a-z0-9]+(?:-[a-z0-9]+)*/' + TEMPLATE_ID, path),
            f'Invalid template archive path: {path}')
    metadata_name = f'{path}/metadata.json'
    metadata_file = staged_file(workspace, metadata_name, optional=True)
    if metadata_file is None and previous is not None:
        return previous
    require(metadata_file is not None, f'{item}: archive required for publication at {path}.')
    metadata = read_object(metadata_file.read_text(encoding='utf-8'))
    refs = metadata.get('reference_assets')
    require(isinstance(refs, list) and refs and all(is_portable_path(name) for name in refs)
            and len(set(map(portable_path_key, refs))) == len(refs), f'{item}: invalid reference_assets in metadata.json.')
    assets = [f'{path}/assets/{name}' for name in refs]
    sources = [staged_file(workspace, name, optional=migrate) for name in assets]
    members = [f'{path}/SKILL.en.md', metadata_name, *assets]
    if metadata.get('rendering_method') == 'python':
        members.extend([f'{path}/scripts/reference_plot.py', f'{path}/references/example_data.json'])
    if migrate:
        # A partial legacy cache can migrate its previews without replacing the original ZIP.
        if None in sources:
            return previous
        if any(staged_file(workspace, name, optional=True) is None for name in members):
            authored = False
        require(len(refs) == previous['pages'], f'{item}: inconsistent page count for preview migration.')
        hashes = []
        for source in sources:
            with source.open('rb') as stream:
                hashes.append(stream_hash(stream))
        validate_identity(item, metadata, hashes)

    # A browse row does not include the instructions, description or optional plotting files.
    # Rebuild local author archives deterministically, even without a new log event.
    bundle = None
    if previous is None or authored:
        bundle = write_bundle(workspace, target, item, members)
        if previous is not None and bundle['sha256'] == previous['sha256'] and bundle['bytes'] == previous['bytes']:
            (target / bundle['download']).unlink()
            if not migrate:
                return previous
            bundle = None

    preview_name = preview_path(item, 1)
    (target / preview_name).parent.mkdir()
    geometry = []
    for page, source in enumerate(sources, 1):
        orientation = save_preview(source, target / preview_path(item, page))
        geometry.append({'orientation': orientation})
    if bundle is None:
        return {**previous, 'preview': preview_name}
    return {
        'id': item, 'title': route[4], **dict(zip(FACETS, route)),
        'orientation': orientations(metadata.get('image_geometry') or geometry),
        'keywords': list(dict.fromkeys(document.get('content_keywords', metadata.get('content_keywords', [])))),
        'preview': preview_name, 'download': bundle['download'], 'bytes': bundle['bytes'],
        'pages': len(refs), 'sha256': bundle['sha256'], 'source_path': path,
    }


def write_browse(target, rows):
    pa, pq = require_pyarrow()
    rows.sort(key=lambda row: (row['type'], row['title'], row['id']))
    (target / 'browse').mkdir()
    raw = (json.dumps(rows, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    (target / BROWSE[0]).write_bytes(raw)
    (target / BROWSE[1]).write_bytes(gzip.compress(raw, mtime=0))
    types = {'keywords': pa.list_(pa.string()), 'bytes': pa.int64(), 'pages': pa.int32()}
    schema = pa.schema(pa.field(key, types.get(key, pa.string()), nullable=False) for key in COLUMNS)
    table = pa.Table.from_pylist(rows, schema=schema)
    pq.write_table(table, target / BROWSE[2], compression='zstd')


def stage_workspace(workspace, target, existing_rows):
    """Snapshot the three records and package new and changed author templates."""
    require_pyarrow()
    local_copy(workspace, target)
    catalog = read_snapshot(target)
    _, operations = read_log(target)
    latest = {operation['item_id']: operation for operation in operations}
    existing = {row['id']: row for row in existing_rows}
    author_adds = {item for item, operation in latest.items() if author_add(operation)}
    for item in sorted(author_adds):
        require(item in catalog.items and latest[item]['path'] == catalog.items[item][1],
                f'{item}: catalog path differs from the latest add operation.')
    for item in existing.keys() - catalog.items.keys():
        operation = latest.get(item, {})
        require(operation.get('op') == 'delete' and operation.get('path', existing[item]['source_path'])
                == existing[item]['source_path'], f'{item}: previously hosted template is missing from the local catalog.')

    for directory in ('bundles', 'previews'):
        (target / directory).mkdir()
    rows = []
    for item, (route, path, document) in catalog.items.items():
        previous = existing.get(item)
        if previous is None and item not in author_adds:
            continue
        if item in author_adds and 'event_id' in latest[item] and 'published_at' not in latest[item]:
            previous = None
        rows.append(template_row(workspace, target, item, route, path, document,
                                 previous=previous, authored=item in author_adds))

    write_browse(target, rows)
    if rows and not existing:
        (target / 'README.md').write_text(
            '---\nconfigs:\n  - config_name: default\n    data_files:\n      - split: train\n'
            '        path: browse/templates.parquet\n---\n\n# DesignX templates\n', encoding='utf-8', newline='\n',
        )

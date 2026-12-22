"""Build a personal upload package from an archived DesignX workspace."""
import gzip
import json
import re
import shutil
import stat
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from iteration import read_object, require
from portable_files import is_portable_path, portable_path_key
from preview_paths import preview_path, save_preview
from pull.catalog_merge import catalog_tree, copy_index, read_snapshot
from pull.log_merge import read_log
from pull.pull_records import local_copy
from templates import TEMPLATE_ID

from .package_files import BROWSE, COLUMNS, FACETS, author_add, shard_rows, staged_file, stream_hash, validate_identity
from .shards import MANIFEST, allocate, build_manifest, prefix, validate_manifest


def orientations(geometry):
    values = {entry['orientation'] for entry in geometry}
    return next(iter(values)) if len(values) == 1 else 'mixed'


def template_row(workspace, target, item, route, path, document, *, legacy=None):
    require(re.fullmatch(r'items/[a-z0-9]+(?:-[a-z0-9]+)*/' + TEMPLATE_ID, path),
            f'Invalid template archive path: {path}')
    metadata_name = f'{path}/metadata.json'
    metadata_file = staged_file(workspace, metadata_name, optional=True)
    if metadata_file is None and legacy is not None:
        return legacy
    require(metadata_file is not None, f'{item}: archive required for publication at {path}.')
    metadata = read_object(metadata_file.read_text(encoding='utf-8'))
    refs = metadata.get('reference_assets')
    require(isinstance(refs, list) and refs and all(is_portable_path(name) for name in refs)
            and len(set(map(portable_path_key, refs))) == len(refs), f'{item}: invalid reference_assets in metadata.json.')
    assets = [f'{path}/assets/{name}' for name in refs]
    sources = [staged_file(workspace, name, optional=legacy is not None) for name in assets]
    if legacy is not None:
        # A partial cache must not replace the published row or its original ZIP.
        if None in sources:
            return legacy
        require(len(refs) == legacy['pages'], f'{item}: inconsistent page count for preview migration.')
        hashes = []
        for source in sources:
            with source.open('rb') as stream:
                hashes.append(stream_hash(stream))
        validate_identity(item, metadata, hashes)

    preview_name = preview_path(item, 1)
    (target / preview_name).parent.mkdir(parents=True)
    geometry = []
    for page, source in enumerate(sources, 1):
        orientation = save_preview(source, target / preview_path(item, page))
        geometry.append({'orientation': orientation})
    if legacy is not None:
        return {**legacy, 'preview': preview_name}

    members = [f'{path}/SKILL.en.md', metadata_name]
    if metadata.get('rendering_method') == 'python':
        members.extend([f'{path}/scripts/reference_plot.py', f'{path}/references/example_data.json'])
    bundle_name = f'bundles/{item}.zip'
    bundle = target / bundle_name
    bundle.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(bundle, 'w') as archive:
        for name in (*members, *assets):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.compress_type = ZIP_DEFLATED if name in members else ZIP_STORED
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            original = staged_file(workspace, name)
            entry.file_size = original.stat().st_size
            with original.open('rb') as source, archive.open(entry, 'w') as out:
                shutil.copyfileobj(source, out)
    with bundle.open('rb') as source:
        digest = stream_hash(source)
    return {
        'id': item, 'title': route[4], **dict(zip(FACETS, route)),
        'orientation': orientations(metadata.get('image_geometry') or geometry),
        'keywords': list(dict.fromkeys(document.get('content_keywords', metadata.get('content_keywords', [])))),
        'preview': preview_name, 'download': bundle_name, 'bytes': bundle.stat().st_size, 'pages': len(refs),
        'sha256': digest, 'source_path': path,
    }


def write_browse(target, rows):
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as error:
        raise ValueError('Install pyarrow to generate the DesignX browse indexes.') from error

    rows.sort(key=lambda row: (row['type'], row['title'], row['id']))
    (target / 'browse').mkdir()
    raw = (json.dumps(rows, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8')
    (target / BROWSE[0]).write_bytes(raw)
    (target / BROWSE[1]).write_bytes(gzip.compress(raw, mtime=0))
    types = {'keywords': pa.list_(pa.string()), 'bytes': pa.int64(), 'pages': pa.int32()}
    schema = pa.schema(pa.field(key, types.get(key, pa.string()), nullable=False) for key in COLUMNS)
    table = pa.Table.from_pylist(rows, schema=schema)
    pq.write_table(table, target / BROWSE[2], compression='zstd')


def write_json(path, data):
    path.write_bytes((json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n').encode('utf-8'))


def write_shards(target, catalog, rows, sequences, previous):
    sequences = dict(sorted(sequences.items(), key=lambda pair: pair[1]))
    manifest = build_manifest(previous, sequences, rows)
    write_json(target / MANIFEST, manifest)
    metadata = dict(catalog.catalog['_meta'])
    # Shard catalogs already resolve locally. Only the root needs per-item source pins.
    metadata.pop('designx_item_sources', None)
    # Preserve the full catalog's branch and leaf order independently of the browse sort.
    by_folder = {}
    for item, record in catalog.items.items():
        if item in sequences:
            by_folder.setdefault(prefix(sequences[item]), {})[item] = record
    for folder, subset in shard_rows(rows, sequences).items():
        shard = target / folder
        shard.mkdir(parents=True, exist_ok=True)
        write_browse(shard, subset)
        items = by_folder[folder]
        write_json(shard / 'catalog.json', catalog_tree(metadata, items))
        copy_index(shard, catalog, items)


def stage_workspace(workspace, target, existing_rows, *, previous_manifest=None, sharded=None):
    """Snapshot the three records and package new and changed author templates."""
    local_copy(workspace, target)
    catalog = read_snapshot(target)
    _, operations = read_log(target)
    latest = {operation['item_id']: operation for operation in operations}
    existing = {row['id']: row for row in existing_rows}
    author_adds = [op['item_id'] for op in operations if latest[op['item_id']] is op and author_add(op)]
    for item in author_adds:
        require(item in catalog.items and latest[item]['path'] == catalog.items[item][1],
                f'{item}: catalog path differs from the latest add operation.')
    for item in existing.keys() - catalog.items.keys():
        operation = latest.get(item, {})
        require(operation.get('op') == 'delete' and operation.get('path', existing[item]['source_path'])
                == existing[item]['source_path'], f'{item}: previously hosted template is missing from the local catalog.')

    # Assign in operation order, independent of sorting in the browse view or catalog.
    hosted = [item for item in existing if item in catalog.items]
    hosted.extend(author_adds)
    # A new event for an existing ID can change just the instructions inside the ZIP.
    refresh = {item for item in author_adds if item in existing and 'event_id' in latest[item]
               and 'published_at' not in latest[item]}
    if sharded is None:
        sharded = previous_manifest is not None or not existing
    stage_templates(workspace, target, catalog, hosted, existing, previous_manifest, sharded=sharded, refresh=refresh)


def stage_templates(workspace, target, catalog, hosted, existing, previous_manifest, *, sharded=True, refresh=()):
    """Package a hosted inventory. An author can also carry inherited, unhosted catalog items."""
    if previous_manifest is not None:
        require(sharded, 'Cannot remove the existing shard manifest.')
        validate_manifest(previous_manifest, existing.values())
    elif existing:
        require(not sharded and all(row['download'] == f'bundles/{item}.zip' for item, row in existing.items()),
                'Cannot infer stable template sequences without shards.json.')
    hosted = dict.fromkeys(hosted)
    sequences = allocate(previous_manifest, hosted) if sharded else {}
    rows = []
    for item in hosted:
        route, path, document = catalog.items[item]
        previous = existing.get(item)
        if previous is not None and item not in refresh:
            geometry = document.get('image_geometry')
            keywords = document.get('content_keywords', previous['keywords'])
            if (previous['source_path'] == path and tuple(previous[key] for key in FACETS) == route
                    and list(dict.fromkeys(keywords)) == previous['keywords']
                    and (not geometry or (previous['pages'] == len(geometry)
                                          and previous['orientation'] == orientations(geometry)))):
                if previous['preview'] == f'previews/{item}.webp':
                    previous = template_row(workspace, target, item, route, path, document, legacy=previous)
                rows.append(previous)
                continue
        folder = prefix(sequences[item]) if sharded else ''
        row = template_row(workspace, target / folder, item, route, path, document)
        for key in ('download', 'preview'):
            row[key] = folder + row[key]
        rows.append(row)

    write_browse(target, rows)
    if sharded:
        write_shards(target, catalog, rows, sequences, previous_manifest)
    if rows and not existing:
        (target / 'README.md').write_text(
            '---\nconfigs:\n  - config_name: default\n    data_files:\n      - split: train\n'
            '        path: browse/templates.parquet\n---\n\n# DesignX templates\n', encoding='utf-8', newline='\n',
        )

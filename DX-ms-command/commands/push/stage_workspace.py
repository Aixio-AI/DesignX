"""Build a personal upload package from an archived DesignX workspace."""
import gzip
import json
import re
import shutil
import stat
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from iteration import read_object, require
from portable_files import is_portable_path, portable_path_key
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from pull.pull_records import local_copy
from templates import TEMPLATE_ID

from .package_files import BROWSE, COLUMNS, FACETS, staged_file, stream_hash


def orientations(geometry):
    values = {entry['orientation'] for entry in geometry}
    return next(iter(values)) if len(values) == 1 else 'mixed'


def save_preview(image_path, preview):
    try:
        from PIL import Image, ImageOps
    except ImportError as error:
        raise ValueError('Install Pillow to generate DesignX WebP previews.') from error

    with Image.open(image_path) as image:
        display = ImageOps.exif_transpose(image)
        mode = 'RGBA' if 'A' in display.getbands() or 'transparency' in display.info else 'RGB'
        display = display.convert(mode)
        display.thumbnail((560, 420), Image.Resampling.LANCZOS)
        display.save(preview, format='WEBP', quality=85)


def template_row(workspace, target, item, route, path, document):
    require(re.fullmatch(r'items/[a-z0-9]+(?:-[a-z0-9]+)*/' + TEMPLATE_ID, path),
            f'Invalid template archive path: {path}')
    metadata_name = f'{path}/metadata.json'
    metadata_file = staged_file(workspace, metadata_name, optional=True)
    require(metadata_file is not None, f'{item}: archive required for publication at {path}.')
    metadata = read_object(metadata_file.read_text(encoding='utf-8'))
    refs = metadata.get('reference_assets')
    require(isinstance(refs, list) and refs and all(is_portable_path(name) for name in refs)
            and len(set(map(portable_path_key, refs))) == len(refs), f'{item}: invalid reference_assets in metadata.json.')
    assets = [f'{path}/assets/{name}' for name in refs]
    members = [f'{path}/SKILL.en.md', metadata_name, *assets]
    if metadata.get('rendering_method') == 'python':
        members.extend([f'{path}/scripts/reference_plot.py', f'{path}/references/example_data.json'])
    bundle_name = f'bundles/{item}.zip'
    preview_name = f'previews/{item}.webp'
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
    first = staged_file(workspace, assets[0])
    save_preview(first, target / preview_name)
    geometry = metadata.get('image_geometry')
    if not geometry:
        from PIL import Image, ImageOps

        geometry = []
        for asset in assets:
            with Image.open(staged_file(workspace, asset)) as original:
                width, height = ImageOps.exif_transpose(original).size
            orientation = 'square' if width == height else 'landscape' if width > height else 'portrait'
            geometry.append({'orientation': orientation})
    return {
        'id': item, 'title': route[4], **dict(zip(FACETS, route)),
        'orientation': orientations(geometry),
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


def stage_workspace(workspace, target, existing_rows):
    """Snapshot the three records and package new and changed author templates."""
    local_copy(workspace, target)
    catalog = read_snapshot(target)
    _, operations = read_log(target)
    latest = {operation['item_id']: operation for operation in operations}
    existing = {row['id']: row for row in existing_rows}
    author_adds = {item for item, operation in latest.items() if operation['op'] == 'add'
                   and not any(key in operation for key in ('source', 'discussion_url', 'applied_commit'))}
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
        if previous is not None:
            geometry = document.get('image_geometry')
            keywords = document.get('content_keywords', previous['keywords'])
            if (previous['source_path'] == path and tuple(previous[key] for key in FACETS) == route
                    and list(dict.fromkeys(keywords)) == previous['keywords']
                    and (not geometry or (previous['pages'] == len(geometry)
                                          and previous['orientation'] == orientations(geometry)))):
                rows.append(previous)
                continue
        rows.append(template_row(workspace, target, item, route, path, document))

    write_browse(target, rows)
    if rows and not existing:
        (target / 'README.md').write_text(
            '---\nconfigs:\n  - config_name: default\n    data_files:\n      - split: train\n'
            '        path: browse/templates.parquet\n---\n\n# DesignX templates\n', encoding='utf-8', newline='\n',
        )

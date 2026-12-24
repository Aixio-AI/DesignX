"""Validate a staged DesignX Dataset package and enumerate its publishable paths."""
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile

from clone.clone_records import DEFAULT_SOURCE, OFFICIAL_RECORDS, RECORDS, validate, validate_catalog_index
from iteration import read_object, require
from portable_files import checked_child, is_portable_path, portable_path_key
from preview_paths import preview_path, row_preview_names, validate_preview
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from shard_sources import manifest_name, validate_source
from templates import asset_sha256, matches, TEMPLATE_ID
from .shards import LEGACY_MANIFEST, prefix, validate_manifest


BROWSE = ('browse/templates.json', 'browse/templates.json.gz', 'browse/templates.parquet')
FACETS = ('type', 'scenario', 'purpose', 'domain', 'subject', 'style', 'palette')
COLUMNS = ('id', 'title', *FACETS, 'orientation', 'keywords', 'preview', 'download',
           'bytes', 'pages', 'sha256', 'source_path')


def staged_file(directory, name, optional=False):
    """Use only real files below the package root, including for remote-only assets."""
    path = checked_child(directory, name)
    if optional and not path.exists():
        return None
    require(path.is_file(), f'Missing regular package file: {path}')
    return path


def stream_hash(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(block)
    return digest.hexdigest()


def require_pyarrow():
    """Load the publication-only dependency before starting any package work."""
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as error:
        raise ValueError('Publishing requires pyarrow. Run `python -m pip install pyarrow` '
                         'in the environment used for dx push.') from error
    return pa, pq


def browse_rows(directory):
    pa, pq = require_pyarrow()
    raw = (directory / BROWSE[0]).read_bytes()
    with gzip.open(directory / BROWSE[1], 'rb') as stream:
        require(stream.read(len(raw) + 1) == raw, 'Browse gzip differs from browse/templates.json.')
    rows = json.loads(raw)
    require(isinstance(rows, list), 'Expected an array in the browse index.')
    with pq.ParquetFile(directory / BROWSE[2]) as parquet:
        schema = parquet.schema_arrow
        require(tuple(schema.names) == COLUMNS, 'Unexpected browse Parquet columns or column order.')
        types = {'keywords': pa.list_(pa.string()), 'bytes': pa.int64(), 'pages': pa.int32()}
        require(all(schema.field(key).type == types.get(key, pa.string()) for key in COLUMNS),
                'Unexpected browse Parquet column types.')
        require(parquet.metadata.num_rows == len(rows), 'Browse JSON and Parquet row counts differ.')
        offset = 0
        for batch in parquet.iter_batches():
            require(batch.to_pylist() == rows[offset:offset + batch.num_rows], 'Browse Parquet rows differ from JSON.')
            offset += batch.num_rows
    return rows


def validate_identity(item, metadata, hashes):
    digest = asset_sha256(hashes)
    require(metadata.get('id') == item and metadata.get('sha256_schema', 'designx-assets-v1') == 'designx-assets-v1'
            and metadata.get('sha256') == digest and item == 'tpl-' + digest[:20],
            f'{item}: ordered reference images disagree with template identity.')


def validate_bundle(bundle, row):
    item = row['id']
    prefix = row['source_path'] + '/'
    with bundle.open('rb') as source:
        require(stream_hash(source) == row['sha256'] and bundle.stat().st_size == row['bytes'],
                f'{item}: ZIP size or SHA-256 differs from browse index.')
    with zipfile.ZipFile(bundle) as archive:
        files, directories, seen = set(), set(), set()
        for info in archive.infolist():
            name = info.orig_filename.removesuffix('/') if info.is_dir() else info.orig_filename
            require(is_portable_path(name) and portable_path_key(name) not in seen,
                    f'{item}: invalid or duplicate ZIP member {name!r}.')
            seen.add(portable_path_key(name))
            mode = stat.S_IFMT(info.external_attr >> 16)
            require(mode in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG),
                    f'{item}: ZIP member must be a regular file or directory: {name}.')
            (directories if info.is_dir() else files).add(name)

        metadata_name = prefix + 'metadata.json'
        skill_name = prefix + 'SKILL.en.md'
        require({metadata_name, skill_name} <= files, f'{item}: missing metadata.json or SKILL.en.md.')
        metadata = read_object(archive.read(metadata_name).decode('utf-8'))
        require(archive.read(skill_name).decode('utf-8').strip(), f'{item}: empty SKILL.en.md.')
        refs = metadata.get('reference_assets')
        require(isinstance(refs, list) and len(refs) == row['pages'] and all(is_portable_path(p) for p in refs)
                and len(set(map(portable_path_key, refs))) == len(refs), f'{item}: invalid reference_assets or page count.')
        for field in FACETS[:5]:
            if field in metadata:
                require(metadata[field] == row[field], f'{item}: metadata disagrees with the browse {field}.')
        for key, facet in (('visual_styles', 'style'), ('color_palettes', 'palette')):
            if key in metadata:
                labels = metadata[key]
                require(isinstance(labels, list) and labels and labels[0] == row[facet],
                        f'{item}: metadata disagrees with the browse {facet}.')
        if metadata.get('schema_version') == '1.2' or 'image_geometry' in metadata:
            geometry = metadata.get('image_geometry')
            require(isinstance(geometry, list) and all(isinstance(g, dict) for g in geometry)
                    and [g.get('asset') for g in geometry] == refs,
                    f'{item}: image_geometry does not follow reference_assets order.')
            orientations = set()
            for g in geometry:
                width, height = g.get('width'), g.get('height')
                require(type(width) is int and type(height) is int and width > 0 and height > 0,
                        f'{item}: invalid reference image dimensions.')
                orientation = 'square' if width == height else 'landscape' if width > height else 'portrait'
                require(g.get('orientation') == orientation, f'{item}: inconsistent reference image orientation.')
                orientations.add(orientation)
            orientation = orientations.pop() if len(orientations) == 1 else 'mixed'
            require(orientation == row['orientation'], f'{item}: browse orientation disagrees with image geometry.')
        members = [prefix + 'assets/' + ref for ref in refs]
        expected = {metadata_name, skill_name, *members}
        if metadata.get('rendering_method') == 'python':
            expected.update((prefix + 'scripts/reference_plot.py', prefix + 'references/example_data.json'))
        require(files == expected, f'{item}: ZIP members differ from the declared template package.')
        parents = {str(p) for name in files for p in PurePosixPath(name).parents}
        require(directories <= parents, f'{item}: unrelated directory in template ZIP.')
        hashes = []
        for name in members:
            with archive.open(name) as source:
                hashes.append(stream_hash(source))
        if metadata.get('rendering_method') == 'python':
            # Reading to EOF also verifies the CRC on these optional plot files.
            for name in sorted(expected - {metadata_name, skill_name, *members}):
                with archive.open(name) as source:
                    stream_hash(source)
        validate_identity(item, metadata, hashes)


def is_dataset_card(path):
    with path.open(encoding='utf-8') as stream:
        if stream.readline().strip() != '---':
            return False
        lines = []
        for line in stream:
            if line.strip() == '---':
                break
            lines.append(line)
        else:
            return False
    if not any(line.startswith('configs:') for line in lines):
        return False
    try:
        import yaml
    except ImportError as error:
        raise ValueError('Install PyYAML to validate the staged Dataset card.') from error
    try:
        meta = yaml.safe_load(''.join(lines))
    except yaml.YAMLError as error:
        raise ValueError('Malformed Dataset card frontmatter.') from error
    configs = meta.get('configs') if isinstance(meta, dict) else None
    require(isinstance(configs, list), 'Expected a configs list in the Dataset card.')
    for config in configs:
        if isinstance(config, dict):
            for file in config.get('data_files', []) or []:
                if isinstance(file, dict) and file.get('path') in (BROWSE[2], [BROWSE[2]]):
                    return True
    return False


def shard_rows(rows, sequences):
    """Group sorted root rows and make asset paths relative to each shard catalog."""
    grouped = {}
    for row in rows:
        folder = prefix(sequences[row['id']])
        grouped.setdefault(folder, []).append({
            **row, 'download': row['download'].removeprefix(folder), 'preview': row['preview'].removeprefix(folder),
        })
    return grouped


def author_add(operation):
    return operation['op'] == 'add' and not any(
        key in operation for key in ('source', 'discussion_url', 'applied_commit'))


def select_manifest(names, repo_id):
    """Read a legacy manifest only if no current manifest exists for the destination."""
    current = manifest_name(repo_id)
    require(not (current in names and LEGACY_MANIFEST in names),
            f'Conflicting shard manifests: {current} and {LEGACY_MANIFEST}.')
    if current in names:
        return current
    if LEGACY_MANIFEST in names:
        return LEGACY_MANIFEST
    return None


def read_manifest(path, name, repo_id=None):
    """Check both the declared owner and the filename, including hyphenated IDs."""
    data = read_object(path.read_text(encoding='utf-8'))
    if name == LEGACY_MANIFEST and 'repo_id' not in data:
        return {'repo_id': repo_id, **data} if repo_id else data
    repo_id = repo_id or data.get('repo_id')
    validate_source(data, repo_id)
    require(name in (LEGACY_MANIFEST, manifest_name(repo_id)), 'Shard manifest filename differs from its source.')
    return data


def validate_shard_indexes(directory, rows, sequences, catalog):
    names = []
    for folder, subset in shard_rows(rows, sequences).items():
        for name in (*OFFICIAL_RECORDS, *BROWSE):
            staged_file(directory, folder + name)
            names.append(folder + name)
        shard = directory / folder
        require(browse_rows(shard) == subset, f'{folder}browse indexes differ from the root inventory.')
        validate_catalog_index(shard)
        snapshot = read_snapshot(shard)
        require('designx_item_sources' not in snapshot.catalog['_meta'], 'Unexpected source pins in shard catalog.')
        expected = {row['id']: catalog.items[row['id']] for row in subset}
        require(snapshot.items == expected, f'{folder}catalog or search documents differ from the root.')
    return names


def validate_package(directory, *, existing_rows=(), previous_manifest=None, official=False, indexes_only=False,
                     repo_id=None, legacy_input=False):
    """Return only checked local files. Unchanged remote assets may be omitted from a staged update."""
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), 'Expected a regular staging directory.')
    names = [*(OFFICIAL_RECORDS if official else RECORDS), *BROWSE]
    for name in names:
        staged_file(directory, name)
    if official:
        require(not checked_child(directory, 'operations.json').exists(),
                'Exclude the author log operations.json from official releases.')
        validate_catalog_index(directory)
        operations = []
    else:
        validate(directory)
        _, operations = read_log(directory)
    catalog = read_snapshot(directory)
    if not legacy_input:
        require('designx_item_sources' not in catalog.catalog['_meta'],
                'Store shard sources in a separate repository manifest.')
    latest = {op['item_id']: op for op in operations}
    existing = {row['id']: row for row in existing_rows}
    rows = browse_rows(directory)
    if official:
        repo_id = DEFAULT_SOURCE
    candidates = [p.name for p in directory.iterdir() if p.name.endswith('-shards.json') or p.name == LEGACY_MANIFEST]
    require(len(candidates) <= 1, 'Expected a single destination shard manifest in the staged package.')
    manifest = candidates[0] if candidates else None
    require(manifest or (previous_manifest is None and not official), 'Missing repository shard manifest.')
    if manifest:
        data = read_manifest(staged_file(directory, manifest), manifest, repo_id)
        validate_manifest(data, rows, previous_manifest)
        sequences = data['sequence_by_id']
        if official:
            require(sequences.keys() == catalog.items.keys(), 'Official shard inventory must cover the entire catalog.')
        names.append(manifest)
    seen = set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == set(COLUMNS), 'Invalid browse row.')
        item = row['id']
        require(matches(item, TEMPLATE_ID) and item not in seen and item in catalog.items,
                f'Unknown or duplicate template in browse index: {item!r}.')
        seen.add(item)
        facets, path, document = catalog.items[item]
        require(path == row['source_path'] and re.fullmatch(r'items/[a-z0-9]+(?:-[a-z0-9]+)*/' + item, path),
                f'{item}: browse source_path differs from the catalog path.')
        require(tuple(row[key] for key in FACETS) == facets and row['title'] == row['subject'],
                f'{item}: browse labels differ from the catalog.')
        previous = existing.get(item)
        unchanged = previous == row
        legacy = f'previews/{item}.webp'
        if not manifest:
            require(row['download'] == f'bundles/{item}.zip' and
                    (row['preview'] == preview_path(item, 1) or (unchanged and row['preview'] == legacy)),
                    f'{item}: incorrect download or preview path.')
        require(type(row['bytes']) is int and row['bytes'] > 0 and type(row['pages']) is int and row['pages'] > 0
                and matches(row['sha256'], '[0-9a-f]{64}'), f'{item}: invalid size, page count or ZIP digest.')
        require(row['orientation'] in ('portrait', 'landscape', 'square', 'mixed')
                and isinstance(row['keywords'], list) and all(isinstance(k, str) for k in row['keywords']),
                f'{item}: invalid orientation or keywords.')
        if 'content_keywords' in document:
            require(row['keywords'] == list(dict.fromkeys(document['content_keywords'])),
                    f'{item}: browse keywords differ from the search index.')
        if manifest and document.get('image_geometry'):
            geometry = document['image_geometry']
            require(isinstance(geometry, list) and len(geometry) == row['pages']
                    and all(isinstance(page, dict) and 'orientation' in page for page in geometry),
                    f'{item}: browse page count or geometry differs from the search index.')
            orientations = {page['orientation'] for page in geometry}
            require(row['orientation'] == (orientations.pop() if len(orientations) == 1 else 'mixed'),
                    f'{item}: browse orientation differs from the search index.')
        if item in latest:
            require(latest[item]['op'] == 'add' and latest[item].get('path') == path,
                    f'{item}: browse entry differs from the latest operation.')
        if indexes_only:
            continue
        # A preview-only migration keeps the previous ZIP and its verified digest.
        migrated = previous == {**row, 'preview': legacy}
        bundle = staged_file(directory, row['download'], optional=unchanged or migrated)
        if bundle is not None:
            try:
                validate_bundle(bundle, row)
            except zipfile.BadZipFile as error:
                raise ValueError(f'{item}: invalid ZIP or member CRC.') from error
            names.append(row['download'])
        for name in row_preview_names(row, allow_shards=bool(manifest)):
            preview = staged_file(directory, name, optional=unchanged)
            if preview is not None:
                validate_preview(preview)
                names.append(name)
    for item, operation in latest.items():
        require(not author_add(operation) or item in seen, f'{item}: author addition missing from the browse index.')
    if manifest:
        require(rows == sorted(rows, key=lambda row: (row['type'], row['title'], row['id'])),
                'Expected browse rows sorted by type, title and ID.')
        names.extend(validate_shard_indexes(directory, rows, sequences, catalog))
    card = staged_file(directory, 'README.md', optional=True)
    if card is not None and is_dataset_card(card):
        names.append('README.md')
    return names

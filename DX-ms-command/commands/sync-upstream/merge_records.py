"""Integrate a pinned official catalog and index into a personal Dataset snapshot."""
from contextlib import closing
import filecmp
import hashlib
import shutil
import sqlite3

from clone.clone_records import DEFAULT_SOURCE, OFFICIAL_RECORDS, download_records, validate_catalog_index
from portable_files import sqlite_read_uri
from iteration import read_object
from pull.catalog_merge import merge_catalog, read_snapshot
from pull.pull_records import encoded, repo_url


def official_snapshot(revision, directory):
    """Download and validate the two public library records from one commit."""
    downloads, origin = download_records(repo_url(DEFAULT_SOURCE, revision))
    directory.mkdir(parents=True, exist_ok=True)
    for name in OFFICIAL_RECORDS:
        shutil.copyfile(downloads[name], directory / name)
    validate_catalog_index(directory)
    return origin


def same_public_records(left, right):
    return all(filecmp.cmp(left / name, right / name, shallow=False) for name in OFFICIAL_RECORDS)


def write_catalog(output, catalog):
    data = encoded(catalog)
    (output / 'catalog.json').write_bytes(data)
    with closing(sqlite3.connect(output / 'search-index.sqlite3')) as db:
        db.execute("UPDATE header SET value=? WHERE key='catalog_sha256'", (hashlib.sha256(data).hexdigest(),))
        db.commit()
    # An in-place SQLite update can retain its size and filesystem time tick.
    filecmp.clear_cache()


def template_ids(directory):
    uri = sqlite_read_uri(directory / 'search-index.sqlite3', immutable=True)
    with closing(sqlite3.connect(uri, uri=True)) as db:
        return {path.rsplit('/', 1)[-1] for (path,) in db.execute('SELECT path FROM templates')}


def same_source_file(source, origin):
    return (isinstance(source, dict) and str(source.get('repo_id', '')).casefold() == origin['repo_id'].casefold()
            and source.get('path') == origin['path'])


def pin_upstream_sources(base, personal, official, output, origin):
    """Point newly imported or revised official templates to their actual asset source."""
    active = template_ids(output)
    previous = template_ids(personal)
    added = active - previous
    if active == previous and same_public_records(base, official):
        return
    path = output / 'catalog.json'
    catalog = read_object(path.read_text(encoding='utf-8'))
    meta = catalog['_meta']
    overrides = meta.get('designx_item_sources', {})
    if not isinstance(overrides, dict):
        raise ValueError('Catalog metadata designx_item_sources must map template IDs to sources.')
    removed = overrides.keys() & (previous - active)
    if removed:
        overrides = {k: v for k, v in overrides.items() if k not in removed}
    previously_pinned = {item for item, value in overrides.items()
                         if same_source_file(value, origin) and value.get('revision') != origin['revision']}
    default = meta.get('designx_source')
    stale_default = default is None or (same_source_file(default, origin) and default != origin)
    if not (added or removed or previously_pinned or stale_default):
        return

    upstream_meta = read_object((official / 'catalog.json').read_text(encoding='utf-8'))['_meta']
    source = upstream_meta.get('designx_source') or origin
    if same_source_file(source, origin):
        source = origin
    upstream_pins = upstream_meta.get('designx_item_sources', {})
    if not isinstance(upstream_pins, dict):
        raise ValueError('Invalid upstream template source overrides.')
    # A restored ID can have a different archive path, even with exactly the same images.
    changes = {}
    for item in sorted(added):
        current = upstream_pins.get(item, source)
        if overrides.get(item, default) != current:
            changes[item] = current

    # Respect explicit source overrides in the new official catalog. Advance a
    # fork's stale official pin only for a changed template that takes the new
    # official version (taxonomy, path and indexed document) in the merge.
    if previously_pinned or (stale_default and default != source):
        old = read_snapshot(base).items
        latest = read_snapshot(official).items
        merged = read_snapshot(output).items
        candidates = previously_pinned
        if stale_default and default != source:
            candidates.update(old.keys() - overrides.keys())
        candidates.difference_update(upstream_pins)
        for item in sorted(candidates & old.keys() & latest.keys()):
            if old[item] != latest[item] and merged.get(item) == latest[item]:
                changes[item] = source
    if removed or changes:
        if overrides or changes:
            meta['designx_item_sources'] = {**overrides, **changes}
        else:
            meta.pop('designx_item_sources', None)
        write_catalog(output, catalog)


def merge_upstream(base, personal, official, output, official_origin, *, same_asset=None, record_checkpoint=True):
    """Prepare a catalog and matching index for a guarded commit to the fork."""
    output.mkdir(parents=True, exist_ok=True)
    merge_catalog(base, personal, official, output, same_asset=same_asset)
    pin_upstream_sources(base, personal, official, output, official_origin)
    if record_checkpoint and same_public_records(personal, output):
        # The fork already contains these changes. Publish the checkpoint in
        # the catalog rather than changing the author's operations.json.
        catalog = read_object((output / 'catalog.json').read_text(encoding='utf-8'))
        catalog['_meta']['designx_upstream_revision'] = official_origin['revision']
        write_catalog(output, catalog)
    validate_catalog_index(output)

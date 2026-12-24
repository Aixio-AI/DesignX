"""Integrate a pinned official catalog and index into a personal Dataset snapshot."""
from contextlib import closing
import filecmp
import hashlib
import shutil
import sqlite3

from clone.clone_records import DEFAULT_SOURCE, OFFICIAL_RECORDS, download_records, validate_catalog_index
from shard_sources import strip_item_sources
from iteration import read_object
from pull.catalog_merge import merge_catalog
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


def merge_upstream(base, personal, official, output, official_origin, *, same_asset=None, record_checkpoint=True):
    """Prepare a catalog and matching index for a guarded commit to the fork."""
    output.mkdir(parents=True, exist_ok=True)
    merge_catalog(base, personal, official, output, same_asset=same_asset)
    strip_item_sources(output)
    if record_checkpoint:
        # A fresh personal clone needs a single upstream checkpoint to fetch
        # the corresponding official manifest. The author log keeps its original base.
        catalog = read_object((output / 'catalog.json').read_text(encoding='utf-8'))
        catalog['_meta']['designx_upstream_revision'] = official_origin['revision']
        write_catalog(output, catalog)
    validate_catalog_index(output)

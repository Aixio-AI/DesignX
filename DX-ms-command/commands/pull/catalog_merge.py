"""Merge a version-5 DesignX catalog and the index describing that exact catalog."""
from contextlib import closing
from dataclasses import dataclass
import filecmp
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3

from clone.clone_records import read_object, require
from portable_files import sqlite_read_uri


CATALOG = 'catalog.json'
INDEX = 'search-index.sqlite3'
MISSING = object()


def merge_value(base, local, remote, path, *, same_source=None):
    if local == remote or remote == base:
        return local
    if local == base:
        return remote

    # A source descriptor identifies one version of one file. Mixing its members
    # could silently select a revision from another repository.
    source = path[:2] in (('_meta', 'designx_source'), ('_meta', 'designx_catalog_source'))
    item_source = len(path) == 3 and path[:2] == ('_meta', 'designx_item_sources')
    if item_source and same_source is not None and same_source(path[2], local, remote):
        return remote
    if source or item_source:
        def describe(value):
            if not isinstance(value, dict):
                return 'absent or invalid'
            return f"{value.get('repo_id')}@{value.get('revision')}/{value.get('path')}"

        hint = ("Check both pinned browse indexes and ZIPs in .designx-cache/modelscope/<revision>/ "
                "before retrying. If the archives differ, choose which revision to keep."
                if item_source else "Choose the verified source revision before retrying the pull.")
        raise ValueError(f"Pull conflict at {'.'.join(path)}: local {describe(local)}, remote {describe(remote)}. {hint}")
    if isinstance(local, dict) and isinstance(remote, dict):
        if base is MISSING or isinstance(base, dict):
            previous = {} if base is MISSING else base
            merged = {}
            for key in dict.fromkeys((*local, *remote)):
                value = merge_value(previous.get(key, MISSING), local.get(key, MISSING),
                                    remote.get(key, MISSING), (*path, key), same_source=same_source)
                if value is not MISSING:
                    merged[key] = value
            return merged

    # Vocabulary labels are a set. Array order has meaning elsewhere (e.g. hierarchy).
    if len(path) == 3 and path[:2] == ('_meta', 'vocabulary'):
        before = [] if base is MISSING else base
        if all(isinstance(labels, list) and all(isinstance(s, str) for s in labels)
               for labels in (before, local, remote)):
            old, left, right = set(before), set(local), set(remote)
            keep = (left & right) | ((left | right) - old)
            return [label for label in dict.fromkeys((*local, *remote)) if label in keep]
    raise ValueError('Pull conflict at ' + '.'.join(path))


@dataclass
class Snapshot:
    directory: Path
    catalog: dict
    branches: dict
    items: dict
    header: dict


def read_snapshot(directory):
    catalog = read_object((directory / CATALOG).read_text(encoding='utf-8'))
    uri = sqlite_read_uri(directory / INDEX, immutable=True)
    with closing(sqlite3.connect(uri, uri=True)) as db:
        documents = {path: read_object(doc) for path, doc in db.execute('SELECT path, document FROM templates')}
        header = dict(db.execute('SELECT key, value FROM header'))
    header.pop('catalog_sha256')
    branches = {}
    items = {}

    def visit(route, children):
        require(route not in branches, f'Duplicate catalog facet: {route!r}')
        branches[route] = None
        if len(route) == 7:
            require(len(children) <= 10, f'Too many templates in catalog leaf {route!r}')
            for path in children:
                item_id = path.rsplit('/', 1)[-1]
                require(item_id not in items, f'Duplicate template ID in catalog: {item_id}')
                require(path in documents, f'Index missing template: {path}')
                items[item_id] = (route, path, documents.pop(path))
        else:
            for child in children:
                (label, values), = child.items()
                visit((*route, label), values)

    for label, children in catalog.items():
        if label != '_meta':
            visit((label,), children)
    require(not documents, 'Index contains paths absent from the catalog.')
    return Snapshot(directory, catalog, branches, items, header)


def build_catalog(metadata, base, local, remote, items):
    catalog = {'_meta': metadata}
    branches = {}

    def branch(route):
        if route not in branches:
            children = []
            if len(route) == 1:
                catalog[route[0]] = children
            else:
                branch(route[:-1]).append({route[-1]: children})
            branches[route] = children
        return branches[route]

    for route in dict.fromkeys((*local.branches, *remote.branches)):
        if route not in base.branches or (route in local.branches and route in remote.branches):
            branch(route)
    for route, path, _ in items.values():
        leaf = branch(route)
        leaf.append(path)
        require(len(leaf) <= 10, f'Pull conflict: combined catalog leaf exceeds 10 templates at {route!r}')
    return catalog


def write_merged(output, catalog, items, header, local, remote):
    # Retain original bytes (including formatting) whenever the logical snapshot matches.
    for src in (local, remote):
        if catalog == src.catalog:
            shutil.copyfile(src.directory / CATALOG, output / CATALOG)
            if items == src.items and header == src.header:
                shutil.copyfile(src.directory / INDEX, output / INDEX)
                return
            break
    else:
        with (output / CATALOG).open('w', encoding='utf-8', newline='\n') as f:
            json.dump(catalog, f, indent=2, ensure_ascii=False)
            f.write('\n')

    header = dict(header, catalog_sha256=hashlib.sha256((output / CATALOG).read_bytes()).hexdigest())
    with closing(sqlite3.connect(output / INDEX)) as db:
        db.execute('CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        db.execute('CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID')
        db.executemany('INSERT INTO header VALUES (?, ?)', header.items())
        db.executemany('INSERT INTO templates VALUES (?, ?)', (
            (path, json.dumps(doc, ensure_ascii=False, separators=(',', ':'))) for _, path, doc in items.values()
        ))
        db.commit()


def merge_catalog(base_dir, local_dir, remote_dir, output_dir, *, same_asset=None, restored=(), same_source=None):
    """Merge three validated snapshots into an empty staging directory."""
    for first, second, selected in ((local_dir, remote_dir, local_dir), (base_dir, local_dir, remote_dir),
                                    (base_dir, remote_dir, local_dir)):
        if restored and selected == remote_dir:
            # A delete followed by a pending re-add can leave the local bytes identical to base.
            continue
        if all(filecmp.cmp(first / name, second / name, shallow=False) for name in (CATALOG, INDEX)):
            for name in (CATALOG, INDEX):
                shutil.copyfile(selected / name, output_dir / name)
            return

    base, local, remote = (read_snapshot(d) for d in (base_dir, local_dir, remote_dir))
    items = {}
    verified_duplicates = set()
    for item_id in dict.fromkeys((*local.items, *remote.items)):
        before = base.items.get(item_id, MISSING)
        ours = local.items.get(item_id, MISSING)
        theirs = remote.items.get(item_id, MISSING)
        if item_id in restored:
            require(ours is not MISSING and theirs is MISSING,
                    f'Pull conflict: unexpected catalog entries for restored template {item_id}.')
            items[item_id] = ours
            continue
        if (same_asset is not None and before is MISSING and ours is not MISSING and theirs is not MISSING
                and ours != theirs and same_asset(item_id, ours, theirs)):
            items[item_id] = ours
            verified_duplicates.add(item_id)
            continue
        item = merge_value(before, ours, theirs, ('template', item_id))
        if item is not MISSING:
            items[item_id] = item

    if local.catalog == remote.catalog or remote.catalog == base.catalog:
        catalog = local.catalog
    elif local.catalog == base.catalog and not restored:
        catalog = remote.catalog
    else:
        incoming_meta = remote.catalog['_meta']
        sources = incoming_meta.get('designx_item_sources')
        if isinstance(sources, dict) and verified_duplicates.intersection(sources):
            # Keep the source of the retained row and its author template files.
            incoming_meta = dict(incoming_meta)
            remaining = {item: source for item, source in sources.items() if item not in verified_duplicates}
            if remaining or 'designx_item_sources' in base.catalog['_meta']:
                incoming_meta['designx_item_sources'] = remaining
            else:
                del incoming_meta['designx_item_sources']
        local_meta = local.catalog['_meta']
        pins = local_meta.get('designx_item_sources')
        if isinstance(pins, dict):
            # A removed template may leave an old source override behind. On restoration
            # there is no local asset to retain in preference to the incoming source.
            restored_pins = pins.keys() & (remote.items.keys() - local.items.keys() - base.items.keys())
            if restored_pins:
                local_meta = dict(local_meta)
                local_meta['designx_item_sources'] = {k: v for k, v in pins.items() if k not in restored_pins}

        def equivalent(item, left, right):
            record = local.items.get(item)
            return (same_source is not None and record is not None and record == remote.items.get(item)
                    and same_source(item, record, left, right))

        meta = merge_value(base.catalog['_meta'], local_meta, incoming_meta, ('_meta',), same_source=equivalent)
        catalog = build_catalog(meta, base, local, remote, items)
    header = merge_value(base.header, local.header, remote.header, ('search-index', 'header'))
    write_merged(output_dir, catalog, items, header, local, remote)

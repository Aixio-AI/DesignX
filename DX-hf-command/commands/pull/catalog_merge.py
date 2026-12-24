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


def merge_value(base, local, remote, path):
    if local == remote or remote == base:
        return local
    if local == base:
        return remote

    # A source descriptor identifies one version of one file. Mixing its members
    # could silently select a revision from another repository.
    source = path[:2] in (('_meta', 'designx_source'), ('_meta', 'designx_catalog_source'))
    if source:
        def describe(value):
            if not isinstance(value, dict):
                return 'absent or invalid'
            return f"{value.get('repo_id')}@{value.get('revision')}/{value.get('path')}"

        raise ValueError(f"Pull conflict at {'.'.join(path)}: local {describe(local)}, remote {describe(remote)}. "
                         "Compare both pinned archives and choose a verified source. Sync both workspaces "
                         "to the same source revision before retrying the pull.")
    if isinstance(local, dict) and isinstance(remote, dict):
        if base is MISSING or isinstance(base, dict):
            previous = {} if base is MISSING else base
            merged = {}
            for key in dict.fromkeys((*local, *remote)):
                value = merge_value(previous.get(key, MISSING), local.get(key, MISSING),
                                    remote.get(key, MISSING), (*path, key))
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
    routes = (route for route in dict.fromkeys((*local.branches, *remote.branches))
              if route not in base.branches or (route in local.branches and route in remote.branches))
    return catalog_tree(metadata, items, routes)


def catalog_tree(metadata, items, routes=()):
    """Build the seven-level tree for a snapshot, optionally retaining empty branches."""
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

    for route in routes:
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

    documents = ((path, json.dumps(doc, ensure_ascii=False, separators=(',', ':')))
                 for _, path, doc in items.values())
    write_index(output, documents, header)


def write_index(output, documents, header):
    """Write a fresh search index bound to the exact catalog bytes in output."""
    header = dict(header, catalog_sha256=hashlib.sha256((output / CATALOG).read_bytes()).hexdigest())
    with closing(sqlite3.connect(output / INDEX)) as db:
        db.execute('CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        db.execute('CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID')
        db.executemany('INSERT INTO header VALUES (?, ?)', sorted(header.items()))
        db.executemany('INSERT INTO templates VALUES (?, ?)', documents)
        db.commit()


def copy_index(output, snapshot, items):
    """Keep the exact search document text when splitting a release or binding its asset sources."""
    uri = sqlite_read_uri(snapshot.directory / INDEX, immutable=True)
    with closing(sqlite3.connect(uri, uri=True)) as db:
        def documents():
            for path in sorted(path for _, path, _ in items.values()):
                row = db.execute('SELECT document FROM templates WHERE path=?', (path,)).fetchone()
                require(row is not None, f'Index missing template: {path}')
                yield path, row[0]

        write_index(output, documents(), snapshot.header)


def merge_catalog(base_dir, local_dir, remote_dir, output_dir, *, same_asset=None, restored=()):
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
            continue
        item = merge_value(before, ours, theirs, ('template', item_id))
        if item is not MISSING:
            items[item_id] = item

    if local.catalog == remote.catalog or remote.catalog == base.catalog:
        catalog = local.catalog
    elif local.catalog == base.catalog and not restored:
        catalog = remote.catalog
    else:
        # Old pins describe a deployment, not a template edit. Never merge them
        # into a new catalog or report them as conflicting user metadata.
        def metadata(snapshot):
            return {k: v for k, v in snapshot.catalog['_meta'].items() if k != 'designx_item_sources'}

        meta = merge_value(metadata(base), metadata(local), metadata(remote), ('_meta',))
        catalog = build_catalog(meta, base, local, remote, items)
    header = merge_value(base.header, local.header, remote.header, ('search-index', 'header'))
    write_merged(output_dir, catalog, items, header, local, remote)

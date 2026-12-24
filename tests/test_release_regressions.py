"""Exercise package updates, clone recovery and three-way merges without a remote."""
from contextlib import closing
import hashlib
from importlib import import_module
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REPO = 'tester/DesignX-dev'


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_bytes(json.dumps(data).encode())


class ReleaseRegressionTest(unittest.TestCase):
    def test_platforms(self):
        # Both launchers use the same module names. Give each its own interpreter.
        for platform in ('hf', 'ms'):
            with self.subTest(platform=platform):
                result = subprocess.run([sys.executable, '-B', __file__, platform], capture_output=True, timeout=90)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))

    def exercise(self, platform):
        sys.path.insert(0, str(ROOT / f'DX-{platform}-command/commands'))
        from clone.clone_records import DEFAULT_SOURCE
        from push.push_package import push_package
        from push.stage_workspace import stage_workspace

        self.hf = platform == 'hf'
        self.official = DEFAULT_SOURCE
        with TemporaryDirectory() as tmp:
            self.root = Path(tmp)
            target = self.root / 'no-pyarrow'
            with patch.dict(sys.modules, {'pyarrow': None, 'pyarrow.parquet': None}):
                with self.assertRaisesRegex(ValueError, 'pip install pyarrow'):
                    push_package(self.root)
                with self.assertRaisesRegex(ValueError, 'pip install pyarrow'):
                    stage_workspace(self.root, target, [])
                self.assertFalse(target.exists())
            self.clone_recovery()
            self.sync_sources()
            self.readd_after_deletion()
            sdk = 'huggingface_hub' if self.hf else 'modelscope_hub'
            if all(find_spec(name) for name in (sdk, 'PIL', 'pyarrow', 'yaml')):
                self.publish_updates()
                if not self.hf:
                    self.cached_pin_conflicts()

    def origin(self, revision, repo=None):
        data = {'repo_id': repo or self.official, 'revision': str(revision) * 40, 'path': 'catalog.json'}
        if not self.hf:
            data['platform'] = 'ms'
        return data

    def snapshot(self, label, paths, *, pin=None, operations=()):
        from test_preview_package import catalog_branch

        directory = self.root / label
        directory.mkdir(parents=True)
        meta = {'schema_version': '5.0'}
        if pin:
            meta['designx_item_sources'] = pin if isinstance(pin, dict) else {self.item: self.origin(pin)}
        catalog = {'_meta': meta}
        for kind in ('poster', 'flyer'):
            group = [p for p in paths if p.split('/')[1] == kind]
            if group:
                catalog[kind] = catalog_branch(group)
        save(directory / 'catalog.json', catalog)
        digest = hashlib.sha256((directory / 'catalog.json').read_bytes()).hexdigest()
        with closing(sqlite3.connect(directory / 'search-index.sqlite3')) as db, db:
            db.execute('CREATE TABLE header(key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.executemany('INSERT INTO header VALUES(?, ?)', [
                ('schema_version', 'designx-search-index-v1'), ('catalog_sha256', digest)])
            db.execute('CREATE TABLE templates(path TEXT PRIMARY KEY, document TEXT NOT NULL)')
            db.executemany('INSERT INTO templates VALUES(?, ?)', [(p, '{}') for p in paths])
        base = {'repo_id': self.official, 'revision': 'a' * 40, 'catalog_path': 'catalog.json'}
        save(directory / 'operations.json', {'base': base, 'operations': operations})
        return directory

    item = 'tpl-' + '1' * 20
    poster = 'items/poster/' + item
    flyer = 'items/flyer/' + item
    other = 'items/poster/tpl-' + '2' * 20

    def clone_recovery(self):
        from clone.clone_records import clone_records, parse_source, RECORDS, SOURCE_RECORD
        directory = self.root / 'restore'
        cache = directory / '.designx-cache'
        if not self.hf:
            cache /= 'modelscope'
        self.snapshot(cache / ('1' * 40), [self.poster])
        marker = directory / SOURCE_RECORD
        marker.parent.mkdir()
        saved = {**self.origin(2, REPO), 'path': 'folder/catalog.json'}
        save(marker, saved)
        with patch('clone.clone_records.download_records', side_effect=OSError('offline')) as download:
            with self.assertRaisesRegex(OSError, 'offline'):
                clone_records(directory)
            self.assertEqual(parse_source(download.call_args.args[0]), (REPO, '2' * 40, 'folder'))
        self.assertEqual(read(marker), saved)
        self.assertFalse(any((directory / name).exists() for name in RECORDS))
        # A matching official cache is still usable for recovery.
        save(marker, self.origin(1))
        with patch('clone.clone_records.download_records', side_effect=AssertionError('unexpected download')), \
                patch('clone.clone_records.snapshot_manifests', return_value=[], create=True):
            self.assertEqual(clone_records(directory)['source'], self.origin(1))
        self.assertTrue(all((directory / name).is_file() for name in RECORDS))

    def sync_sources(self):
        from pull.catalog_merge import merge_catalog, read_snapshot
        merge_upstream = import_module('sync-upstream.merge_records').merge_upstream
        base = self.snapshot('base', [self.poster])
        local = self.snapshot('local', [self.poster], pin=1)
        remote = self.snapshot('remote', [self.poster, self.other], pin=2)
        result = self.root / 'merged'
        result.mkdir()
        if self.hf:
            merge_catalog(base, local, remote, result)
            self.assertIn(Path(self.other).name, read_snapshot(result).items)
        else:
            with self.assertRaises(ValueError) as caught:
                merge_catalog(base, local, remote, result)
            for token in (self.item, '1' * 40, '2' * 40, 'local', 'remote'):
                self.assertIn(token, str(caught.exception))
            self.assertFalse((result / 'catalog.json').exists())

        o2 = self.snapshot('O2', [self.poster, self.other])
        o3 = self.snapshot('O3', [self.other])
        o4 = self.snapshot('O4', [self.flyer, self.other])
        removed, steps, direct = (self.root / name for name in ('removed', 'steps', 'direct'))
        merge_upstream(o2, remote, o3, removed, self.origin(3))
        merge_upstream(o3, removed, o4, steps, self.origin(4))
        merge_upstream(o2, remote, o4, direct, self.origin(4))
        stale = self.snapshot('stale', [self.other], pin=2)
        repaired = self.root / 'repaired'
        merge_upstream(o3, stale, o4, repaired, self.origin(4))
        for output in (steps, direct, repaired):
            snapshot = read_snapshot(output)
            self.assertEqual(snapshot.items[self.item][1], self.flyer)
            meta = snapshot.catalog['_meta']
            if self.hf:
                self.assertNotIn('designx_item_sources', meta)
                self.assertEqual(meta['designx_upstream_revision'], '4' * 40)
            else:
                self.assertEqual(meta['designx_item_sources'][self.item], self.origin(4))

        if not self.hf:
            explicit = self.snapshot('override', [self.flyer, self.other], pin=6)
            out = self.root / 'explicit'
            merge_upstream(o3, stale, explicit, out, self.origin(4))
            self.assertEqual(read_snapshot(out).catalog['_meta']['designx_item_sources'][self.item], self.origin(6))

    def cached_pin_conflicts(self):
        from clone.clone_records import RECORDS
        from pull.catalog_merge import read_snapshot
        from pull.pull_records import pull_records
        from push.stage_workspace import stage_workspace
        from test_preview_package import make_library

        author = self.root / 'pin-author'
        item, other = make_library(author, self.official)
        path, extra = f'items/poster/{item}', f'items/poster/{other}'
        base = self.snapshot('pin-base', [path])
        original, edited = self.root / 'original', self.root / 'edited'
        stage_workspace(author, original, [])
        (author / path / 'SKILL.en.md').write_text('Different instructions', encoding='utf-8')
        stage_workspace(author, edited, [])

        for case in ('same', 'different', 'missing', 'wrong_path', 'corrupt', 'foreign', 'index'):
            with self.subTest(case=case):
                repo = 'unknown/DesignX' if case == 'foreign' else self.official
                left, right = self.origin(1, repo), self.origin(2, repo)
                local = self.snapshot(f'local-{case}', [path], pin={item: left})
                remote = self.snapshot(f'remote-{case}', [path, extra], pin={item: right})
                if case == 'index':
                    with closing(sqlite3.connect(remote / 'search-index.sqlite3')) as db, db:
                        db.execute('UPDATE templates SET document=? WHERE path=?', (json.dumps({'content': 'new'}), path))
                cache = local / '.designx-cache/modelscope'
                for pin in (left, right):
                    folder = cache / pin['revision']
                    source = edited if case == 'different' and pin == right else original
                    shutil.copytree(source / 'browse', folder / 'browse')
                    shutil.copytree(source / 'bundles', folder / 'bundles')
                    if case == 'wrong_path':
                        browse = folder / 'browse/templates.json'
                        rows = read(browse)
                        next(row for row in rows if row['id'] == item)['source_path'] = f'items/flyer/{item}'
                        save(browse, rows)
                bundle = cache / right['revision'] / f'bundles/{item}.zip'
                if case == 'missing':
                    bundle.unlink()
                elif case == 'corrupt':
                    bundle.write_bytes(b'truncated')

                def fetch(source, target):
                    shutil.copytree(remote, target)
                    return self.origin(5, REPO)

                before = [(local / name).read_bytes() for name in RECORDS]
                with patch('pull.pull_records.get_snapshot', side_effect=fetch), \
                        patch('pull.pull_records.common_base', return_value=base), \
                        patch('ms_hub.download_file', side_effect=AssertionError('unexpected download')):
                    if case == 'same':
                        self.assertEqual(pull_records(local, REPO)['status'], 'merged')
                        merged = read_snapshot(local)
                        self.assertIn(other, merged.items)
                        self.assertEqual(merged.catalog['_meta']['designx_item_sources'][item], right)
                        self.assertEqual(pull_records(local, REPO)['status'], 'up-to-date')
                    else:
                        with self.assertRaisesRegex(ValueError, 'Pull conflict.*' + item):
                            pull_records(local, REPO)
                        self.assertEqual([(local / name).read_bytes() for name in RECORDS], before)
                        self.assertFalse((local / '.designx/sync-base.json').exists())

    def readd_after_deletion(self):
        from clone.clone_records import RECORDS
        from pull.catalog_merge import read_snapshot
        from pull.pull_records import pull_records

        additions = [{'op': op, 'item_id': self.item, 'path': self.poster, 'round': i,
                      'event_id': f'12345678-1234-4567-89ab-123456789ab{i}'}
                     for i, op in enumerate(('add', 'delete', 'add'), 1)]
        base = self.snapshot('before', [self.poster, self.other], operations=additions[:1])
        local = self.snapshot('workspace', [self.poster, self.other], operations=additions)
        remote = self.snapshot('deleted', [self.other], operations=additions[:2])

        def fetch(source, target):
            shutil.copytree(remote, target)
            return self.origin(5, REPO)

        with patch('pull.pull_records.get_snapshot', side_effect=fetch), \
                patch('pull.pull_records.common_base', side_effect=[base, remote, remote]), \
                patch('pull.pull_records.snapshot_manifests', return_value=[], create=True):
            result = pull_records(local, REPO)
            self.assertEqual(result['operations']['local_only'], 1)
            self.assertEqual(read_snapshot(local).items[self.item][1], self.poster)
            self.assertEqual(read(local / 'operations.json')['operations'], additions)
            self.assertEqual(pull_records(local, REPO)['status'], 'up-to-date')
            # A malformed remote cannot install an author add with no corresponding catalog entry.
            before = [(local / name).read_bytes() for name in RECORDS]
            ghost = 'tpl-' + '3' * 20
            extra = {'op': 'add', 'item_id': ghost, 'path': 'items/poster/' + ghost, 'round': 4}
            remote = self.snapshot('invalid', [self.poster, self.other], operations=[*additions, extra])
            with self.assertRaisesRegex(ValueError, ghost):
                pull_records(local, REPO)
            self.assertEqual([(local / name).read_bytes() for name in RECORDS], before)

    def publish_updates(self):
        from test_dataset_platform import LocalDatasets
        from test_preview_package import make_library
        from push.package_files import browse_rows, validate_package
        from push.push_package import push_package
        from push.stage_workspace import write_browse

        class Dataset(LocalDatasets):
            def dataset_info(self, repo_id, revision=None, **kwargs):
                return super().dataset_info(repo_id, 'master' if revision == 'main' else revision, **kwargs)

            def create_commit(self, repo_id, *, revision, **kwargs):
                return super().create_commit(repo_id, revision='master' if revision == 'main' else revision, **kwargs)

        hub = Dataset(self.root)
        hub.create_repo(REPO)
        if self.hf:
            offline = patch.multiple('huggingface_hub', HfApi=lambda **kw: hub,
                                     get_token=lambda: hub.token, hf_hub_download=hub.download)
        else:
            offline = patch.multiple('ms_hub', ModelScopeApi=lambda **kw: hub,
                                     get_token=lambda: hub.token, download_file=hub.download)
        library = self.root / 'library'
        item, inherited = make_library(library, self.official)
        log = read(library / 'operations.json')
        log['operations'] = log['operations'][:1]
        save(library / 'operations.json', log)
        path = f'items/poster/{item}'
        folder = library / path
        metadata = folder / 'metadata.json'
        save(metadata, {**read(metadata), 'rendering_method': 'python'})
        for name, value in [('scripts/reference_plot.py', 'print(0)'), ('references/example_data.json', '[0]')]:
            (folder / name).parent.mkdir()
            (folder / name).write_text(value, encoding='utf-8')
        with offline:
            first = push_package(library, repo=REPO)
            package = self.root / first['revision']
            rows = browse_rows(package)
            self.assertEqual([row['id'] for row in rows], [item])
            self.assertIn(inherited, (package / 'catalog.json').read_text(encoding='utf-8'))
            archive = rows[0]['download']
            self.assertEqual(push_package(library, repo=REPO)['status'], 'up-to-date')
            revision = first['revision']
            for name, value in [('SKILL.en.md', 'Larger captions.'), ('metadata.json', 'aurora'),
                                ('scripts/reference_plot.py', 'print(1)'), ('references/example_data.json', '[1]')]:
                if name == 'metadata.json':
                    save(metadata, {**read(metadata), 'content': value})
                    with closing(sqlite3.connect(library / 'search-index.sqlite3')) as db, db:
                        db.execute('UPDATE templates SET document=? WHERE path=?', (json.dumps({'content': value}), path))
                else:
                    (folder / name).write_text(value, encoding='utf-8')
                changed = push_package(library, repo=REPO, expected_parent=revision)
                self.assertIn(archive, changed['uploaded'])
                self.assertFalse(any(n.endswith('.webp') for n in changed['uploaded']))
                revision = changed['revision']
                with ZipFile(self.root / revision / archive) as z:
                    self.assertEqual(z.read(path + '/' + name), (folder / name).read_bytes())
                retry = push_package(library, repo=REPO)
                self.assertEqual((retry['revision'], retry['uploaded']), (revision, []))

        invalid = self.root / 'invalid-package'
        invalid.mkdir()
        for name in ('catalog.json', 'search-index.sqlite3', 'operations.json'):
            shutil.copyfile(package / name, invalid / name)
        write_browse(invalid, [])
        with self.assertRaisesRegex(ValueError, item):
            validate_package(invalid)
        for i, name in enumerate((archive, rows[0]['preview'])):
            missing = shutil.copytree(package, self.root / f'missing-{i}')
            (missing / name).unlink()
            with self.assertRaisesRegex(ValueError, item):
                validate_package(missing)


if __name__ == '__main__':
    if sys.argv[-1] in ('hf', 'ms'):
        ReleaseRegressionTest().exercise(sys.argv[-1])
    else:
        unittest.main()

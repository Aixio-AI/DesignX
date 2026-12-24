"""Publish single- and multi-page templates to an isolated, offline Dataset."""
from contextlib import closing
import hashlib
from importlib.util import find_spec
from io import BytesIO
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


def catalog_branch(paths):
    children = paths
    for facet in ('blue', 'flat', 'Shenzhen', 'travel', 'advertising', 'event'):
        children = [{facet: children}]
    return children


def make_library(library, repo):
    from PIL import Image
    from templates import asset_sha256

    paths = []
    # The archive order deliberately differs from filename order.
    for refs in (['cover.png', 'back.png'], ['back.png']):
        images = []
        for name in refs:
            with BytesIO() as data:
                size = (800, 400) if name == 'cover.png' else (300, 600)
                Image.new('RGB', size, 'blue').save(data, 'PNG')
                images.append(data.getvalue())
        digest = asset_sha256(hashlib.sha256(image).hexdigest() for image in images)
        path = 'items/poster/tpl-' + digest[:20]
        paths.append(path)
        folder = library / path
        (folder / 'assets').mkdir(parents=True)
        for name, data in zip(refs, images):
            (folder / 'assets' / name).write_bytes(data)
        (folder / 'SKILL.en.md').write_text('Template', encoding='utf-8')
        metadata = {'reference_assets': refs, 'id': folder.name, 'sha256': digest}
        (folder / 'metadata.json').write_bytes(json.dumps(metadata).encode())

    catalog = json.dumps({'_meta': {'schema_version': '5.0'}, 'poster': catalog_branch(paths)}).encode()
    (library / 'catalog.json').write_bytes(catalog)
    with closing(sqlite3.connect(library / 'search-index.sqlite3')) as db, db:
        db.execute('CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        db.executemany('INSERT INTO header VALUES (?, ?)', [
            ('schema_version', 'designx-search-index-v1'),
            ('catalog_sha256', hashlib.sha256(catalog).hexdigest())])
        db.execute('CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL)')
        db.executemany('INSERT INTO templates VALUES (?, ?)', [(path, '{}') for path in paths])
    operations = [{'op': 'add', 'item_id': Path(path).name, 'path': path, 'round': 1} for path in paths]
    base = {'repo_id': repo, 'revision': 'a' * 40, 'catalog_path': 'catalog.json'}
    (library / 'operations.json').write_bytes(json.dumps({'base': base, 'operations': operations}).encode())
    return [Path(path).name for path in paths]


@unittest.skipUnless(find_spec('PIL') and find_spec('pyarrow') and find_spec('yaml'), 'Requires image and package tools')
class PreviewPackageTest(unittest.TestCase):
    def test_publish(self):
        # Both command trees use the same import names. Isolate them as dx does.
        for platform, sdk in [('hf', 'huggingface_hub'), ('ms', 'modelscope_hub')]:
            with self.subTest(platform=platform):
                if not find_spec(sdk):
                    self.skipTest(f'Requires {sdk}')
                run = subprocess.run([sys.executable, '-B', __file__, platform], capture_output=True, timeout=45)
                self.assertEqual(run.returncode, 0, run.stderr)

    def exercise(self, platform):
        from PIL import Image
        from test_dataset_platform import LocalDatasets
        sys.path.insert(0, str(ROOT / f'DX-{platform}-command/commands'))
        from clone.clone_records import validate_catalog_index
        from push.package_files import browse_rows, validate_package
        from push.push_package import DEFAULT_SOURCE, push_package
        from push.stage_workspace import stage_workspace

        class Dataset(LocalDatasets):
            private_repos = set()

            def create_repo(self, repo_id, **kwargs):
                if kwargs.get('private'):
                    self.private_repos.add(repo_id)
                super().create_repo(repo_id, **kwargs)

            def dataset_info(self, repo_id, revision=None, **kwargs):
                if repo_id not in self.history and platform == 'hf':
                    from huggingface_hub.errors import RepositoryNotFoundError
                    raise RepositoryNotFoundError('offline missing repository', response=Mock(status_code=404, headers={}))
                result = super().dataset_info(repo_id, 'master' if revision == 'main' else revision, **kwargs)
                result.private = repo_id in self.private_repos
                return result

            def create_commit(self, repo_id, *, revision, **kwargs):
                return super().create_commit(repo_id, revision='master' if revision == 'main' else revision, **kwargs)

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / 'library'
            multi, single = make_library(library, DEFAULT_SOURCE)

            # Both records agree on every path and on the hash, but two types share one template ID.
            duplicate = shutil.copytree(library, root / 'duplicate')
            other = f'items/other/{multi}'
            catalog = json.loads((duplicate / 'catalog.json').read_bytes())
            catalog['other'] = catalog_branch([other])
            raw = json.dumps(catalog).encode()
            (duplicate / 'catalog.json').write_bytes(raw)
            with closing(sqlite3.connect(duplicate / 'search-index.sqlite3')) as db, db:
                db.execute('INSERT INTO templates VALUES (?, ?)', (other, '{}'))
                db.execute("UPDATE header SET value = ? WHERE key = 'catalog_sha256'",
                           (hashlib.sha256(raw).hexdigest(),))
            with self.assertRaisesRegex(ValueError, 'Duplicate template ID'):
                validate_catalog_index(duplicate)

            hub = Dataset(root)
            hub.create_repo('tester/DesignX-dev')
            if platform == 'hf':
                import huggingface_hub
                offline = patch.multiple(huggingface_hub, HfApi=lambda **kw: hub,
                                         get_token=lambda: hub.token, hf_hub_download=hub.download)
            else:
                import ms_hub
                offline = patch.multiple(ms_hub, ModelScopeApi=lambda **kw: hub,
                                         get_token=lambda: hub.token, download_file=hub.download)
            with offline:
                if platform == 'hf':
                    self.exercise_hf_update(root, hub, sharded=True)
                    self.exercise_hf_update(root, hub, sharded=False)
                    self.exercise_private(root, hub)
                uploaded = push_package(library)
                expected = [f'previews/{multi}/001.webp', f'previews/{multi}/002.webp', f'previews/{single}/001.webp']
                prefix = 'shards/1/' if platform == 'hf' else ''
                published = [prefix + name for name in expected]
                self.assertCountEqual([n for n in uploaded['uploaded'] if n.startswith(prefix + 'previews/')], published)
                package = root / uploaded['revision']
                rows = {row['id']: row for row in browse_rows(package)}
                self.assertEqual((rows[multi]['preview'], rows[multi]['pages']), (published[0], 2))
                self.assertEqual(rows[multi]['orientation'], 'mixed')
                if platform == 'hf':
                    name = 'tester-DesignX-dev-shards.json'
                    remote = json.loads((package / name).read_bytes())
                    self.assertEqual(remote['repo_id'], 'tester/DesignX-dev')
                    self.assertEqual(remote['sequence_by_id'], {multi: 1, single: 2})
                    self.assertNotIn('revision', remote)
                    self.assertEqual(json.loads((library / name).read_bytes()), {**remote, 'revision': uploaded['revision']})
                    self.assertFalse((package / 'shards.json').exists())
                    self.assertFalse((package / 'AIXIO-DesignX-shards.json').exists())
                    self.assertCountEqual(validate_package(package), uploaded['uploaded'])
                    relative = {row['id']: row for row in browse_rows(package / prefix)}
                    self.assertEqual(relative[multi]['preview'], expected[0])
                    self.assertEqual(relative[multi]['download'], f'bundles/{multi}.zip')
                    self.assertEqual(rows[multi]['download'], prefix + relative[multi]['download'])
                    self.assertNotIn('operations.json', [p.name for p in (package / prefix).iterdir()])
                for name, size in zip(published, [(560, 280), (210, 420), (210, 420)]):
                    with Image.open(package / name) as preview:
                        self.assertEqual((preview.format, preview.size), ('WEBP', size))
                self.assertEqual(push_package(library)['status'], 'up-to-date')
                (package / published[1]).unlink()
                with self.assertRaisesRegex(ValueError, '002.webp'):
                    validate_package(package)
                with self.assertRaisesRegex(ValueError, '002.webp'):
                    push_package(library)

            if platform == 'hf':
                rows = relative
            legacy = {**rows[multi], 'preview': f'previews/{multi}.webp'}
            previous = [legacy, rows[single]]
            migration = root / 'migrated'
            stage_workspace(library, migration, previous)
            files = validate_package(migration, existing_rows=previous)
            self.assertCountEqual([n for n in files if n.startswith('previews/')], expected[:2])
            self.assertNotIn(legacy['download'], files)
            (library / legacy['source_path'] / 'assets/back.png').unlink()
            partial = root / 'partial'
            stage_workspace(library, partial, previous)
            self.assertIn(legacy, browse_rows(partial))
            validate_package(partial, existing_rows=previous)
            with self.assertRaisesRegex(ValueError, 'preview path'):
                validate_package(partial, existing_rows=[rows[single]])

    def exercise_private(self, root, hub):
        from push.push_package import DEFAULT_SOURCE, push_package
        from push.stage_workspace import write_json

        repo = 'tester/private-designs'
        library = root / 'private'
        multi, single = make_library(library, DEFAULT_SOURCE)
        source = library / 'AIXIO-DesignX-shards.json'
        write_json(source, {'repo_id': DEFAULT_SOURCE, 'capacity': 4000, 'templates': 1,
                            'sequence_by_id': {multi: 4001}, 'revision': 'b' * 40})
        original = source.read_bytes()
        # Simulate a workspace with a legacy embedded source map.
        catalog = json.loads((library / 'catalog.json').read_bytes())
        catalog['_meta']['designx_item_sources'] = {multi: {'path': 'shards/2/catalog.json'}}
        write_json(library / 'catalog.json', catalog)
        with closing(sqlite3.connect(library / 'search-index.sqlite3')) as db, db:
            db.execute("UPDATE header SET value = ? WHERE key = 'catalog_sha256'",
                       (hashlib.sha256((library / 'catalog.json').read_bytes()).hexdigest(),))

        with self.assertRaisesRegex(ValueError, 'private Dataset'):
            push_package(library, repo='tester/DesignX-dev', private=True)
        result = push_package(library, repo=repo, private=True)
        self.assertIn(repo, hub.private_repos)
        package = root / result['revision']
        name = 'tester-private-designs-shards.json'
        data = json.loads((package / name).read_bytes())
        self.assertEqual(data['repo_id'], repo)
        self.assertEqual(data['sequence_by_id'], {multi: 1, single: 2})
        self.assertEqual(json.loads((library / name).read_bytes()), {**data, 'revision': result['revision']})
        self.assertEqual(source.read_bytes(), original)
        self.assertFalse((package / source.name).exists())
        for directory in (package, library):
            self.assertNotIn(b'designx_item_sources', (directory / 'catalog.json').read_bytes())
        self.assertEqual(push_package(library, repo=repo, private=True)['status'], 'up-to-date')
        self.assertEqual(push_package(library, repo=repo)['status'], 'up-to-date')

    def exercise_hf_update(self, root, hub, *, sharded):
        from push.package_files import browse_rows, validate_package
        from push.push_package import DEFAULT_SOURCE, push_package
        from push.stage_workspace import stage_workspace, write_json

        layout = 'sequential' if sharded else 'flat'
        repo = 'tester/' + layout
        hub.create_repo(repo)
        library, seed = root / layout, root / (layout + '-seed')
        multi, single = make_library(library, DEFAULT_SOURCE)
        log = library / 'operations.json'
        ledger = json.loads(log.read_bytes())
        pending = ledger['operations'].pop()
        write_json(log, ledger)
        stage_workspace(library, seed, [], sharded=sharded, repo_id=repo)
        name = 'tester-' + layout + '-shards.json'
        if sharded:
            # Simulate a retired final slot without creating thousands of templates.
            data = json.loads((seed / name).read_bytes())
            (seed / name).unlink()
            data.pop('repo_id')
            data['sequence_by_id'][multi] = 3999
            data['shards'][0]['last_sequence'] = 4000
            write_json(seed / 'shards.json', data)
        first = push_package(seed, repo=repo)
        if sharded:
            # Migrate an older remote as well as an older offline package.
            parent = root / first['revision']
            self.assertTrue((parent / name).is_file())
            self.assertFalse((parent / 'shards.json').exists())
            (parent / name).unlink()
            write_json(parent / 'shards.json', data)
            migrated = root / push_package(library, repo=repo)['revision']
            self.assertEqual(json.loads((migrated / name).read_bytes()), {'repo_id': repo, **data})
            self.assertFalse((migrated / 'shards.json').exists())
        self.assertEqual(push_package(library, repo=repo)['status'], 'up-to-date')
        ledger = json.loads(log.read_bytes())
        ledger['operations'].append({**pending, 'round': 2})
        write_json(log, ledger)
        result = push_package(library, repo=repo)
        package = root / result['revision']
        folder = 'shards/2/' if sharded else ''
        self.assertCountEqual([n for n in result['uploaded'] if n.endswith(('.zip', '.webp'))],
                              [f'{folder}bundles/{single}.zip', f'{folder}previews/{single}/001.webp'])
        self.assertEqual(push_package(library, repo=repo)['revision'], result['revision'])
        if not sharded:
            self.assertFalse((package / 'shards.json').exists())
            self.assertFalse((package / name).exists())
            return

        data = json.loads((package / name).read_bytes())
        self.assertEqual(data['sequence_by_id'], {multi: 3999, single: 4001})
        self.assertEqual([row['id'] for row in browse_rows(package / folder)], [single])
        invalid = root / 'invalid'
        shutil.copytree(package, invalid)
        write_json(invalid / name, {**data, 'repo_id': 'foreign/dataset'})
        with self.assertRaisesRegex(ValueError, 'source'):
            push_package(invalid, repo=repo)
        data['sequence_by_id'][multi] = 1
        write_json(invalid / name, data)
        validate_package(invalid)  # Only the pinned previous manifest can detect the renumbering.
        with self.assertRaisesRegex(ValueError, 'sequence'):
            push_package(invalid, repo=repo)
        shutil.copyfile(package / name, invalid / name)
        shutil.copytree(package / 'shards/1/browse', invalid / 'shards/2/browse', dirs_exist_ok=True)
        with self.assertRaisesRegex(ValueError, 'shards/2/browse'):
            push_package(invalid, repo=repo)
        self.assertEqual(hub.dataset_info(repo).sha, result['revision'])

        # Editing only the instructions and logging a new event must refresh the original slot.
        from operations import append_entries
        ledger = json.loads(log.read_bytes())
        path = f'items/poster/{multi}'
        (library / path / 'SKILL.en.md').write_text('Updated', encoding='utf-8')
        append_entries(ledger, [{'op': 'add', 'item_id': multi, 'path': path,
                                 'event_id': '12345678-1234-4567-89ab-123456789abc'}],
                       '2026-12-21T00:00:00Z', official=False)
        write_json(log, ledger)
        changed = push_package(library, repo=repo)
        self.assertIn(f'shards/1/bundles/{multi}.zip', changed['uploaded'])
        self.assertEqual(json.loads((root / changed['revision'] / name).read_bytes())['sequence_by_id'],
                         {multi: 3999, single: 4001})

        sys.path.insert(0, str(ROOT / 'classify-design-figure/remove-template/scripts'))
        from remove_template import remove
        remove(library, single, dry_run=False)
        after = root / push_package(library, repo=repo)['revision']
        retired = json.loads((after / name).read_bytes())
        self.assertEqual(retired['sequence_by_id'], {multi: 3999})
        self.assertEqual(retired['last_sequence'], 4001)
        self.assertEqual([row['id'] for row in browse_rows(after)], [multi])
        self.assertFalse((after / 'shards/2/catalog.json').exists())
        self.assertFalse((after / 'shards/2/browse/templates.json').exists())
        self.assertTrue((after / f'shards/2/bundles/{single}.zip').is_file())
        self.assertEqual(push_package(library, repo=repo)['status'], 'up-to-date')


if __name__ == '__main__':
    if sys.argv[-1] in ('hf', 'ms'):
        PreviewPackageTest().exercise(sys.argv[-1])
    else:
        unittest.main()

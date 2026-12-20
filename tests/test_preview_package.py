"""Publish single- and multi-page templates to an isolated, offline Dataset."""
from contextlib import closing
import hashlib
from importlib.util import find_spec
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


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

    children = paths
    for facet in ('blue', 'flat', 'Shenzhen', 'travel', 'advertising', 'event'):
        children = [{facet: children}]
    catalog = json.dumps({'_meta': {'schema_version': '5.0'}, 'poster': children}).encode()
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
        from push.package_files import browse_rows, validate_package
        from push.push_package import DEFAULT_SOURCE, push_package
        from push.stage_workspace import stage_workspace

        class Dataset(LocalDatasets):
            def dataset_info(self, repo_id, revision=None, **kwargs):
                return super().dataset_info(repo_id, 'master' if revision == 'main' else revision, **kwargs)

            def create_commit(self, repo_id, *, revision, **kwargs):
                return super().create_commit(repo_id, revision='master' if revision == 'main' else revision, **kwargs)

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / 'library'
            multi, single = make_library(library, DEFAULT_SOURCE)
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
                uploaded = push_package(library)
                expected = [f'previews/{multi}/001.webp', f'previews/{multi}/002.webp', f'previews/{single}/001.webp']
                self.assertCountEqual([n for n in uploaded['uploaded'] if n.startswith('previews/')], expected)
                package = root / uploaded['revision']
                rows = {row['id']: row for row in browse_rows(package)}
                self.assertEqual((rows[multi]['preview'], rows[multi]['pages']), (expected[0], 2))
                self.assertEqual(rows[multi]['orientation'], 'mixed')
                for name, size in zip(expected, [(560, 280), (210, 420), (210, 420)]):
                    with Image.open(package / name) as preview:
                        self.assertEqual((preview.format, preview.size), ('WEBP', size))
                self.assertEqual(push_package(library)['status'], 'up-to-date')
                (package / expected[1]).unlink()
                with self.assertRaisesRegex(ValueError, '002.webp'):
                    validate_package(package)
                with self.assertRaisesRegex(ValueError, '002.webp'):
                    push_package(library)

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


if __name__ == '__main__':
    if sys.argv[-1] in ('hf', 'ms'):
        PreviewPackageTest().exercise(sys.argv[-1])
    else:
        unittest.main()

"""A source manifest must never take over a different repository's routing."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/designx/scripts'))
from shard_sources import (load_local_manifest, local_manifests, manifest_name, save_local_manifest,
                           shard_folder, strip_item_sources)

ITEM = 'tpl-0123456789abcdef0123'
EXAMPLE = {'repo_id': 'a-b/c', 'capacity': 4000, 'templates': 1, 'sequence_by_id': {ITEM: 4001}}


class SourceManifestTest(unittest.TestCase):
    def test_collision_and_misnamed_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = save_local_manifest(root, EXAMPLE, revision='a' * 40)
            self.assertEqual(file.name, 'a-b-c-shards.json')
            self.assertEqual(manifest_name('a/b-c'), file.name)
            self.assertEqual(shard_folder(load_local_manifest(root, 'a-b/c'), ITEM), 'shards/2')
            with self.assertRaises(ValueError):
                save_local_manifest(root, dict(EXAMPLE, repo_id='a/b-c'))
            with self.assertRaises(ValueError):
                load_local_manifest(root, 'a/b-c')
            (root / 'wrong-name-shards.json').write_bytes(file.read_bytes())
            self.assertEqual(list(local_manifests(root)), [dict(EXAMPLE, revision='a' * 40)])

    def test_malformed_manifest(self):
        for key, value in (('folder', '../a'), ('revision', 'main'), ('repo_id', 'a/../b'),
                           ('capacity', 0), ('templates', 2), ('sequence_by_id', {ITEM: True})):
            with self.subTest(key=key), TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                save_local_manifest(Path(tmp), {**EXAMPLE, key: value})

    def test_legacy_header_is_checked_before_rewriting(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalog = root / 'catalog.json'
            original = b'{"_meta":{"designx_item_sources":{},"schema_version":"5.0"}}'
            catalog.write_bytes(original)
            index = root / 'search-index.sqlite3'
            db = sqlite3.connect(index)
            db.execute('CREATE TABLE header (key TEXT, value TEXT)')
            db.execute("INSERT INTO header VALUES ('catalog_sha256', 'stale')")
            db.commit()
            with self.assertRaises(ValueError):
                strip_item_sources(root)
            self.assertEqual(catalog.read_bytes(), original)
            db.execute('UPDATE header SET value=?', (hashlib.sha256(original).hexdigest(),))
            db.commit()
            db.close()
            self.assertTrue(strip_item_sources(root))
            self.assertFalse(strip_item_sources(root))
            self.assertEqual(json.loads(catalog.read_bytes()), {'_meta': {'schema_version': '5.0'}})
            db = sqlite3.connect(index)
            self.assertEqual(db.execute('SELECT value FROM header').fetchone()[0],
                             hashlib.sha256(catalog.read_bytes()).hexdigest())
            db.close()

    def test_catalog_only_download(self):
        script = str(ROOT / 'DX-hf-command/designx-dataset-release/scripts')
        with patch.object(sys, 'path', [script, *sys.path]):
            import fetch_catalog as fetch
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / 'legacy.json'
            cache.write_bytes(b'{"_meta":{"designx_item_sources":{}}}')
            with patch.object(fetch, 'download_record', return_value=(cache, 'a' * 40)), \
                    patch.object(fetch, 'fetch_manifest', return_value=EXAMPLE):
                fetch.fetch_catalog(root, 'a-b/c')
                self.assertNotIn('designx_item_sources', json.loads((root / 'catalog.json').read_bytes())['_meta'])
                self.assertEqual(load_local_manifest(root, 'a-b/c'), EXAMPLE)
                collision = root / 'collision'
                collision.mkdir()
                save_local_manifest(collision, dict(EXAMPLE, repo_id='a/b-c'))
                with self.assertRaises(ValueError):
                    fetch.fetch_catalog(collision, 'a-b/c')
                self.assertFalse((collision / 'catalog.json').exists())


if __name__ == '__main__':
    unittest.main()

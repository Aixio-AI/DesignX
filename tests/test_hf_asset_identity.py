"""Resolve personal and official ZIPs from pinned catalogs during a sync."""
import hashlib
from importlib import import_module
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile


@unittest.skipUnless(find_spec('huggingface_hub'), 'Requires huggingface_hub')
class AssetIdentityTest(unittest.TestCase):
    def test_sharded_sources(self):
        # Keep HF imports separate from the same-named ModelScope modules.
        run = subprocess.run([sys.executable, '-B', __file__, '--offline'], capture_output=True, timeout=45)
        self.assertEqual(run.returncode, 0, run.stderr)

    def exercise(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'DX-hf-command/commands'))
        witness = import_module('sync-upstream.asset_identity').asset_witness
        from templates import asset_sha256

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            personal = {'repo_id': 'tester/library', 'revision': 'a' * 40, 'path': 'batch/catalog.json'}
            official = {'repo_id': 'AIXIO/DesignX', 'revision': 'b' * 40, 'path': 'shards/3/catalog.json'}
            (root / 'catalog.json').write_text('{"_meta":{}}', encoding='utf-8')
            digest = asset_sha256([hashlib.sha256(b'original').hexdigest()])
            item = 'tpl-' + digest[:20]
            path = 'items/poster/' + item
            bundle = root / 'template.zip'
            with ZipFile(bundle, 'w') as archive:
                meta = {'reference_assets': ['a.png'], 'id': item, 'sha256': digest}
                archive.writestr(path + '/metadata.json', json.dumps(meta))
                archive.writestr(path + '/assets/a.png', b'original')
            index = root / 'templates.json'
            for prefix in ('shards/11/', '', 'shards/../', 'shards/0/'):
                name = f'{prefix}bundles/{item}.zip'
                index.write_text(json.dumps([{'id': item, 'download': name}]), encoding='utf-8')
                files = {('tester/library', 'a' * 40, 'batch/browse/templates.json'): index,
                         ('tester/library', 'a' * 40, 'batch/' + name): bundle,
                         ('AIXIO/DesignX', 'b' * 40, f'shards/3/bundles/{item}.zip'): bundle}

                def download(repo, filename, revision, **kwargs):
                    return files[repo, revision, filename]

                with patch('huggingface_hub.hf_hub_download', side_effect=download) as fetch:
                    same = witness(root, root, official, personal_origin=personal)
                    if prefix in ('shards/../', 'shards/0/'):
                        with self.assertRaisesRegex(ValueError, 'Invalid template bundle path'):
                            same(item, None, None)
                        self.assertEqual(fetch.call_count, 1)
                    else:
                        self.assertTrue(same(item, None, None))
                        self.assertEqual(fetch.call_count, 3)


if __name__ == '__main__':
    if sys.argv[-1] == '--offline':
        AssetIdentityTest().exercise()
    else:
        unittest.main()

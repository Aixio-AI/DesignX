"""Offline checks for source-specific Hugging Face inventories and legacy migration."""
from importlib import import_module
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(find_spec('huggingface_hub') and find_spec('PIL'), 'Requires HF and Pillow')
class ManifestSyncTest(unittest.TestCase):
    def test_manifests(self):
        run = subprocess.run([sys.executable, '-B', __file__, '--offline'], capture_output=True, timeout=45)
        self.assertEqual(run.returncode, 0, run.stderr)

    def exercise(self):
        import huggingface_hub as hf
        from test_dataset_platform import LocalDatasets
        from test_preview_package import make_library
        sys.path.insert(0, str(ROOT / 'DX-hf-command/commands'))
        from clone.clone_records import DEFAULT_SOURCE, clone_records, validate
        from pull.pull_records import pull_records
        from fork.fork_records import fork_records
        from shard_sources import load_local_manifest, manifest_name
        from push.shards import build_manifest
        sync_local = import_module('sync-local.sync_records').sync_local
        sync_upstream = import_module('sync-upstream.sync_records').sync_upstream
        write_catalog = import_module('sync-upstream.merge_records').write_catalog

        class Dataset(LocalDatasets):
            def dataset_info(self, repo_id, revision=None, **kwargs):
                return super().dataset_info(repo_id, 'master' if revision == 'main' else revision, **kwargs)

            def create_commit(self, repo_id, *, revision, **kwargs):
                return super().create_commit(repo_id, revision='master' if revision == 'main' else revision, **kwargs)

        def read(path):
            return json.loads(path.read_bytes())

        def save(path, data):
            path.write_bytes(json.dumps(data).encode())

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            hub = Dataset(root)
            official = DEFAULT_SOURCE
            personal = 'tester/My-Private-Data'
            name = manifest_name(official)
            first = hub.snapshot(official, 'legacy')
            source = root / first
            multi, single = make_library(source, official)
            manifest = build_manifest(None, {multi: 1, single: 2},
                                      [{'id': multi, 'pages': 2}, {'id': single, 'pages': 1}])
            manifest.pop('repo_id', None)
            save(source / 'shards.json', manifest)
            original = read(source / 'catalog.json')
            original['_meta']['designx_item_sources'] = {
                multi: {'repo_id': official, 'revision': first, 'path': 'shards/1/catalog.json'}}
            write_catalog(source, original)

            with patch.multiple(hf, HfApi=lambda **kw: hub, hf_hub_download=hub.download,
                                get_token=lambda: hub.token):
                local = root / 'local'
                clone_records(local)
                validate(local)
                self.assertNotIn('designx_item_sources', read(local / 'catalog.json')['_meta'])
                self.assertEqual(load_local_manifest(local, official), dict(manifest, repo_id=official, revision=first))
                with patch.object(hf, 'HfApi', side_effect=AssertionError('No repeated network access')):
                    self.assertEqual(clone_records(local)['status'], 'reused')

                fork = fork_records('My-Private-Data')
                self.assertNotIn('designx_item_sources', read(root / fork['revision'] / 'catalog.json')['_meta'])
                pin = hub.snapshot(official, 'asset revision')
                updated = root / hub.snapshot(official, 'package')
                (updated / 'shards.json').unlink()
                save(updated / name, dict(manifest, repo_id=official, revision=pin))
                original['_meta'].pop('designx_item_sources')
                original['_meta']['version'] = 'next'
                write_catalog(updated, original)
                preview = sync_local(local, dry_run=True)
                self.assertIn(name, preview['updated'])
                self.assertEqual(load_local_manifest(local, official)['revision'], first)
                sync_local(local)
                self.assertEqual(load_local_manifest(local, official)['revision'], pin)
                validate(local)

                result = sync_upstream(repo=personal)
                self.assertEqual(result['status'], 'synced')
                latest = hub.snapshot(personal, 'personal templates')
                folder = root / latest
                personal_manifest = build_manifest(None, {single: 5001}, [{'id': single, 'pages': 1}])
                save(folder / manifest_name(personal), dict(personal_manifest, repo_id=personal))
                client = root / 'client'
                clone_records(client, personal)
                self.assertEqual(load_local_manifest(client, official)['revision'], pin)
                self.assertEqual(load_local_manifest(client, personal)['revision'], latest)
                self.assertNotIn('designx_item_sources', read(client / 'catalog.json')['_meta'])
                # A pull can advance an inherited release without overwriting a newer local sync.
                final = hub.snapshot(official, 'Advance upstream metadata')
                final_root = root / final
                updated_meta = read(final_root / 'catalog.json')
                updated_meta['_meta']['version'] = 'final'
                write_catalog(final_root, updated_meta)
                save(final_root / name, dict(manifest, repo_id=official, revision=final))
                behind = root / 'behind'
                clone_records(behind, personal)
                sync_local(client)
                self.assertEqual(load_local_manifest(client, official)['revision'], final)
                previous = (client / name).read_bytes()
                latest = hub.snapshot(personal, 'updated')
                self.assertIn(manifest_name(personal), pull_records(client, personal)['updated'])
                self.assertEqual(load_local_manifest(client, personal)['revision'], latest)
                self.assertEqual((client / name).read_bytes(), previous)
                validate(client)

                self.assertEqual(sync_upstream(repo=personal)['status'], 'synced')
                self.assertIn(name, pull_records(behind, personal)['updated'])
                self.assertEqual(load_local_manifest(behind, official)['revision'], final)
                validate(behind)

                # A failed file replacement must roll back the Dataset pin and all inventories.
                saved_marker = (client / '.designx/sync-base.json').read_bytes()
                parent_replace = Path.replace
                failed = []
                def interrupt(path, target):
                    if target == client / manifest_name(personal) and not failed:
                        failed.append(path)
                        raise OSError('interrupted')
                    return parent_replace(path, target)

                with patch.object(Path, 'replace', interrupt), self.assertRaisesRegex(OSError, 'interrupted'):
                    pull_records(client, personal)
                self.assertEqual((client / '.designx/sync-base.json').read_bytes(), saved_marker)
                self.assertEqual(load_local_manifest(client, personal)['revision'], latest)
                validate(client)

                bad = hub.snapshot(personal, 'wrong owner')
                save(root / bad / manifest_name(personal), dict(personal_manifest, repo_id='tester/other'))
                with self.assertRaises(ValueError):
                    pull_records(client, personal)
                self.assertEqual(load_local_manifest(client, personal)['revision'], latest)
                self.assertEqual((client / name).read_bytes(), previous)


if __name__ == '__main__':
    if sys.argv[-1] == '--offline':
        ManifestSyncTest().exercise()
    else:
        unittest.main()

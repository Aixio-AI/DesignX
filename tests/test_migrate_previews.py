"""Exercise the official migration against an isolated local Dataset."""
from importlib import import_module
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(all(find_spec(name) for name in ('huggingface_hub', 'pyarrow', 'PIL')), 'Missing package tools')
class MigrationTest(unittest.TestCase):
    def run_offline(self, mode):
        # Isolate the two platforms' same-named command modules.
        run = subprocess.run([sys.executable, '-B', __file__, mode], capture_output=True, timeout=45)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_official_previews(self):
        self.run_offline('--offline')

    def test_sequential_shards_require_no_migration(self):
        self.run_offline('--sharded')

    def exercise(self, *, sharded=False):
        import huggingface_hub as hf
        from PIL import Image
        from test_preview_package import make_library
        sys.path.insert(0, str(ROOT / 'DX-hf-command/designx-dataset-release/scripts'))
        from migrate_previews import BROWSE, DEFAULT_SOURCE, browse_rows, local_hashes, migrate
        from clone.clone_records import OFFICIAL_RECORDS, clone_records
        from push.stage_workspace import stage_workspace
        sys.path.insert(0, str(ROOT / 'classify-design-figure/scripts'))
        from search_previews import attach_previews

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, workspace, output = root / 'official', root / 'library', root / 'stage'
            multi, single = make_library(workspace, DEFAULT_SOURCE)
            stage_workspace(workspace, source, [], sharded=sharded, repo_id=DEFAULT_SOURCE)
            rows = browse_rows(source)
            head, new = 'a' * 40, 'b' * 40
            hub = Mock()
            hub.dataset_info.return_value.sha = head

            def headers(repo, paths, revision, **kwargs):
                self.assertEqual((repo, revision), (DEFAULT_SOURCE, hub.dataset_info.return_value.sha))
                for name in paths:
                    if (source / name).is_file():
                        size, _, oid = local_hashes(source / name)
                        yield SimpleNamespace(path=name, size=size, blob_id=oid)

            hub.get_paths_info.side_effect = headers

            def tree(repo, path_in_repo, **kwargs):
                self.assertEqual(repo, DEFAULT_SOURCE)
                for path in (source / path_in_repo).rglob('*'):
                    name = path.relative_to(source).as_posix()
                    if path.is_dir():
                        yield SimpleNamespace(path=name)
                    else:
                        size, _, oid = local_hashes(path)
                        yield SimpleNamespace(path=name, size=size, blob_id=oid)

            def download(repo, filename, revision, **kwargs):
                self.assertEqual((repo, revision), (DEFAULT_SOURCE, hub.dataset_info.return_value.sha))
                self.assertNotIn(filename, [f'bundles/{single}.zip', f'previews/{multi}.webp'])
                return source / filename

            if sharded:
                with patch.multiple(hf, HfApi=lambda **kwargs: hub, hf_hub_download=download):
                    self.assertEqual(migrate(head, output, do_publish=True)['status'], 'up-to-date')
                    (source / 'AIXIO-DesignX-shards.json').rename(source / 'shards.json')
                    self.assertEqual(migrate(head, output, do_publish=True)['status'], 'up-to-date')
                    rows[0]['preview'] = rows[0]['preview'].replace('shards/1/', 'shards/2/')
                    (source / BROWSE[0]).write_text(json.dumps(rows), encoding='utf-8')
                    with self.assertRaises(ValueError):
                        migrate(head, output, do_publish=True)
                    (source / 'shards.json').unlink()
                    with self.assertRaisesRegex(ValueError, 'without a shard manifest'):
                        migrate(head, output, do_publish=True)
                hub.list_repo_tree.assert_not_called()
                hub.create_commit.assert_not_called()
                self.assertFalse(output.exists())
                return

            for row in rows:
                cover = source / row['preview']
                row['preview'] = f"previews/{row['id']}.webp"
                cover.rename(source / row['preview'])
                shutil.rmtree(cover.parent)
            (source / BROWSE[0]).write_text(json.dumps(rows), encoding='utf-8')
            expected = [f'previews/{single}/001.webp', f'previews/{multi}/001.webp', f'previews/{multi}/002.webp']

            def commit(repo_id, revision, parent_commit, operations, **kwargs):
                self.assertEqual((repo_id, revision, parent_commit), (DEFAULT_SOURCE, 'main', head))
                self.assertCountEqual([op.path_in_repo for op in operations],
                                      [*BROWSE, *expected, *(row['preview'] for row in rows)])
                for op in operations:
                    path = source / op.path_in_repo
                    if isinstance(op, hf.CommitOperationDelete):
                        path.unlink()
                    else:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(op.path_or_fileobj, path)
                hub.dataset_info.return_value.sha = new
                return SimpleNamespace(oid=new)

            hub.list_repo_tree.side_effect = tree
            hub.create_commit.side_effect = commit
            with patch.multiple(hf, HfApi=lambda **kwargs: hub, hf_hub_download=download):
                # An old cache has a commit ID but no Dataset ID. Only reuse it with a matching pin.
                client = root / 'clone'
                cache = client / '.designx-cache' / ('c' * 40)
                cache.mkdir(parents=True)
                for name in OFFICIAL_RECORDS:
                    shutil.copyfile(source / name, cache / name)
                self.assertEqual(clone_records(client)['source'], {
                    'repo_id': 'AIXIO/DesignX', 'revision': head, 'path': 'catalog.json',
                })
                cache.rename(cache.with_name(head))
                (client / 'catalog.json').unlink()
                with patch.object(hf, 'hf_hub_download', side_effect=AssertionError('Expected cached catalog')):
                    self.assertEqual(clone_records(client)['created'], ['catalog.json'])

                meta = {'designx_source': {'repo_id': DEFAULT_SOURCE, 'revision': head, 'path': 'catalog.json'}}
                witness = import_module('sync-upstream.asset_identity').asset_witness
                shard_index = root / 'sharded.json'
                sharded = f'shards/0/bundles/{single}.zip'
                shard_index.write_text(json.dumps([{'id': single, 'download': sharded}]), encoding='utf-8')
                assets = {BROWSE[0]: shard_index, sharded: source / f'bundles/{single}.zip'}
                with patch.object(hf, 'hf_hub_download', side_effect=lambda repo, filename, **kw: assets[filename]):
                    same = witness(workspace, source, meta['designx_source'], workspace=workspace)
                    self.assertTrue(same(single, (None, f'items/poster/{single}'), None))

                match = {'skill_path': f'items/poster/{multi}', 'pages': 2}
                attach_previews(root / 'client', meta, [match])
                self.assertEqual([Path(p).name for p in match['previews']], ['001.webp', '002.webp'])
                with self.assertRaisesRegex(ValueError, 'full lowercase'):
                    migrate('main', output)
                with self.assertRaisesRegex(ValueError, 'moved'):
                    migrate(new, output, do_publish=True)
                conflict = source / f'previews/{multi}'
                conflict.mkdir()
                with self.assertRaisesRegex(ValueError, 'already exists'):
                    migrate(head, output)
                conflict.rmdir()
                result = migrate(head, output)
                hub.create_commit.assert_not_called()
                self.assertEqual((result['templates'], result['previews']), (2, 3))
                self.assertEqual((output / expected[0]).read_bytes(), (source / f'previews/{single}.webp').read_bytes())
                for name, size in zip(expected[1:], [(560, 280), (210, 420)]):
                    with Image.open(output / name) as image:
                        self.assertEqual(image.size, size)
                self.assertEqual(migrate(head, output, do_publish=True)['revision'], new)
                hub.auth_check.assert_called_with(DEFAULT_SOURCE, repo_type='dataset', write=True)
                self.assertEqual(browse_rows(output), browse_rows(source))
                meta['designx_source']['revision'] = new
                current = {'skill_path': match['skill_path'], 'pages': 2}
                with patch.object(hf, 'hf_hub_download', side_effect=download) as fetched:
                    attach_previews(root / 'client', meta, [current])
                self.assertCountEqual([c.kwargs['filename'] for c in fetched.call_args_list], [BROWSE[0], *expected[1:]])
                for old, new_page in zip(match['previews'], current['previews'], strict=True):
                    self.assertEqual(Path(old).read_bytes(), Path(new_page).read_bytes())
                self.assertEqual(migrate(new, output, do_publish=True)['status'], 'up-to-date')
                hub.create_commit.assert_called_once()


if __name__ == '__main__':
    if sys.argv[-1] in ('--offline', '--sharded'):
        MigrationTest().exercise(sharded=sys.argv[-1] == '--sharded')
    else:
        unittest.main()

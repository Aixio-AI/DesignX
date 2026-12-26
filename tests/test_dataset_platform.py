"""Offline routing and end-to-end ModelScope record workflows."""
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
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/designx/scripts'))
from dataset_platform import route


class RoutingTest(unittest.TestCase):
    def test_platform_and_workspace(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("dataset_platform.automatic_platform", return_value={"platform": "hf", "selection": "detected"}):
                command, args = route(['clone'], root)
            self.assertEqual(command, root / 'DX-hf-command/commands/dx')
            self.assertEqual(args, ['clone'])
            for repo in ('AIXIO/DesignX', 'aixio/designx'):
                self.assertEqual(route(['clone', '--source', repo], root)[0], command)
                with self.assertRaises(ValueError):
                    route(['--platform', 'ms', 'clone', '--source', repo], root)
            url = 'https://www.modelscope.cn/datasets/AIXIO/DesignX-MS'
            ms = root / 'DX-ms-command/commands/dx'
            for source in (url, 'AIXIO/DesignX-MS', 'aixio/designx-ms'):
                self.assertEqual(route(['clone', '--source', source], root)[0], ms)
            self.assertEqual(route(['--platform', 'ms', 'fork'], root), (ms, ['fork']))
            with self.assertRaises(ValueError):
                route(['clone', '--platform', 'hf', '--source', url], root)
            catalog = root / 'catalog.json'
            catalog.write_text('{"_meta":{"designx_source":{"repo_id":"me/lib","platform":"ms"}}}', encoding='utf-8')
            self.assertEqual(route(['pull'], root)[0], ms)
            catalog.unlink()
            (root / 'operations.json').write_text('{"base":{"repo_id":"AIXIO/DesignX-MS"}}', encoding='utf-8')
            self.assertEqual(route(['pull'], root)[0], ms)
            (root / 'operations.json').unlink()
            state = root / '.designx'
            state.mkdir()
            marker = state / 'catalog-source.json'
            marker.write_text('{"repo_id":"AIXIO/DesignX"}', encoding='utf-8')
            with self.assertRaises(ValueError):
                route(['--platform', 'ms', 'sync-local'], root)
            marker.write_text('{"repo_id":"AIXIO/DesignX-MS","platform":"ms"}', encoding='utf-8')
            self.assertEqual(route(['push', str(root)], root.parent)[0].parents[1].name, 'DX-ms-command')
            self.assertEqual(route(['sync-local'], root)[0], ms)
            self.assertEqual(route(['sync-upstream', '--repo', 'tester/DesignX-dev'], root)[0], ms)
            self.assertEqual(route(['sync-upstream', '--platform', 'hf'], root)[0], command)
            (state / 'sync-base.json').write_text('{"repo_id":"me/DesignX-dev"}', encoding='utf-8')
            with self.assertRaises(ValueError):
                route(['pull'], root)


class LocalDatasets:
    """Only the Hub boundary is mocked. All record manipulation runs on disk."""
    token = 'offline'

    def __init__(self, root):
        self.root = root
        self.history = {}
        self.serial = 0

    def whoami(self):
        return {'name': 'tester'}

    def snapshot(self, repo, title):
        self.serial += 1
        sha = f'{self.serial:040x}'
        history = self.history.setdefault(repo, [])
        if history:
            shutil.copytree(self.root / history[0].commit_id, self.root / sha)
        else:
            (self.root / sha).mkdir()
        history.insert(0, SimpleNamespace(commit_id=sha, title=title))
        return sha

    def publish_official(self, version):
        sha = self.snapshot('AIXIO/DesignX-MS', 'Update official catalog')
        directory = self.root / sha
        raw = json.dumps({'_meta': {'schema_version': '5.0', 'test_version': version}}).encode()
        (directory / 'catalog.json').write_bytes(raw)
        with closing(sqlite3.connect(directory / 'search-index.sqlite3')) as db:
            db.execute('CREATE TABLE IF NOT EXISTS header(key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.execute('CREATE TABLE IF NOT EXISTS templates(path TEXT PRIMARY KEY, document TEXT NOT NULL)')
            db.executemany('INSERT OR REPLACE INTO header VALUES(?, ?)', [
                ('schema_version', 'designx-search-index-v1'), ('catalog_sha256', hashlib.sha256(raw).hexdigest())])
            db.commit()
        return sha

    def create_repo(self, repo_id, **kwargs):
        if repo_id not in self.history:
            self.snapshot(repo_id, 'Initial commit')

    def dataset_info(self, repo_id, revision=None, **kwargs):
        if revision in (None, 'master'):
            revision = self.history[repo_id][0].commit_id
        if revision not in [c.commit_id for c in self.history[repo_id]]:
            raise AssertionError(f'Unknown revision {revision} for {repo_id}')
        return SimpleNamespace(sha=revision, private=False, gated=False)

    def list_repo_commits(self, repo_id, *, revision, **kwargs):
        commits = self.history[repo_id]
        return commits[[c.commit_id for c in commits].index(revision):]

    def download(self, repo_id, filename, *, revision, **kwargs):
        return self.root / self.dataset_info(repo_id, revision).sha / filename

    def get_paths_info(self, repo_id, paths, *, revision, **kwargs):
        entries = []
        for name in paths:
            path = self.download(repo_id, name, revision=revision)
            if path.is_file():
                raw = path.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                entries.append(SimpleNamespace(path=name, blob_id=digest, size=len(raw),
                                               lfs=SimpleNamespace(sha256=digest)))
        return entries

    def create_commit(self, repo_id, *, parent_commit, operations, revision, commit_message, **kwargs):
        if revision != 'master' or parent_commit != self.dataset_info(repo_id).sha:
            raise AssertionError('Unexpected write target')
        sha = self.snapshot(repo_id, commit_message)
        for op in operations:
            destination = self.root / sha / op.path_in_repo
            if type(op).__name__ == 'CommitOperationDelete':
                destination.unlink()
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(op.path_or_fileobj, destination)
        return SimpleNamespace(oid=sha)


@unittest.skipUnless(find_spec('modelscope_hub') and find_spec('pyarrow'), 'Requires modelscope-hub and pyarrow')
class ModelScopeWorkflowTest(unittest.TestCase):
    def test_personal_and_local_sync(self):
        # Like the launchers, isolate MS imports from HF's identically named modules.
        run = subprocess.run([sys.executable, '-B', __file__, '--offline'], capture_output=True, timeout=90)
        self.assertEqual(run.returncode, 0, run.stderr.decode(errors='replace'))

    def exercise(self):
        sys.path.insert(0, str(ROOT / 'DX-ms-command/commands'))
        from clone.clone_records import clone_records
        from fork.fork_records import fork_records
        from pull.pull_records import pull_records
        from push.push_package import push_package
        import ms_hub
        sync_local = import_module('sync-local.sync_records').sync_local
        sync_upstream = import_module('sync-upstream.sync_records').sync_upstream

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            hub = LocalDatasets(root)
            first = hub.publish_official(1)
            local = root / 'local'
            with patch.multiple(ms_hub, ModelScopeApi=lambda **kwargs: hub,
                                get_token=lambda: hub.token, download_file=hub.download):
                self.assertEqual(clone_records(local)['source']['revision'], first)
                self.assertEqual(clone_records(local)['status'], 'reused')
                log = (local / 'operations.json').read_bytes()
                fork = fork_records('DesignX-dev', source_revision=first)
                self.assertEqual(fork['repo_id'], 'tester/DesignX-dev')
                self.assertEqual(fork_records('DesignX-dev')['status'], 'reused')
                with self.assertRaises(ValueError):
                    push_package(local, repo='other/DesignX-dev')
                pushed = push_package(local, expected_parent=fork['revision'])
                self.assertEqual(pushed['status'], 'uploaded')
                self.assertEqual(push_package(local)['status'], 'up-to-date')
                self.assertEqual(pull_records(local)['source']['revision'], pushed['revision'])
                second = hub.publish_official(2)
                preview = sync_local(local, dry_run=True)
                self.assertEqual(preview['source']['revision'], second)
                self.assertIn('catalog.json', preview['updated'])
                self.assertEqual((local / 'catalog.json').read_bytes(), (root / first / 'catalog.json').read_bytes())
                self.assertEqual(sync_local(local, expected_upstream=second)['status'], 'merged')
                self.assertEqual((local / 'operations.json').read_bytes(), log)
                preview = sync_upstream(dry_run=True)
                self.assertEqual(preview['revision'], pushed['revision'])
                self.assertEqual(preview['upstream_revision'], second)
                with self.assertRaises(ValueError):
                    sync_upstream(expected_head=fork['revision'], expected_upstream=second)
                with self.assertRaises(ValueError):
                    sync_upstream(expected_head=pushed['revision'], expected_upstream=first)
                result = sync_upstream(expected_head=pushed['revision'], expected_upstream=second)
                self.assertEqual(result['status'], 'synced')
                self.assertEqual((root / result['revision'] / 'operations.json').read_bytes(), log)
                self.assertEqual(sync_upstream(dry_run=True)['status'], 'up-to-date')


if __name__ == '__main__':
    if sys.argv[1:] == ['--offline']:
        ModelScopeWorkflowTest().exercise()
    else:
        unittest.main()

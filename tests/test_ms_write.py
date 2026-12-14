"""Exercise the ModelScope publisher against a local bare Dataset and LFS store."""

import hashlib
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SPEC = spec_from_file_location('ms_write', ROOT / 'DX-ms-command/designx-dataset-release/scripts/ms_write.py')
ms_write = module_from_spec(SPEC)
SPEC.loader.exec_module(ms_write)


@unittest.skipUnless(shutil.which('git') and shutil.which('git-lfs'), 'Requires Git and Git LFS')
class ModelScopeWriteTest(unittest.TestCase):
    def test_guarded_binary_upload(self):
        temp = TemporaryDirectory(prefix='DesignX test ')
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        repo = root / 'datasets/author/DesignX-dev.git'
        env = ms_write.git_env(SimpleNamespace(endpoint=ms_write.HUB, token=None))
        # Both Git and the independent LFS transfer must stay on disk.
        env.update(GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_COUNT='2',
                   GIT_CONFIG_KEY_0='lfs.url', GIT_CONFIG_VALUE_0=repo.as_uri(),
                   GIT_CONFIG_KEY_1='lfs.pushurl', GIT_CONFIG_VALUE_1=repo.as_uri())

        def git(*args, cwd=repo):
            return subprocess.check_output(['git', *args], cwd=cwd, env=env).strip()

        git('init', '--quiet', '--bare', '--template=', '-b', 'master', str(repo), cwd=root)
        tree = subprocess.check_output(['git', 'mktree'], input=b'', cwd=repo, env=env).decode().strip()
        parent = git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                     'commit-tree', tree, '-m', 'initial').decode()
        git('update-ref', 'refs/heads/master', parent)
        api = SimpleNamespace(token='local-only', whoami=lambda: {'name': 'author'})
        binary = root / 'input.zip'
        binary.write_bytes(b'PK\x03\x04\x00\xff\r\n\x00\n')

        def publish(name):
            operation = SimpleNamespace(path_in_repo=name, path_or_fileobj=binary)
            return ms_write.create_commit(api, repo_id='author/DesignX-dev', repo_type='dataset',
                                          operations=[operation], commit_message='upload', parent_commit=parent).oid

        with patch.object(ms_write, 'HUB', root.as_uri()), patch.object(ms_write, 'git_env', lambda _: env.copy()):
            revision = publish('bundles/test.zip')
            self.assertEqual(git('rev-parse', 'master^').decode(), parent)
            digest = hashlib.sha256(binary.read_bytes()).hexdigest()
            self.assertIn(f'oid sha256:{digest}'.encode(), git('show', 'master:bundles/test.zip'))
            stored = repo / 'lfs/objects' / digest[:2] / digest[2:4] / digest
            self.assertEqual(stored.read_bytes(), binary.read_bytes())
            with self.assertRaisesRegex(ValueError, 'branch moved'):
                publish('bundles/another.zip')
            with self.assertRaisesRegex(ValueError, 'file path'):
                publish('../escape.zip')
            self.assertEqual(git('rev-parse', 'master').decode(), revision)

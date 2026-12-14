"""Offline portability checks for the code shared by both Dataset command trees."""
from contextlib import closing
import errno
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/designx/scripts'))
from portable_files import checked_child, install_new, is_portable_path, portable_path_key, sqlite_read_uri


class PortableFilesTest(unittest.TestCase):
    def test_relative_names(self):
        for name in ('', '/', './path', 'dir/..', '/etc/passwd', 'dir\\file', 'D:/file',
                     'dir/D:file', 'dir/.  ', 'dir/CON.png', 'LPT1', 'aux.txt', 'a?b', 'file:stream'):
            with self.subTest(name=name):
                self.assertFalse(is_portable_path(name))
        self.assertTrue(is_portable_path('封面/海报 01.png'))
        self.assertEqual(portable_path_key('É.PNG'), portable_path_key('e\u0301.png'))

    def test_linked_parent(self):
        folder = SimpleNamespace(st_mode=stat.S_IFDIR)
        for link in (SimpleNamespace(st_mode=stat.S_IFLNK),
                     SimpleNamespace(st_mode=stat.S_IFDIR, st_reparse_tag=0xA0000003)):
            with patch.object(Path, 'lstat', side_effect=[folder, link]):
                with self.assertRaises(ValueError):
                    checked_child(Path('root'), 'redirect/metadata.json')

    def test_installs_without_overwriting(self):
        with TemporaryDirectory(prefix='DesignX 测试 ') as folder:
            root = Path(folder)
            source = root / 'source'
            source.write_bytes(b'one\r\ntwo\x00\xff')
            target = checked_child(root, '新文档')
            with patch('portable_files.os.link', side_effect=OSError(errno.EXDEV, 'No hard links')):
                identity = install_new(source, target)
                self.assertTrue(os.path.samestat(identity, target.stat()))
                self.assertEqual(source.read_bytes(), target.read_bytes())
                self.assertFalse(source.samefile(target))
                source.write_bytes(b'changed')
                with self.assertRaises(FileExistsError):
                    install_new(source, target)
                self.assertEqual(target.read_bytes(), b'one\r\ntwo\x00\xff')
                with patch('portable_files.shutil.copyfileobj', side_effect=OSError('Interrupted')):
                    with self.assertRaises(OSError):
                        install_new(source, root / 'partial')
                self.assertFalse((root / 'partial').exists())

    def test_read_only_database(self):
        with patch.object(Path, 'as_uri', return_value='file://host/share/a%20b.sqlite3'):
            self.assertEqual(sqlite_read_uri('file'), 'file:////host/share/a%20b.sqlite3?mode=ro')
        with TemporaryDirectory(prefix='DesignX #测试 % ') as folder:
            path = Path(folder) / 'データ.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                db.execute('CREATE TABLE test (id INTEGER)')
            with closing(sqlite3.connect(sqlite_read_uri(path, immutable=True), uri=True)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM test').fetchone(), (0,))
                with self.assertRaises(sqlite3.OperationalError):
                    db.execute('INSERT INTO test VALUES(1)')

    def test_cli_json_with_legacy_stdout(self):
        with TemporaryDirectory(prefix='DesignX 中文 ') as folder:
            target = Path(folder) / '封面 01.png'
            target.write_bytes(b'test image digest')
            env = dict(os.environ, PYTHONIOENCODING='ascii')
            for platform in ('hf', 'ms'):
                script = ROOT / f'DX-{platform}-command/designx-dataset-release/scripts/templates.py'
                output = subprocess.check_output([sys.executable, '-B', str(script), 'hash',
                                                  '--root', folder, target.name], cwd=folder, env=env)
                self.assertEqual(json.loads(output)['images'][0]['path'], target.name)


if __name__ == '__main__':
    unittest.main()

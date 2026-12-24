"""Exercise the official release helper entirely on disk."""
from contextlib import closing
from importlib.util import find_spec
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(all(find_spec(name) for name in ('PIL', 'pyarrow', 'yaml')), 'Missing package tools')
class ReleaseTest(unittest.TestCase):
    def test_release(self):
        # Load only Hugging Face commands, even when discovery imported ModelScope.
        run = subprocess.run([sys.executable, '-B', __file__, '--offline'], capture_output=True, timeout=45)
        self.assertEqual(run.returncode, 0, run.stderr)

    def exercise(self):
        sys.path.insert(0, str(ROOT / 'DX-hf-command/designx-dataset-release/scripts'))
        from stage_release import DEFAULT_SOURCE, bind, inventory, stage, validate_package
        from pull.catalog_merge import copy_index, read_snapshot
        from push.stage_workspace import write_json
        from test_preview_package import make_library

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / 'workspace'
            multi, single = make_library(workspace, DEFAULT_SOURCE)
            author_log = (workspace / 'operations.json').read_bytes()
            initial, bound, update = (root / name for name in ('initial', 'bound', 'update'))
            for folder in (initial, bound, update):
                folder.mkdir()
            stage(workspace, initial)
            before, rows = inventory(initial)
            self.assertEqual(before['sequence_by_id'], {multi: 1, single: 2})
            self.assertFalse((initial / 'operations.json').exists())
            with self.assertRaisesRegex(ValueError, 'commit SHA'):
                bind(initial, bound, 'main')
            bind(initial, bound, 'b' * 40)
            self.assertFalse((bound / 'operations.json').exists())
            self.assertEqual((workspace / 'operations.json').read_bytes(), author_log)
            self.assertFalse((bound / 'shards').exists())
            shutil.copytree(initial / 'shards', bound / 'shards')
            validate_package(bound, official=True)
            (bound / 'operations.json').write_bytes(author_log)
            with self.assertRaisesRegex(ValueError, 'operations.json'):
                validate_package(bound, official=True, indexes_only=True)
            (bound / 'operations.json').unlink()
            snapshot = read_snapshot(bound)
            current = 'AIXIO-DesignX-shards.json'
            self.assertFalse((bound / 'shards.json').exists())
            self.assertEqual(before['repo_id'], DEFAULT_SOURCE)
            self.assertEqual(json.loads((bound / current).read_bytes()), {**before, 'revision': 'b' * 40})
            self.assertNotIn('designx_item_sources', snapshot.catalog['_meta'])
            for name in ('catalog.json', 'search-index.sqlite3'):
                self.assertEqual((initial / name).read_bytes(), (bound / name).read_bytes())
            self.assertEqual(snapshot.items, read_snapshot(initial).items)

            # SQLite can give identical documents a different byte layout after local maintenance.
            index = 'shards/1/search-index.sqlite3'
            with closing(sqlite3.connect(bound / index)) as db:
                db.execute('VACUUM')
            unchanged = root / 'unchanged'
            unchanged.mkdir()
            stage(workspace, unchanged, previous=bound)
            self.assertEqual((unchanged / index).read_bytes(), (bound / index).read_bytes())
            self.assertFalse(list(unchanged.rglob('*.zip')))

            # A prompt repair refreshes its ZIP, even with unchanged labels and images.
            (workspace / rows[multi]['source_path'] / 'SKILL.en.md').write_text('New prompt', encoding='utf-8')
            shutil.rmtree(workspace / rows[single]['source_path'])
            stage(workspace, update, previous=bound, refresh=[multi])
            after, updated = inventory(update)
            self.assertEqual(after, before)
            self.assertNotEqual(updated[multi]['sha256'], rows[multi]['sha256'])
            self.assertEqual(updated[single], rows[single])
            self.assertFalse((update / rows[single]['download']).exists())
            validate_package(update, official=True, indexes_only=True)
            with self.assertRaisesRegex(ValueError, 'Missing regular package file'):
                validate_package(update, official=True)

            # An older pinned inventory still works as the previous version.
            previous = root / 'old'
            previous.mkdir()
            shutil.copytree(initial / 'browse', previous / 'browse')
            write_json(previous / 'shards.json', {k: v for k, v in before.items() if k != 'repo_id'})
            migrated = root / 'migrated'
            migrated.mkdir()
            stage(workspace, migrated, previous=previous)
            self.assertEqual(inventory(migrated)[0], before)
            self.assertFalse((migrated / 'shards.json').exists())
            write_json(bound / current, {**before, 'repo_id': 'other/DesignX'})
            with self.assertRaisesRegex(ValueError, 'source'):
                validate_package(bound, official=True)
            write_json(bound / current, before)
            # Reject embedded routing even if the SQLite header matches the catalog.
            snapshot.catalog['_meta']['designx_item_sources'] = {multi: {'path': 'shards/2/catalog.json'}}
            write_json(bound / 'catalog.json', snapshot.catalog)
            (bound / 'search-index.sqlite3').unlink()
            copy_index(bound, read_snapshot(initial), snapshot.items)
            with self.assertRaisesRegex(ValueError, 'separate repository manifest'):
                validate_package(bound, official=True)


if __name__ == '__main__':
    if sys.argv[-1] == '--offline':
        ReleaseTest().exercise()
    else:
        unittest.main()

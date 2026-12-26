"""Exercise the remove-template script against an isolated author library."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import UUID


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "classify-design-figure/remove-template/scripts/remove_template.py"
ITEM = "tpl-0123456789abcdef0123"
TARGET = f"items/poster/{ITEM}"
NEIGHBOR = TARGET[:-1] + "4"


def catalog(*paths):
    children = list(paths)
    for facet in ("blue", "flat", "Shenzhen", "travel", "advertising", "event"):
        children = [{facet: children}]
    return {"_meta": {"schema_version": "5.0"}, "poster": children}


class RemoveTemplate(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="dx author ")
        self.addCleanup(tmp.cleanup)
        self.library = Path(tmp.name).resolve()
        self.catalog = self.library / "catalog.json"
        self.index = self.library / "search-index.sqlite3"
        self.log = self.library / "operations.json"
        self.asset = self.library / TARGET / "assets/reference.png"
        self.asset.parent.mkdir(parents=True)
        self.asset.write_bytes(b"original asset")
        self.catalog.write_bytes(json.dumps(catalog(TARGET, NEIGHBOR)).encode())
        self.history = {
            "base": {"repo_id": "AIXIO/DesignX", "revision": "a" * 40, "catalog_path": "catalog.json"},
            "operations": [{"op": "add", "item_id": ITEM, "path": TARGET, "round": 1,
                            "event_id": "00000000-0000-4000-8000-000000000001",
                            "timestamp": "2026-01-01T00:00:00Z"}],
        }
        self.log.write_bytes(json.dumps(self.history).encode())
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.executemany("INSERT INTO header VALUES (?, ?)", [
                ("schema_version", "designx-search-index-v1"),
                ("catalog_sha256", hashlib.sha256(self.catalog.read_bytes()).hexdigest()),
            ])
            db.execute("CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID")
            db.executemany("INSERT INTO templates VALUES (?, ?)",
                           [(TARGET, '{"title":"target"}'), (NEIGHBOR, '{"title":"neighbor"}')])

    def write_catalog(self, data):
        encoded = json.dumps(data).encode()
        self.catalog.write_bytes(encoded)
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("UPDATE header SET value = ? WHERE key = 'catalog_sha256'",
                       (hashlib.sha256(encoded).hexdigest(),))

    def invoke(self, item=ITEM, *flags, interpreter_args=()):
        command = [sys.executable, "-B", *interpreter_args, str(SCRIPT), item, "--library", str(self.library), *flags]
        return subprocess.run(command, cwd=self.library, capture_output=True, timeout=30)

    def snapshot(self):
        return [path.read_bytes() for path in (self.catalog, self.index, self.log, self.asset)]

    def check_result(self, result, status, item=ITEM):
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], status)
        self.assertEqual(data["item_id"], item)
        if status != "not-found":
            self.assertEqual(data["path"], TARGET)

    def test_remove_exact_id_and_repeat(self):
        self.check_result(self.invoke(), "removed")
        self.assertEqual(json.loads(self.catalog.read_bytes()), catalog(NEIGHBOR))
        with closing(sqlite3.connect(self.index)) as db:
            self.assertEqual(db.execute("SELECT path, document FROM templates").fetchall(),
                             [(NEIGHBOR, '{"title":"neighbor"}')])
            header = dict(db.execute("SELECT key, value FROM header"))
            self.assertEqual(header["catalog_sha256"], hashlib.sha256(self.catalog.read_bytes()).hexdigest())
        history = json.loads(self.log.read_bytes())
        event = history["operations"].pop()
        self.assertEqual(history, self.history)
        self.assertEqual((event["op"], event["item_id"], event["path"], event["round"]),
                         ("delete", ITEM, TARGET, 2))
        self.assertEqual(str(UUID(event["event_id"])), event["event_id"])
        self.assertNotEqual(event["event_id"], history["operations"][0]["event_id"])
        self.assertTrue(event["timestamp"].endswith("Z"))
        self.assertNotIn("published_at", event)
        self.assertEqual(self.asset.read_bytes(), b"original asset")
        after = self.snapshot()
        self.check_result(self.invoke(), "not-found")
        self.assertEqual(self.snapshot(), after)

    def test_preview_and_missing_id_are_read_only(self):
        before = self.snapshot()
        self.check_result(self.invoke(ITEM, "--dry-run"), "dry-run")
        self.assertEqual(self.snapshot(), before)
        missing = ITEM[:-1] + "5"
        self.check_result(self.invoke(missing), "not-found", missing)
        self.assertEqual(self.snapshot(), before)

    def test_unbound_author_library(self):
        self.log.write_bytes(b'{"base": {}, "operations": []}')
        self.check_result(self.invoke(), "removed")
        history = json.loads(self.log.read_bytes())
        self.assertEqual(history["base"], {})
        event, = history["operations"]
        self.assertEqual((event["op"], event["item_id"], event["round"]), ("delete", ITEM, 1))

    def test_only_removed_id_loses_its_source(self):
        data = catalog(TARGET, NEIGHBOR)
        other = NEIGHBOR.rsplit("/", 1)[1]
        source = {"repo_id": "AIXIO/DesignX", "revision": "a" * 40, "path": "catalog.json"}
        data["_meta"]["designx_source"] = dict(source, revision="b" * 40)
        data["_meta"]["designx_item_sources"] = {ITEM: source, other: source}
        self.write_catalog(data)
        self.check_result(self.invoke(), "removed")
        del data["_meta"]["designx_item_sources"][ITEM]
        self.assertEqual(json.loads(self.catalog.read_bytes())["_meta"], data["_meta"])

    def test_modelscope_sync_markers_are_unchanged(self):
        state = self.library / ".designx"
        state.mkdir()
        self.history["base"]["repo_id"] = "AIXIO/DesignX-MS"
        self.log.write_bytes(json.dumps(self.history).encode())
        markers = {}
        for rev, name in zip("abc", ("catalog-source.json", "sync-base.json", "upstream-source.json")):
            source = {"platform": "ms", "repo_id": "AIXIO/DesignX-MS", "revision": rev * 40, "path": "catalog.json"}
            markers[state / name] = json.dumps(source).encode()
            (state / name).write_bytes(markers[state / name])
        self.check_result(self.invoke(), "removed")
        self.assertEqual({path: path.read_bytes() for path in markers}, markers)
        self.assertEqual(json.loads(self.log.read_bytes())["base"], self.history["base"])

    def test_failed_index_install_restores_all_records(self):
        # Inject the failure only in the child process, after the catalog has been replaced.
        fail_install = """
import runpy, sys
from pathlib import Path
sys.argv.pop(0)
replace = Path.replace
def fail_once(source, target):
    if target == Path.cwd() / "search-index.sqlite3" and source.name == target.name:
        Path.replace = replace
        assert sys.argv[1] not in Path("catalog.json").read_text(encoding="utf-8")
        raise OSError("simulated index replacement failure")
    return replace(source, target)
Path.replace = fail_once
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        before = self.snapshot()
        result = self.invoke(interpreter_args=("-c", fail_install))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"simulated index replacement failure", result.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.library / ".designx/pull-rollback").exists())

    def check_rejected(self, item=ITEM):
        before = self.snapshot()
        self.assertNotEqual(self.invoke(item).returncode, 0)
        self.assertEqual(self.snapshot(), before)

    def test_reject_partial_id_and_path(self):
        for value in (ITEM[:-1], ITEM.upper(), TARGET):
            with self.subTest(value=value):
                self.check_rejected(value)

    def test_reject_duplicate_id_across_types(self):
        duplicate = f"items/banner/{ITEM}"
        data = catalog(TARGET, NEIGHBOR)
        data["banner"] = catalog(duplicate)["poster"]
        self.write_catalog(data)
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("INSERT INTO templates VALUES (?, ?)", (duplicate, "{}"))
        self.check_rejected()

    def test_reject_invalid_catalog(self):
        self.catalog.write_bytes(b'{"poster":')
        self.check_rejected()

    def test_reject_invalid_log(self):
        self.log.write_bytes(b'{"operations": null}')
        self.check_rejected()

    def test_reject_stale_index(self):
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("UPDATE header SET value = ? WHERE key = 'catalog_sha256'", ("0" * 64,))
        self.check_rejected()

    def test_reject_missing_unrelated_index_row(self):
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("DELETE FROM templates WHERE path = ?", (NEIGHBOR,))
        self.check_rejected()


if __name__ == "__main__":
    unittest.main()

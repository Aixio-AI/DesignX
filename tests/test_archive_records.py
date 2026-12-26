"""One offline archive transaction covers the template folders and all three local records."""
from contextlib import closing
from importlib.util import find_spec
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import UUID


ROOT = Path(__file__).resolve().parents[1]
CLASSIFIER = ROOT / "classify-design-figure"
SCRIPT = CLASSIFIER / "scripts/archive_template.py"
RECORDS = ("catalog.json", "search-index.sqlite3", "operations.json")


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


@unittest.skipUnless(find_spec("PIL"), "Requires Pillow")
class ArchiveRecordsTest(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        temp = TemporaryDirectory(prefix="DesignX local additions ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.library = self.root / "library"
        self.library.mkdir()
        self.catalog, self.index, self.log = [self.library / name for name in RECORDS]
        schema = (CLASSIFIER / "references/archive-schema.md").read_text(encoding="utf-8")
        self.record, self.example = map(json.loads, re.findall(r"\x60{3}json\n(.*?)\n\x60{3}", schema, re.S)[:2])
        save(self.catalog, {"_meta": self.example["_meta"]})
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.candidate = self.inputs / "candidate.json"
        save(self.candidate, self.record)
        self.skill = self.inputs / "SKILL.en.md"
        self.skill.write_text("Place the title above a single product.", encoding="utf-8")
        for color in ("blue", "red", "green"):
            Image.new("RGB", (10, 20), color).save(self.inputs / f"{color}.png")
        self.single = ["--record", self.candidate, "--asset", self.inputs / "green.png", "--english-skill", self.skill]
        self.batch = self.inputs / "batch.json"
        self.rows = [
            {"asset": "blue.png", "record": "candidate.json", "english_skill": "SKILL.en.md"},
            {"asset": "red.png", "record": self.record, "english_skill": "SKILL.en.md"},
            {"asset": "blue.png", "record": "candidate.json", "english_skill": "SKILL.en.md"},
        ]
        save(self.batch, self.rows)

    def run_cli(self, *args, error=None, intercept=None, legacy=False):
        cmd = [sys.executable, "-B", "-X", "utf8"]
        if intercept:
            cmd.extend(["-c", intercept])
        entry = [SCRIPT, "--library"] if legacy else [ROOT / "dx", "add", "--directory"]
        proc = subprocess.run([*cmd, *entry, self.library, *args], cwd=self.root, timeout=30,
                              capture_output=True, encoding="utf-8")
        self.assertNotIn("Traceback", proc.stderr)
        if error:
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn(error, proc.stderr)
            return
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def state(self):
        return {p.relative_to(self.library).as_posix(): p.read_bytes() for p in self.library.rglob("*")
                if p.is_file() and p.name != ".archive.lock"}

    def documents(self):
        with closing(sqlite3.connect(self.index.as_uri() + "?mode=ro", uri=True)) as db:
            header = dict(db.execute("SELECT key, value FROM header"))
            self.assertEqual(header["catalog_sha256"], hashlib.sha256(self.catalog.read_bytes()).hexdigest())
            self.assertEqual(header["schema_version"], "designx-search-index-v1")
            documents = dict(db.execute("SELECT path, document FROM templates"))
        # All jobs use the same example leaf. A matching header alone cannot prove path coverage.
        paths = read(self.catalog)[self.record["type"]]
        for label in (self.record["scenario"], self.record["purpose"], self.record["domain"],
                      self.record["subject"], self.record["visual_styles"][0], self.record["color_palettes"][0]):
            paths = paths[0][label]
        self.assertCountEqual(paths, documents.keys())
        return documents

    def test_batch_one_round_and_idempotent_retry(self):
        result = self.run_cli("--batch", self.batch)
        self.assertEqual((result["created"], result["duplicates"], result["round"]), (2, 1, 1))
        first, second, duplicate = result["results"]
        self.assertEqual(duplicate["skill_path"], first["skill_path"])
        log = read(self.log)
        self.assertEqual(log["base"], {})
        events = log["operations"]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["timestamp"], events[1]["timestamp"])
        self.assertTrue(events[0]["timestamp"].endswith("Z"))
        self.assertEqual(len({row["event_id"] for row in events}), 2)
        documents = self.documents()
        self.assertEqual(len(documents), 2)
        for event, item in zip(events, (first, second)):
            self.assertEqual(event["op"], "add")
            self.assertEqual(event["path"], item["skill_path"])
            self.assertEqual(event["item_id"], item["id"])
            self.assertEqual(event["round"], 1)
            self.assertEqual(str(UUID(event["event_id"])), item["event_id"])
            self.assertNotIn("published_at", event)
            self.assertEqual(json.loads(documents[event["path"]])["content"], self.record["content"])
            folder = self.library / event["path"]
            self.assertEqual((folder / "SKILL.en.md").read_bytes(), self.skill.read_bytes())
            metadata = read(folder / "metadata.json")
            self.assertEqual(metadata["id"], event["item_id"])
            asset, = metadata["reference_assets"]
            self.assertTrue((folder / "assets" / asset).is_file())
        before = self.state()
        retry = self.run_cli("--batch", self.batch)
        self.assertEqual((retry["created"], retry["duplicates"], retry["round"]), (0, 3, None))
        self.assertEqual(self.state(), before)
        single = self.run_cli(*self.single)
        self.assertEqual(single["round"], 2)
        self.assertEqual(read(self.log)["operations"][:2], events)
        self.assertEqual(set(self.documents()), {*documents, single["skill_path"]})

    def test_single_is_searchable_from_index_without_local_assets(self):
        self.record["content"] = "A portrait poster introducing the Riverside photometer."
        save(self.candidate, self.record)
        result = self.run_cli(*self.single)
        self.assertEqual(result["status"], "created")
        self.assertEqual(set(self.documents()), {result["skill_path"]})
        event, = read(self.log)["operations"]
        self.assertEqual((event["item_id"], event["path"]), (result["id"], result["skill_path"]))
        # These keywords occur only in the indexed content, outside the catalog labels.
        (self.library / "items").rename(self.root / "offline-items")
        found = subprocess.check_output(
            [sys.executable, "-B", "-X", "utf8", ROOT / "dx", "search", "Riverside photometer",
             "--directory", self.library, "--no-previews"], cwd=self.root, timeout=30)
        self.assertEqual([row["skill_path"] for row in json.loads(found)["results"]], [result["skill_path"]])

    def test_legacy_script_and_dx_add_recognize_each_others_templates(self):
        original = self.run_cli(*self.single, legacy=True)
        self.assertEqual(original["status"], "created")
        before = self.state()
        duplicate = self.run_cli(*self.single)
        self.assertEqual(duplicate["status"], "duplicate")
        self.assertEqual(duplicate["skill_path"], original["skill_path"])
        self.assertEqual(self.state(), before)

        renamed = self.inputs / "renamed.png"
        renamed.write_bytes((self.inputs / "green.png").read_bytes())
        self.rows[0]["asset"] = renamed.name
        save(self.batch, self.rows)
        result = self.run_cli("--batch", self.batch)
        self.assertEqual((result["created"], result["duplicates"]), (2, 1))
        self.assertEqual(result["results"][0]["skill_path"], original["skill_path"])
        self.assertEqual(len(self.documents()), 3)
        before = self.state()
        duplicate = self.run_cli("--asset", self.inputs / "red.png", "--record", self.candidate,
                                 "--english-skill", self.skill, legacy=True)
        self.assertEqual(duplicate["status"], "duplicate")
        self.assertEqual(duplicate["skill_path"], result["results"][1]["skill_path"])
        self.assertEqual(self.state(), before)

    def test_existing_index_keeps_inherited_rows_and_history(self):
        if __package__:
            from .test_search_regressions import make_index
        else:
            from test_search_regressions import make_index
        inherited = "items/poster/tpl-0123456789abcdef0123"
        save(self.catalog, self.example)
        make_index(self.library, {inherited: {"content": "upstream copy"}})
        original = self.documents()[inherited]
        base = {"repo_id": "AIXIO/DesignX-MS", "revision": "1" * 40, "catalog_path": "catalog.json"}
        history = [{"op": "delete", "item_id": "tpl-" + "c" * 20, "round": 1,
                    "published_at": "2026-01-01T00:00:00Z"}]
        save(self.log, {"base": base, "operations": history, "label": "author"})
        item = self.run_cli(*self.single)
        self.assertEqual(item["round"], 2)
        log = read(self.log)
        self.assertEqual(log["base"], base)
        self.assertEqual(log["operations"][:-1], history)
        self.assertEqual(log["label"], "author")
        self.assertEqual(self.documents()[inherited], original)
        self.assertFalse((self.library / inherited).exists())
        before = self.state()
        self.assertEqual(self.run_cli(*self.single)["status"], "duplicate")
        self.assertEqual(self.state(), before)

    def test_bootstrap_requires_complete_metadata(self):
        save(self.catalog, self.example)
        before = self.state()
        self.run_cli(*self.single, error="Restore search-index.sqlite3")
        self.assertEqual(self.state(), before)
        inherited = "items/poster/tpl-0123456789abcdef0123"
        folder = self.library / inherited
        folder.mkdir(parents=True)
        save(folder / "metadata.json", {"id": folder.name, "visual_styles": "wrong"})
        self.run_cli(*self.single, error="Cannot reconstruct a valid search document")
        save(folder / "metadata.json", {"id": folder.name, "content": "local item"})
        self.run_cli(*self.single)
        self.assertEqual(json.loads(self.documents()[inherited])["content"], "local item")
        self.assertEqual(len(read(self.log)["operations"]), 1)

    def test_pinned_source_does_not_reset_personal_history(self):
        marker = self.library / ".designx/catalog-source.json"
        marker.parent.mkdir()
        origin = {"repo_id": "someone/DesignX-dev", "revision": "2" * 40, "path": "catalog.json"}
        save(marker, origin)
        before = self.state()
        self.run_cli(*self.single, error="Restore the original operations.json")
        self.assertEqual(self.state(), before)
        origin["repo_id"] = "AIXIO/DesignX"
        save(marker, origin)
        self.run_cli(*self.single)
        self.assertEqual(read(self.log)["base"], {
            "repo_id": origin["repo_id"], "revision": origin["revision"], "catalog_path": origin["path"]})

    def test_bad_second_entry_writes_nothing(self):
        self.rows[1]["english_skill"] = "missing.md"
        save(self.batch, self.rows)
        before = self.state()
        self.run_cli("--batch", self.batch, error="readable UTF-8 Markdown")
        self.assertEqual(self.state(), before)

    def test_batch_reports_invalid_candidate_position_before_writing(self):
        self.rows[1]["record"]["vocabulary_decisions"] = [None]
        save(self.batch, self.rows)
        before = self.state()
        self.run_cli("--batch", self.batch, error="Batch entry 2:")
        self.assertEqual(self.state(), before)

    def test_modelscope_batch_keeps_related_pages_together(self):
        source = self.library / ".designx/catalog-source.json"
        source.parent.mkdir()
        save(source, {"platform": "ms", "repo_id": "AIXIO/DesignX-MS", "revision": "b" * 40, "path": "catalog.json"})
        pages = self.inputs / "booklet"
        pages.mkdir()
        for page, color in (("02.png", "red"), ("01.png", "blue")):
            (pages / page).write_bytes((self.inputs / f"{color}.png").read_bytes())
        save(self.batch, [dict(self.rows[0], asset="booklet"), self.rows[0]])
        result = self.run_cli("--batch", self.batch)
        self.assertEqual(result["created"], 2)
        multi, single = result["results"]
        self.assertEqual([multi["reference_asset_count"], single["reference_asset_count"]], [2, 1])
        folder = self.library / multi["skill_path"]
        names = read(folder / "metadata.json")["reference_assets"]
        self.assertEqual([(folder / "assets" / name).read_bytes() for name in names],
                         [(self.inputs / f"{color}.png").read_bytes() for color in ("blue", "red")])
        self.assertEqual(len(self.documents()), 2)
        self.assertEqual(read(self.log)["base"]["repo_id"], "AIXIO/DesignX-MS")
        self.assertEqual(len(read(self.log)["operations"]), 2)

    def test_bound_library_rejects_empty_log_base(self):
        source = self.library / ".designx/catalog-source.json"
        source.parent.mkdir()
        save(source, {"repo_id": "AIXIO/DesignX", "revision": "a" * 40, "path": "catalog.json"})
        save(self.log, {"base": {}, "operations": []})
        before = self.state()
        self.run_cli(*self.single, error="Restore the original operations.json")
        self.assertEqual(self.state(), before)

    def test_reject_unrelated_drift_and_inconsistent_log(self):
        self.run_cli(*self.single)
        original = self.catalog.read_bytes()
        self.catalog.write_bytes(original + b"\n")
        before = self.state()
        self.run_cli("--batch", self.batch, error="does not match")
        self.assertEqual(self.state(), before)
        self.catalog.write_bytes(original)
        history = read(self.log)
        event = history["operations"][0]
        event["path"] = "items/flyer/" + event["item_id"]
        save(self.log, history)
        before = self.state()
        self.run_cli("--batch", self.batch, error="Reconcile operations.json")
        self.assertEqual(self.state(), before)

    def test_reject_trigger_that_would_rewrite_inherited_metadata(self):
        self.run_cli(*self.single)
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("""CREATE TRIGGER overwrite AFTER INSERT ON templates
                          BEGIN UPDATE templates SET document='{}'; END""")
        before = self.state()
        self.run_cli("--batch", self.batch, error="unexpected triggers")
        self.assertEqual(self.state(), before)

    def test_final_record_failure_restores_everything(self):
        self.run_cli(*self.single)
        before = self.state()
        fail = """
import runpy, sys
from pathlib import Path
sys.argv.pop(0)
sys.path.insert(0, str(Path(sys.argv[0]).parent))
replace = Path.replace
def replace_once(src, dest):
    if dest == Path.cwd() / "library/operations.json" and src.name == dest.name:
        Path.replace = replace
        assert len(list(Path("library/items").glob("*/*/metadata.json"))) == 3
        raise OSError("injected log replacement error")
    return replace(src, dest)
Path.replace = replace_once
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        self.run_cli("--batch", self.batch, error="injected log replacement error", intercept=fail)
        self.assertEqual(self.state(), before)
        self.assertFalse((self.library / ".designx/pull-rollback").exists())
        self.assertEqual(len(list((self.library / "items").glob("*/*"))), 1)
        self.assertEqual(self.run_cli("--batch", self.batch)["round"], 2)


if __name__ == "__main__":
    unittest.main()

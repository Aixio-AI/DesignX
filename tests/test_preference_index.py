"""Record confirmed choices from a verified search index without downloading a template."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .test_search_regressions import make_index
else:
    from test_search_regressions import make_index


MEMORY = Path(__file__).resolve().parents[1] / "summarize-design-preferences/scripts/preference_memory.py"
SELECTED = "items/poster/tpl-" + "a" * 20
OTHER = "items/poster/tpl-" + "b" * 20
UNKNOWN = "items/poster/tpl-" + "c" * 20
DOCUMENT = {"visual_styles": ["Watercolor"], "color_palettes": ["Blue"], "structure": {"forms": ["hero_layout"]}}


class PreferenceIndexTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX preference index ")
        self.addCleanup(temp.cleanup)
        self.library = Path(temp.name).resolve()
        self.memory = self.library / ".designx-state/preferences.sqlite3"
        self.catalog = self.library / "catalog.json"
        self.index = self.library / "search-index.sqlite3"
        tree = [SELECTED, OTHER]
        for label in ("Blue", "Watercolor", "Coffee", "Beverages", "Promotion", "Event"):
            tree = [{label: tree}]
        self.catalog.write_bytes(json.dumps({"_meta": {"schema_version": "5.0"}, "Poster": tree}).encode())
        make_index(self.library, {SELECTED: DOCUMENT, OTHER: DOCUMENT})

    def cli(self, command, *args, reject=False, purpose="Promotion"):
        proc = subprocess.run(
            [sys.executable, "-B", "-S", "-X", "utf8", MEMORY, "--library", self.library, "--db", self.memory,
             command, "--type", "Poster", "--scenario", "Event", "--purpose", purpose, *args],
            cwd=self.library, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, 1 if reject else 0, proc.stderr)
        if reject:
            self.assertIn("Preference memory:", proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            return
        return json.loads(proc.stdout)

    def record(self, event, path=SELECTED, *, reject=False, purpose="Promotion"):
        return self.cli("record", "--event-id", event, "--template-path", path,
                        "--trait", "typography=Serif", reject=reject, purpose=purpose)

    def stored_summaries(self):
        with closing(sqlite3.connect(self.memory)) as db:
            return {purpose: json.loads(data) for purpose, data in db.execute(
                "SELECT purpose_key, summary_json FROM designx_preference_summaries "
                "WHERE type_key='poster' AND scenario_key='event'")}

    def test_indexed_traits_and_idempotent_retry_without_download(self):
        first = self.record("pick")
        self.assertTrue(first["recorded"])
        self.assertEqual(first["traits"], {
            "visual_style": [{"value": "Watercolor", "count": 1}],
            "color_palette": [{"value": "Blue", "count": 1}],
            "layout": [{"value": "hero_layout", "count": 1}],
            "typography": [{"value": "Serif", "count": 1}],
        })
        self.assertFalse(self.record("pick")["recorded"])
        summary = self.cli("read")
        self.assertEqual(summary["selection_count"], 1)
        self.assertEqual(summary["templates"], [{"template_path": SELECTED, "count": 1}])
        self.assertEqual(summary["traits"], first["traits"])
        self.assertFalse((self.library / "items").exists())

    def test_summaries_saved_on_selection_and_read_without_library(self):
        first = self.record("pick")
        self.assertEqual(self.stored_summaries()["promotion"]["traits"], first["traits"])
        self.record("second", OTHER, purpose="Invitation")
        self.index.unlink()
        self.catalog.unlink()
        self.assertFalse(self.record("second", OTHER, purpose="Invitation")["recorded"])
        saved = self.stored_summaries()
        self.assertEqual({p: s["selection_count"] for p, s in saved.items()},
                         {"promotion": 1, "invitation": 1, "": 2})
        self.assertEqual(self.cli("read")["templates"], first["templates"])
        broader = self.cli("read", purpose="Announcement")
        self.assertEqual(broader["scope"], "same_scenario")
        self.assertEqual(broader["context"]["purpose"], "Announcement")
        self.assertEqual(broader["traits"], saved[""]["traits"])
        self.assertEqual(broader["traits"]["visual_style"], [{"value": "Watercolor", "count": 2}])

    def test_legacy_history_remains_readable_and_is_included_on_next_choice(self):
        self.record("previous")
        with closing(sqlite3.connect(self.memory)) as db, db:
            db.execute("DROP TABLE designx_preference_summaries")
        self.assertEqual(self.cli("read")["selection_count"], 1)
        self.record("next", OTHER)
        self.assertEqual(self.stored_summaries()["promotion"]["selection_count"], 2)
        with closing(sqlite3.connect(self.memory)) as db, db:
            db.execute("INSERT INTO designx_preference_choices "
                       "(event_id,type_key,scenario_key,purpose_key,template_path,traits_json) "
                       "VALUES ('old_client','poster','event','promotion',?,'{}')", (SELECTED,))
        self.assertEqual(self.cli("read")["selection_count"], 3)

    def test_summary_failure_rolls_back_the_new_choice(self):
        self.record("first")
        with closing(sqlite3.connect(self.memory)) as db, db:
            db.execute("CREATE TRIGGER simulate_failure BEFORE INSERT ON designx_preference_summaries "
                       "WHEN NEW.purpose_key = '' BEGIN SELECT RAISE(ABORT, 'test failure'); END")
        self.record("interrupted", OTHER, reject=True)
        self.assertEqual(self.cli("read")["selection_count"], 1)
        self.assertEqual(self.stored_summaries()["promotion"]["selection_count"], 1)

    def test_invalid_index_or_unknown_selection_never_records(self):
        self.record("unknown", UNKNOWN, reject=True)
        original = self.catalog.read_bytes()
        self.catalog.write_bytes(original + b"\n")
        self.record("stale", reject=True)
        self.catalog.write_bytes(original)
        # The selected row itself is present in both coverage failures.
        with closing(sqlite3.connect(self.index)) as db, db:
            db.execute("DELETE FROM templates WHERE path=?", (OTHER,))
        self.record("missing_path", reject=True)
        with closing(sqlite3.connect(self.index)) as db, db:
            db.executemany("INSERT INTO templates VALUES(?,?)", [(p, json.dumps(DOCUMENT)) for p in (OTHER, UNKNOWN)])
        self.record("extra_path", reject=True)
        self.index.unlink()
        self.record("missing_index", reject=True)
        self.assertEqual(self.cli("read")["selection_count"], 0)

    def test_invalid_index_rows_cannot_be_rescued_by_explicit_traits(self):
        for event, document in (
            ("bad_json", "{"),
            ("bad_tags", json.dumps(dict(DOCUMENT, visual_styles="Blue"))),
            ("bad_structure", json.dumps(dict(DOCUMENT, structure="hero_layout"))),
            ("bad_forms", json.dumps(dict(DOCUMENT, structure={"forms": [1]}))),
            ("no_traits", json.dumps({"content": "Coffee", "visual_styles": [" "]})),
            ("wrong_id", json.dumps(dict(DOCUMENT, id=Path(OTHER).name))),
        ):
            with self.subTest(event=event):
                with closing(sqlite3.connect(self.index)) as db, db:
                    db.execute("UPDATE templates SET document=? WHERE path=?", (document, SELECTED))
                self.record(event, reject=True)
        self.assertEqual(self.cli("read")["selection_count"], 0)

    def test_local_traits_win_but_mismatched_local_id_blocks_fallback(self):
        folder = self.library / SELECTED
        folder.mkdir(parents=True)
        skill = folder / "SKILL.en.md"
        skill.write_text("Reference", encoding="utf-8")
        metadata = folder / "metadata.json"
        metadata.write_bytes(json.dumps({"id": folder.name, "visual_styles": ["Local"]}).encode())
        result = self.record("local")
        self.assertEqual(result["traits"]["visual_style"], [{"value": "Local", "count": 1}])
        self.assertNotIn("color_palette", result["traits"])
        metadata.write_bytes(json.dumps({"id": Path(OTHER).name}).encode())
        self.record("mismatch", reject=True)
        skill.unlink()
        self.record("incomplete", reject=True)
        self.assertEqual(self.cli("read")["selection_count"], 1)


if __name__ == "__main__":
    unittest.main()

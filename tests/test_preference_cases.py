"""Exercise the optional case history using only a temporary private preference database."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "summarize-design-preferences/scripts"
sys.path.insert(0, str(SCRIPTS))
from preference_memory import load_cases


CHOSEN = "items/poster/tpl-" + "a" * 20
OTHER = "items/poster/tpl-" + "b" * 20
CONTEXT = {"type": "Poster", "scenario": "Event", "purpose": "Promotion"}


class PreferenceCasesTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX choices ")
        self.addCleanup(temp.cleanup)
        self.library = Path(temp.name).resolve()
        self.database = self.library / ".designx-state/preferences.sqlite3"
        for selected in (CHOSEN, OTHER):
            folder = self.library / selected
            folder.mkdir(parents=True)
            metadata = {"id": folder.name, "visual_styles": ["Watercolor"], "color_palettes": ["Blue"],
                        "structure": {"forms": ["hero_layout"]}}
            (folder / "metadata.json").write_bytes(json.dumps(metadata).encode())
            (folder / "SKILL.en.md").write_text("Local reference", encoding="utf-8")

    def cli(self, *args, stdin=None, error=None):
        proc = subprocess.run(
            [sys.executable, "-B", "-S", SCRIPTS / "preference_memory.py", "--db", self.database,
             "--library", self.library, *args], input=stdin, capture_output=True, cwd=self.library, timeout=30)
        message = proc.stderr.decode("utf-8", errors="replace")
        self.assertEqual(proc.returncode, 1 if error else 0, message)
        if error:
            self.assertIn(error, message)
            self.assertNotIn("Traceback", message)
            return
        return json.loads(proc.stdout)

    def pick(self, event, selection, *args, path=CHOSEN, error=None):
        return self.cli("record", "--template-path", path, "--event-id", event, "--selection", "-", *args,
                        stdin=json.dumps(selection, ensure_ascii=False).encode("utf-8-sig"), error=error)

    def summary(self, scenario="Event"):
        return self.cli("read", "--type", "Poster", "--scenario", scenario, "--purpose", "Promotion")

    def test_shown_order_profiles_and_forced_facet_survive_retry(self):
        context = dict(CONTEXT, domain="Travel", subject="深圳", aspect_ratio="4:5", audience="Visitors",
                       language="中文", page_count=2, copy_length="short", forced_facets=["color_palette"])
        selected = {
            "id": Path(CHOSEN).name, "traits": {"visual_style": ["Watercolor", "Print"]},
            "features": {
                "layout": {"tags": ["Grid"], "order": ["Title", "Body"], "boxes": {"title": [0, 0, 0.8, 0.1]}},
                "imagery": {"description": "手绘城市轮廓"},
                "color_palette": {"colors": {"accent": "#12abef"}},
            },
        }
        shown = [{"id": OTHER, "traits": {"layout": ["Split"]}}, selected,
                 {"id": "tpl-" + "c" * 20, "features": {"imagery": {"ratios": {"photo": 0.3}}}}]
        payload = {"context": context, "shown": shown}
        first = self.pick("choice", payload, "--type", "poster", "--trait", "typography=Serif",
                          "--trait", "visual_style=WATERCOLOR")
        self.assertTrue(first["recorded"])
        self.assertEqual(first["facet_counts"], {"layout": 1, "visual_style": 1, "typography": 1, "imagery": 1})
        self.assertNotIn("color_palette", first["traits"])
        self.assertEqual(sum(x["count"] for x in first["traits"]["visual_style"]), 2)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE designx_preference_choices SET recorded_at='2019-04-15 12:20:30'")
        self.assertFalse(self.pick("choice", payload)["recorded"])
        self.pick("choice", {"context": CONTEXT}, path=OTHER, error="different choice")
        case, = load_cases(self.database, {"type": "POSTER"})
        self.assertEqual(case["context"], context)
        self.assertEqual(case["recorded_at"], "2019-04-15 12:20:30")
        self.assertEqual(case["displayed_profile"]["layout"]["tags"], ["grid"])
        self.assertNotIn("typography", case["displayed_profile"])
        self.assertEqual((case["id"], case["position"]), (CHOSEN, 2))
        profile = case["profile"]
        self.assertEqual(profile["visual_style"]["tags"], ["print", "watercolor"])
        self.assertEqual(profile["layout"]["tags"], ["grid", "hero_layout"])
        self.assertEqual(profile["layout"]["order"], ["title", "body"])
        self.assertEqual(profile["layout"]["boxes"]["title"], [0, 0, 0.8, 0.1])
        self.assertEqual(profile["typography"]["tags"], ["serif"])
        self.assertEqual(profile["color_palette"], {"tags": ["blue"], "colors": {"accent": "#12ABEF"}})
        self.assertEqual(profile["imagery"]["description"], "手绘城市轮廓")
        self.assertEqual(case["alternatives"], [{"layout": {"tags": ["split"]}},
                                                {"imagery": {"ratios": {"photo": 0.3}}}])
        with closing(sqlite3.connect(self.database)) as db:
            saved, = db.execute("SELECT shown_json FROM designx_preference_cases").fetchone()
        self.assertEqual([row["id"] for row in json.loads(saved)], [row["id"] for row in shown])

    def test_direct_and_single_item_choices_and_type_scope(self):
        self.assertEqual(load_cases(self.database, CONTEXT), [])
        self.assertFalse(self.database.exists())
        self.pick("direct", {"context": CONTEXT})
        self.pick("other_type", {"context": dict(CONTEXT, type="Banner")})
        selection = self.library / "选择.json"
        payload = {"context": dict(CONTEXT, scenario="Retail"),
                   "shown": [{"id": OTHER, "features": {"layout": {"points": {"logo": [0.9, 0.1]}}}}]}
        selection.write_bytes(json.dumps(payload).encode("utf-8-sig"))
        self.cli("record", "--selection", selection, "--template-path", OTHER, "--event-id", "one")
        newest, oldest = load_cases(self.database, CONTEXT)
        self.assertEqual((newest["id"], newest["position"], newest["alternatives"]), (OTHER, 1, []))
        self.assertEqual(newest["profile"]["layout"]["points"], {"logo": [0.9, 0.1]})
        self.assertEqual(newest["displayed_profile"], {"layout": {"points": {"logo": [0.9, 0.1]}}})
        self.assertIsNone(oldest["displayed_profile"])
        self.assertRegex(oldest["recorded_at"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertEqual((oldest["id"], oldest["position"], oldest["alternatives"]), (CHOSEN, None, []))
        summary = self.summary("Invitation")
        self.assertEqual((summary["scope"], summary["selection_count"]), ("same_type", 2))
        self.assertEqual(summary["facet_counts"]["layout"], 2)
        self.assertEqual(self.summary()["selection_count"], 1)

    def test_legacy_database_read_is_unchanged_and_next_write_keeps_old_events(self):
        self.cli("record", "--type", "Poster", "--scenario", "Event", "--purpose", "Promotion",
                 "--event-id", "old", "--template-path", CHOSEN)
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("DROP TABLE designx_preference_cases")
            db.execute("DROP TABLE designx_preference_summaries")
            db.execute("UPDATE designx_preference_choices SET recorded_at='2020-01-01 00:00:00', traits_json=?",
                       (json.dumps({"layout": ["hero_layout"], "typography": [f"font{i}" for i in range(40)]}),))
        before = self.database.read_bytes()
        previous, = load_cases(self.database, CONTEXT)
        self.assertEqual(previous["context"], {name: value.lower() for name, value in CONTEXT.items()})
        self.assertEqual(previous["profile"]["layout"], {"tags": ["hero_layout"]})
        self.assertIsNone(previous["position"])
        self.assertIsNone(previous["displayed_profile"])
        self.assertEqual(previous["recorded_at"], "2020-01-01 00:00:00")
        self.assertEqual(len(previous["profile"]["typography"]["tags"]), 32)
        self.assertEqual(len(self.summary()["traits"]["typography"]), 40)
        self.assertEqual(self.database.read_bytes(), before)
        self.pick("new", {"context": CONTEXT}, path=OTHER)
        current, old = load_cases(self.database, CONTEXT)
        self.assertEqual(current["id"], OTHER)
        self.assertEqual(old, previous)
        self.assertEqual(self.summary()["selection_count"], 2)

    def test_undated_legacy_choices_stay_undated_after_upgrade(self):
        self.pick("legacy", {"context": CONTEXT})
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("DROP TABLE designx_preference_cases")
            db.execute("DROP INDEX designx_preference_choices_history")
            db.execute("ALTER TABLE designx_preference_choices RENAME COLUMN recorded_at TO unused_time")
        before = self.database.read_bytes()
        self.assertIsNone(load_cases(self.database, CONTEXT)[0]["recorded_at"])
        self.assertEqual(self.database.read_bytes(), before)
        self.pick("new", {"context": CONTEXT}, path=OTHER)
        newest, old = load_cases(self.database, CONTEXT)
        self.assertIsNotNone(newest["recorded_at"])
        self.assertIsNone(old["recorded_at"])

    def test_bad_selection_is_rejected_before_private_storage_is_created(self):
        self.pick("conflict", {"context": CONTEXT}, "--scenario", "Retail", error="conflicts")
        for shown, error in (
            ([], "1 to 10"),
            ([{"id": f"tpl-{i}"} for i in range(11)], "1 to 10"),
            ([{"id": OTHER}], "include the selected"),
            ([{"id": CHOSEN}, {"id": Path(CHOSEN).name.upper()}], "Duplicate"),
            ([{"id": CHOSEN}, {"id": "../bad"}], "Invalid template"),
            ([{"id": CHOSEN}, {"id": OTHER, "features": {"layout": {"points": {"logo": [2, 0]}}}}],
             "shown template 2"),
        ):
            with self.subTest(error=error):
                self.pick("invalid", {"context": CONTEXT, "shown": shown}, error=error)
        self.assertFalse(self.database.exists())

    def test_type_summary_failure_rolls_back_details_and_choice(self):
        self.pick("first", {"context": CONTEXT})
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("CREATE TRIGGER stop BEFORE INSERT ON designx_preference_summaries "
                       "WHEN NEW.scenario_key='' BEGIN SELECT RAISE(ABORT, 'stop saving'); END")
        self.pick("second", {"context": CONTEXT}, path=OTHER, error="stop saving")
        self.assertEqual(self.summary()["selection_count"], 1)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT event_id FROM designx_preference_cases").fetchall(), [("first",)])
            self.assertEqual(db.execute("SELECT event_id FROM designx_preference_choices").fetchall(), [("first",)])


if __name__ == "__main__":
    unittest.main()

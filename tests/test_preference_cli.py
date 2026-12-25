"""Exercise both dx preference entry points with isolated users and local templates."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


DX = Path(__file__).resolve().parents[1] / "dx"
CONTEXT = {"type": "Poster", "scenario": "Retail", "purpose": "Launch", "subject": "柠檬汽水"}


def pool(start, blue):
    return {"context": CONTEXT, "request_ranked": [
        {"id": f"items/poster/tpl-{start + i:020x}", "full_match": True,
         "traits": {"color_palette": ["Blue" if i == blue else "Red"]}}
        for i in range(12)
    ]}


class PreferenceCliTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX CLI ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.library = self.root / "library"
        self.db = self.root / "user-a/choices.sqlite3"

    def dx(self, *args, payload=None, reject=False):
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        proc = subprocess.run(
            [sys.executable, "-B", "-S", DX, *args], cwd=self.root,
            env=dict(os.environ, DESIGNX_PREFERENCE_DB=str(self.db)),
            input=data, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 2 if reject else 0, proc.stderr.decode("utf-8", errors="replace"))
        if reject:
            self.assertIn(b"--request-only", proc.stderr)
            return
        return json.loads(proc.stdout)

    def test_init_state_prepares_private_files_without_creating_a_database(self):
        self.db = self.root / ".designx-state/preferences.sqlite3"
        state = self.db.parent
        self.assertFalse(state.exists())
        self.assertEqual(self.dx("preferences", "init-state"), {"state_dir": str(state)})
        self.assertEqual(list(state.iterdir()), [])
        if os.name != "nt":
            self.assertEqual(state.stat().st_mode & 0o077, 0)

        source = state / "reviewed.json"
        source.write_text(json.dumps(pool(0, 3)), encoding="utf-8")
        self.assertEqual(self.dx("preferences", "init-state"), {"state_dir": str(state)})
        self.assertEqual(self.dx("recommend", "--input", source)["request_count"], 10)
        self.assertEqual(list(state.iterdir()), [source])

    def test_init_state_does_not_replace_a_file_or_fall_back_to_cwd(self):
        state = self.root / ".designx-state"
        state.write_bytes(b"existing file")
        proc = subprocess.run(
            [sys.executable, "-B", "-S", DX, "preferences", "--db", state / "preferences.sqlite3", "init-state"],
            cwd=self.root, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 1)
        self.assertFalse(proc.stdout)
        self.assertEqual(state.read_bytes(), b"existing file")
        self.assertEqual(list(self.root.iterdir()), [state])

    def confirm(self):
        first = self.dx("recommend", payload=pool(0, 3))
        self.assertEqual(first["preference_count"], 0)
        self.assertFalse(self.db.parent.exists())
        chosen = first["recommendations"][3]["id"]
        folder = self.library / chosen
        folder.mkdir(parents=True)
        (folder / "metadata.json").write_bytes(json.dumps({"id": folder.name, "color_palettes": ["Blue"]}).encode())
        (folder / "SKILL.en.md").write_text("Example", encoding="utf-8")
        saved = self.dx("preferences", "--library", self.library, "record", "--event-id", "private-choice",
                        "--template-path", chosen, "--selection", "-", payload=first["selection"])
        self.assertTrue(saved["recorded"])
        return chosen

    def test_confirmation_transfers_to_new_ids_while_preserving_the_first_six(self):
        chosen = self.confirm()
        summary = self.dx("preferences", "read", "--type", "Poster", "--scenario", "Retail", "--purpose", "Launch")
        self.assertEqual(summary["templates"], [{"template_path": chosen, "count": 1}])
        request = pool(100, 11)
        ids = [row["id"] for row in request["request_ranked"]]
        source = self.root / "新请求.json"
        source.write_bytes(json.dumps(request, ensure_ascii=False).encode())
        before = self.db.read_bytes()
        ranked = self.dx("recommend", "--input", source)
        rows = ranked["recommendations"]
        self.assertEqual([r["id"] for r in rows[:6]], ids[:6])
        self.assertTrue(all(r["basis"] == "request" for r in rows[:6]))
        self.assertEqual([r["id"] for r in rows if r["basis"] == "request-and-preference"], [ids[11]])
        self.assertNotIn(chosen, json.dumps(ranked))
        self.assertNotIn("private-choice", json.dumps(ranked))
        plain = self.dx("recommend", "--request-only", payload=request)
        self.assertEqual([r["id"] for r in plain["recommendations"]], ids[:10])
        self.assertEqual(plain["preference_count"], 0)
        other = self.root / "user-b/choices.sqlite3"
        self.assertEqual(self.dx("recommend", "--db", other, payload=request), plain)
        self.assertFalse(other.parent.exists())
        self.assertEqual(self.db.read_bytes(), before)

    def test_request_only_skips_storage_and_rejects_history_options(self):
        self.db.mkdir(parents=True)  # Directories cannot be opened as private databases.
        request = dict(pool(100, 11), preference_summary={"invalid": True})
        self.assertEqual(self.dx("recommend", "--request-only", payload=request)["preference_count"], 0)
        for flags in (("--db", self.db), ("--neighbor-terms",)):
            self.dx("recommend", "--request-only", *flags, payload=request, reject=True)

    def test_half_life_changes_ranking_without_changing_the_saved_choice(self):
        self.confirm()
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE designx_preference_choices SET recorded_at=datetime('now', '-60 days')")
        before = self.db.read_bytes()
        request = dict(pool(200, 11), half_life_days=1)
        for days, expected in (("1", 0), ("365", 1)):
            result = self.dx("recommend", "--half-life-days", days, payload=request)
            self.assertEqual(result["preference_count"], expected)
        self.assertEqual(self.db.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()

"""Scenario, time, exposure and end-to-end ranking checks with synthetic local choices."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "classify-design-figure/scripts"
sys.path.insert(0, str(SCRIPTS))
from compose_recommendations import compose_recommendations
from preference_model import (context_similarity, nearest_cases, normalize_context, preference_scores,
                              recency_weight, semantic_lookup)


NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
BRIEF = dict(type="Poster", scenario="Retail", purpose="Launch", domain="Electronics",
             subject="Earphones", aspect_ratio="9:16")
RED = {"color_palette": {"tags": ["red"]}}
BLUE = {"color_palette": {"tags": ["blue"]}}
PALETTES = {"a": BLUE, "b": RED}


def example(chosen=BLUE, other=RED, *, brief=BRIEF, age=0, item="poster"):
    return dict(id=item, context=brief, profile=chosen, alternatives=[other], position=1,
                recorded_at=(NOW - timedelta(days=age)).strftime("%Y-%m-%d %H:%M:%S"))


def rank(cases, *, context=BRIEF, profiles=PALETTES, **args):
    return preference_scores(context, profiles, cases, now=NOW, **args)


class LocalModelTest(unittest.TestCase):
    def test_context_and_semantic_comparisons(self):
        partial = dict(BRIEF, subject="Phone")
        semantics = semantic_lookup([dict(field="subject", a="phone", b="earphones", score=.6)])
        self.assertAlmostEqual(context_similarity(BRIEF, partial, semantics), .94)
        self.assertAlmostEqual(context_similarity(BRIEF, partial), .85)
        self.assertEqual(context_similarity(BRIEF, dict(BRIEF, type="Banner")), 0)
        self.assertAlmostEqual(context_similarity(BRIEF, {"type": "Poster"}), .20)
        self.assertEqual(context_similarity({"type": "Poster", "scenario": "Retail"}, partial), 1)
        self.assertEqual(normalize_context(dict(BRIEF, aspect_ratio="1080:1920")), BRIEF)
        for value in (dict(BRIEF, raw_message="secret"), dict(BRIEF, page_count=True),
                      dict(BRIEF, forced_facets=["unknown"]), dict(BRIEF, aspect_ratio="bad")):
            with self.assertRaises(ValueError):
                normalize_context(value)
        with self.assertRaises(ValueError):
            semantic_lookup([dict(field="subject", a="a", b="b", score=float("nan"))])

    def test_same_attribute_across_different_ids_more_evidence_over_time(self):
        cases = [example(item=str(i)) for i in range(50)]
        scores = []
        for n in (1, 5, 10, 50):
            score, evidence, slots = rank(cases[:n])
            scores.append(score["a"])
            self.assertNotIn("b", score)
            self.assertEqual(evidence["a"]["facets"]["color_palette"]["cases"], n)
            self.assertEqual(slots, min(4, n))
        self.assertEqual(sorted(set(scores)), scores)
        self.assertLess(scores[-1], 1)
        self.assertEqual(rank([]), ({}, {}, 0))

    def test_relative_time_half_life_and_clock_skew(self):
        for age, expected in ((0, 1), (90, .5), (180, .25), (-1, 1)):
            self.assertAlmostEqual(recency_weight(example(age=age)["recorded_at"], NOW), expected)
        self.assertEqual(recency_weight("2025-12-02T00:00:00Z", NOW, 30), .5)
        self.assertLess(recency_weight(None, NOW), 1)
        for invalid in (0, float("nan"), True, -2):
            with self.assertRaises(ValueError):
                recency_weight(example()["recorded_at"], NOW, invalid)
        recent = example()
        old = example(RED, BLUE, age=180)
        self.assertEqual(set(rank([recent, old])[0]), {"a"})
        self.assertFalse(rank([recent, example(RED, BLUE)])[0])
        self.assertAlmostEqual(rank([old])[1]["b"]["facets"]["color_palette"]["support"], .25)
        self.assertFalse(rank([old], half_life_days=30)[0])

    def test_scene_switch_and_long_term_tail(self):
        concert = dict(BRIEF, scenario="Festival", purpose="Invitation", domain="Music", subject="Rock")
        cases = [example(), example(RED, BLUE, brief=concert)] * 7
        self.assertEqual(set(rank(cases)[0]), {"a"})
        self.assertEqual(set(rank(cases, context=concert)[0]), {"b"})
        self.assertLessEqual(sum(w for w, _ in nearest_cases(BRIEF, cases, now=NOW)), 12)
        self.assertEqual(rank(cases)[0], rank(cases[::-1])[0])
        weak = dict(example(RED, BLUE), alternatives=[], position=None)
        score, _, slots = rank([example()] + [weak] * 200)
        self.assertGreater(score["a"], score.get("b", 0))
        self.assertEqual(slots, 1)

    def test_older_cases_beyond_ten_can_break_a_neighborhood_tie(self):
        recent = [example(), example(RED, BLUE)] * 5
        self.assertFalse(rank(recent)[0])
        history = [example(age=90, item=f"distinct-{i}") for i in range(12)]
        scores, why, _ = rank(recent + history)
        self.assertEqual(set(scores), {"a"})
        self.assertEqual(why["a"]["facets"]["color_palette"]["cases"], 22)
        older = [example(age=180, item=f"distinct-{i}") for i in range(12)]
        self.assertGreater(scores["a"], rank(recent + older)[0]["a"])

    def test_ten_centered_choices_convey_no_centering_bonus(self):
        centered = {"layout": {"tags": ["centered"]}}
        selected = {"layout": {"tags": ["centered", "hero"]}}
        others = [{"layout": {"tags": ["centered", f"style-{i}"]}} for i in range(9)]
        decision = dict(example(selected), alternatives=others)
        self.assertFalse(rank([decision] * 20, profiles={"new": centered})[0])
        varied = dict(decision, alternatives=[{"layout": {"tags": ["split"]}}] * 9)
        self.assertEqual(set(rank([varied], profiles={"new": centered})[0]), {"new"})

    def test_no_bonus_for_invariant_imposed_missing_or_post_selection_traits(self):
        forced = dict(BRIEF, forced_facets=["color_palette"])
        for case in (example(BLUE, BLUE), example(BLUE, {}), example(brief=forced),
                     dict(example(), alternatives=[]), dict(example(), displayed_profile=RED),
                     dict(example(), displayed_profile={})):
            self.assertEqual(rank([case]), ({}, {}, 0))
        self.assertFalse(rank([example()], context=forced)[0])
        equal = dict(example(), alternatives=[BLUE] * 9)
        almost = dict(example(), alternatives=[BLUE] * 8 + [RED])
        rare = dict(example(), alternatives=[RED] * 9)
        self.assertLess(rank([almost] * 5)[0]["a"], rank([rare] * 5)[0]["a"])
        self.assertEqual(rank([equal] * 50 + [rare]), rank([rare]))

    def test_multi_attribute_and_textual_semantics(self):
        preferred = {"layout": {"points": {"hero": [.5, .5]}, "ratios": {"space": .55}},
                     "typography": {"description": "bold title"}}
        opposite = {"layout": {"points": {"hero": [.1, .1]}, "ratios": {"space": .05}},
                    "typography": {"description": "thin serif"}}
        new = {"layout": {"points": {"hero": [.5, .52]}, "ratios": {"space": .53}},
               "typography": {"description": "大号粗体标题"}}
        matching = semantic_lookup([dict(field="typography", a="大号粗体标题", b=b, score=s)
                                    for b, s in (("bold title", .9), ("thin serif", 0))])
        _, why, _ = rank([example(preferred, opposite)] * 3,
                         profiles={"another": new, "opposite": opposite}, semantic=matching)
        self.assertEqual(set(why["another"]["facets"]), {"typography", "layout"})
        self.assertNotIn("opposite", why)


def brief_pool():
    rows = [dict(id=f"items/poster/tpl-{n:020x}", full_match=True,
                 features=RED if n < 11 else BLUE) for n in range(16)]
    return {"context": BRIEF, "request_ranked": rows}


class ComposerTest(unittest.TestCase):
    def compose(self, pool, cases):
        with patch("compose_recommendations._load_history", return_value=cases), \
                patch("preference_model.datetime", wraps=datetime) as clock:
            clock.now.return_value = NOW
            return compose_recommendations(pool, database=Path("unused"))

    def test_lock_six_eligibility_and_stable_identity(self):
        pool = brief_pool()
        rows = pool["request_ranked"]
        rows[11]["preference_eligible"] = False
        rows.append(dict(rows[1], id=Path(rows[1]["id"]).name.upper()))
        pool["shown_ids"] = [Path(rows[15]["id"]).name]
        out = self.compose(pool, [example()] * 8)
        items = [r["id"] for r in out["recommendations"]]
        self.assertEqual(items, [rows[i]["id"] for i in [0, 1, 2, 3, 4, 5, 6, 12, 13, 14]])
        self.assertEqual(out["preference_count"], 3)
        self.assertEqual(items, [s["id"] for s in out["selection"]["shown"]])
        self.assertEqual(len(out["shown_ids"]), 11)
        self.assertEqual(out["recommend_again_option"]["number"], 11)
        self.assertEqual(out["original_option"]["number"], 12)
        small = self.compose(dict(pool, limit=4), [example()] * 10)
        self.assertEqual(small["preference_count"], 0)
        self.assertEqual(small["request_count"], 4)
        self.assertEqual(len(small["selection"]["shown"]), 4)

    def test_no_demotion_of_full_matches_or_recycling(self):
        pool = brief_pool()
        for row in pool["request_ranked"][10:]:
            row["full_match"] = False
        first = self.compose(pool, [example()] * 8)
        self.assertEqual(first["preference_count"], 0)
        self.assertTrue(all(r["full_match"] for r in first["recommendations"]))
        again = self.compose(dict(pool, shown_ids=first["shown_ids"]), [example()] * 8)
        self.assertEqual(len(again["recommendations"]), 6)
        self.assertFalse(set(first["shown_ids"]) & {r["id"] for r in again["recommendations"]})

    def test_legacy_favorite_cannot_displace_the_tenth_exact_match(self):
        pool = brief_pool()
        rows = pool["request_ranked"][:11]
        rows[-1]["full_match"] = False
        result = compose_recommendations({
            "request_ranked": rows,
            "preference_summary": {"selection_count": 100, "traits": {},
                                   "templates": [{"template_path": rows[-1]["id"], "count": 100}]},
        })
        self.assertEqual([r["id"] for r in result["recommendations"]], [r["id"] for r in rows[:10]])
        self.assertEqual(result["preference_count"], 0)

    def test_cli_round_private_history_and_offline_followup(self):
        with TemporaryDirectory(prefix="DesignX 偏好 ") as tmp:
            root = Path(tmp).resolve()
            database = root / ".designx-state/preferences.sqlite3"
            memory = ROOT / "summarize-design-preferences/scripts/preference_memory.py"

            def cli(args, payload):
                result = subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", *args],
                                        input=json.dumps(payload), cwd=root, timeout=30,
                                        capture_output=True, encoding="utf-8")
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)

            compose = [SCRIPTS / "compose_recommendations.py", "--db", database]
            initial = brief_pool()
            initial["request_ranked"][3]["features"] = BLUE
            first = cli(compose, initial)
            self.assertFalse(database.exists())
            picked = first["recommendations"][3]["id"]
            folder = root / picked
            folder.mkdir(parents=True)
            (folder / "metadata.json").write_text(json.dumps({"id": folder.name,
                "visual_styles": ["Modern"], "color_palettes": ["Blue"]}), encoding="utf-8")
            (folder / "SKILL.en.md").write_text("Demo", encoding="utf-8")
            record = [memory, "--library", root, "--db", database, "record", "--template-path", picked,
                      "--event-id", "chosen-3", "--selection", "-"]
            self.assertTrue(cli(record, first["selection"])["recorded"])
            self.assertFalse(cli(record, first["selection"])["recorded"])
            terms = cli([*compose, "--neighbor-terms"], {"context": BRIEF})
            self.assertEqual(terms["color_palette"], ["blue", "red"])
            self.assertNotIn(picked, json.dumps(terms))
            result = cli(compose, brief_pool())
            personal = [r for r in result["recommendations"] if r["basis"] == "request-and-preference"]
            self.assertEqual(len(personal), 1)
            self.assertEqual(personal[0]["id"], brief_pool()["request_ranked"][11]["id"])
            self.assertEqual(set(personal[0]["preference_evidence"]["facets"]), {"color_palette"})


if __name__ == "__main__":
    unittest.main()

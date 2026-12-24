"""Local-only regression tests for brief parsing, completeness and index coverage."""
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
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "classify-design-figure/scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "skills/designx/scripts"))
from search_query import split_query


def make_index(root, documents):
    digest = hashlib.sha256((root / "catalog.json").read_bytes()).hexdigest()
    with closing(sqlite3.connect(root / "search-index.sqlite3")) as db, db:
        db.execute("CREATE TABLE header(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        db.executemany("INSERT INTO header VALUES(?, ?)", [
            ("schema_version", "designx-search-index-v1"), ("catalog_sha256", digest)])
        db.execute("CREATE TABLE templates(path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID")
        db.executemany("INSERT INTO templates VALUES(?, ?)", (
            (path, json.dumps(doc)) for path, doc in documents.items()))


class SearchRegression(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX Riverside 试用 ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.catalog = self.root / "catalog.json"
        self.key = "items/poster/tpl-" + "a" * 20
        self.folder = self.root / self.key
        (self.folder / "assets").mkdir(parents=True)
        (self.folder / "SKILL.en.md").write_text("A festival poster", encoding="utf8")
        (self.folder / "assets/a.png").write_bytes(b"reference")
        self.doc = dict(id=self.folder.name, type="Poster", scenario="Event", purpose="Promotion",
                        domain="Beverages", subject="Coffee Festival", visual_styles=["Modern"],
                        color_palettes=["Blue"], aspect_ratios=["4:5"], aspect_ratio_keywords=["portrait"],
                        reference_assets=["a.png"])
        self.metadata = self.folder / "metadata.json"
        self.metadata.write_text(json.dumps(self.doc), encoding="utf8")
        self.write_catalog([self.key])

    def write_catalog(self, paths):
        for label in ("Blue", "Modern", "Coffee Festival", "Beverages", "Promotion", "Event"):
            paths = [{label: paths}]
        self.catalog.write_text(json.dumps({"_meta": {"schema_version": "5.0"}, "Poster": paths}), encoding="utf8")

    def run_cli(self, *args, code=0):
        proc = subprocess.run([sys.executable, "-B", "-S", *args], cwd=self.root,
                              capture_output=True, encoding="utf8", timeout=30)
        self.assertEqual(proc.returncode, code, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        return proc

    def search(self, *args):
        source = [] if "--library" in args else ["--catalog", self.catalog]
        return self.run_cli(SCRIPTS / "search_catalog.py", *source, "--no-previews", *args)

    def results(self, *args):
        return json.loads(self.search(*args).stdout)["results"]

    def test_event_copy_and_ordered_geometry(self):
        for suffix in ("10:00", "10:30", "18/09"):
            for flags in ([], ["--aspect-ratio", "4:5"]):
                with self.subTest(suffix=suffix, flags=flags):
                    rows = self.results("--type", "Poster", "--query", "coffee festival " + suffix, *flags)
                    self.assertEqual([row["skill_path"] for row in rows], [self.key])
        for text in ("4:5 10:00", "1080：1350", "aspect_ratio_4_5", "4:5 18/09/2026 10:30:00"):
            self.assertEqual(len(self.results("--query", text)), 1)
        self.assertFalse(self.results("--query", "coffee festival", "--aspect-ratio", "5:4"))
        self.assertEqual(len(self.results("--query", "coffee festival 5:4", "--aspect-ratio", "1080：1350")), 1)
        self.assertEqual(split_query("9:16 poster at 10:30", [])[1], ["9:16"])
        self.assertEqual(split_query("16:9 poster at 9:16", [])[1], ["16:9"])
        self.assertEqual(split_query("时间10：00，2026/09/18 画幅4:5海报", [])[1], ["4:5"])
        for bad in ("10:0", "0:1", "landscpe"):
            result = self.run_cli(SCRIPTS / "search_catalog.py", "--catalog", self.catalog,
                                  "--aspect-ratio", bad, code=2)
            self.assertIn("positive width:height", result.stderr)

    def test_event_intervals_do_not_add_another_ratio(self):
        for schedule in ("10:00–16:10", "9:16 AM - 4:30 PM", "from 9:16 to 16:10",
                         "9:16至16:10", "时间：10：16～16：10", "18/09 16:10",
                         "2026-09-18T16:10:00", "18/09/2026, 9:16 AM"):
            with self.subTest(schedule=schedule):
                self.assertEqual(split_query("4:5 coffee festival " + schedule, [])[1], ["4:5"])
        self.assertEqual(split_query("9:16 18/09 10:00–16:10", [])[1], ["9:16"])
        self.assertEqual(split_query("18/09 9:16 海报", [])[1], ["9:16"])
        self.assertEqual(split_query("16:10 poster", [])[1], ["8:5"])
        self.assertEqual(split_query("1080/1350", [])[1], ["4:5"])
        self.assertTrue(self.results("--query", "咖啡节海报 4:5 18/09 10:00–16:10"))

    def test_chinese_briefs_cli_and_tool(self):
        self.assertTrue(self.results("--type", "海报", "--query", "咖啡节"))
        self.assertTrue(self.results("--query", "咖啡节海报 10:30"))
        self.assertTrue(self.results("--query", "竖版海报"))
        self.assertFalse(self.results("--query", "横版咖啡节海报"))
        self.assertTrue(self.results("--query", "横版咖啡节海报", "--aspect-ratio", "4:5"))
        self.metadata.write_text(json.dumps(dict(self.doc, content_keywords=["lemon", "soda"])), encoding="utf8")
        cmd = [ROOT / "dx", "search", "柠檬汽水海报", "--directory", self.root, "--no-previews"]
        self.assertTrue(json.loads(self.run_cli(*cmd, "--aspect-ratio", "4:5").stdout)["results"])
        self.assertIn("aspect_ratio", self.run_cli(*cmd, "--aspect-ratio", "10:0", code=1).stdout)
        from host_tools import DesignXTools
        tools = DesignXTools(self.root)
        self.assertTrue(tools.designx_search("咖啡节 10:00", aspect_ratio="4:5")["results"])
        self.assertFalse(tools.designx_search("coffee festival", aspect_ratio="5:4")["results"])
        self.assertIn("aspect_ratio", next(s for s in tools.schemas()
                                          if s["name"] == "designx_search")["inputSchema"]["properties"])

    def test_agent_phrases_keep_native_words_and_shared_filters(self):
        # The agent supplies the English meaning. Native-only metadata should
        # still be found, including vowel signs that Python's \w would split.
        for topic in ("レモンソーダ", "커피 축제", "صودا الليمون", "feria del café",
                      "कॉफ़ी उत्सव", "กาแฟเย็น", "قَهْوَة"):
            with self.subTest(topic=topic):
                self.metadata.write_text(json.dumps(dict(self.doc, content_keywords=[topic])), encoding="utf8")
                row, = self.results("--library", self.root, "--type", "Poster", "--query", "unlisted",
                                    "--variant", topic, "--aspect-ratio", "4:5")
                self.assertEqual(row["matched_query"], topic)
                self.assertEqual(row["matched"], {"content_keywords": sorted(topic.split())})
                self.assertEqual(row["query_coverage"], 1)
        self.assertFalse(self.results("--query", "unlisted", "--variant", "ق"))
        args = ["--query", "coffee festival 4:5", "--variant", "커피 축제 5:4"]
        self.assertTrue(self.results(*args))
        self.assertFalse(self.results(*args, "--aspect-ratio", "5:4"))
        self.assertFalse(self.results(*args, "--type", "Menu"))
        self.assertFalse(self.results(*args, "--visual-style", "Retro"))
        self.assertFalse(self.results("--query", "unlisted", "--variant", "9:16"))

    def test_variant_matches_local_alias_and_original_spelling(self):
        catalog = json.loads(self.catalog.read_bytes())
        catalog["_meta"]["aliases"] = {"subject": {"Fête du Café": "Coffee Festival"}}
        self.catalog.write_text(json.dumps(catalog), encoding="utf8")
        args = ["--query", "unlisted", "--variant", "fête du cafe\u0301"]
        row, = self.results(*args)
        self.assertEqual(row["matched"], {"subject": ["coffee", "festival"]})
        self.assertEqual(row["matched_query"], args[-1])
        self.metadata.write_text(json.dumps(dict(self.doc, content_keywords=["Fête du Café"])), encoding="utf8")
        row, = self.results(*args)
        self.assertEqual(row["matched"], {"content_keywords": ["café", "du", "fête"]})
        self.assertEqual(row["score"], 12)

    def test_best_phrase_coverage_before_score_and_id_limit(self):
        partial, weak, translated = ["items/poster/tpl-" + ch * 20 for ch in "bcd"]
        duplicate = "items/legacy/" + self.folder.name
        docs = {
            partial: dict(self.doc, content_keywords=["soda"], structure="soda", style="soda"),
            weak: dict(self.doc, content_keywords=["water"], structure="water", style="water", content="water"),
            duplicate: dict(self.doc, content_keywords=["lemon"], structure="lemon"),
            self.key: dict(self.doc, content="lemon soda"),
            translated: dict(self.doc, content_keywords=["lemon sparkling water", "レモンソーダ"]),
        }
        self.write_catalog(list(docs))
        make_index(self.root, docs)
        flags = ["--query", "lemon soda", "--variant", "レモンソーダ", "--variant", "lemon sparkling water"]
        rows = self.results(*flags)
        self.assertEqual([r["skill_path"] for r in rows], [translated, self.key, partial, weak])
        self.assertEqual([r["query_coverage"] for r in rows], [1, 1, 1/2, 1/3])
        self.assertEqual([r["score"] for r in rows], [12, 2, 10, 11])
        self.assertEqual(rows[0]["matched_query"], "lemon sparkling water")
        self.assertEqual(rows[0]["matched"], {"content_keywords": ["lemon", "sparkling", "water"]})
        self.assertEqual(self.results(*flags, "--variant", "LEMON SODA", "--variant", "lemon soda"), rows)
        self.assertEqual(self.results(*flags, "--limit", "1", "--exclude", translated), rows[1:2])
        self.assertEqual(self.results(*flags, "--limit", "1", "--exclude", translated,
                                      "--exclude", duplicate), rows[2:3])
        legacy = self.results("--query", "lemon soda")
        self.assertNotIn("matched_query", legacy[0])
        self.assertNotIn("query_coverage", legacy[0])
        self.assertEqual(legacy[0]["skill_path"], partial)

    def test_variants_read_each_catalog_entry_once(self):
        from search_catalog import iter_matches
        args = SimpleNamespace(type="Poster", scenario=None, purpose=None, domain=None, subject=None,
                               visual_style=[], color_palette=[], aspect_ratio=["4:5"], query="coffee festival",
                               variant=["咖啡节", "coffee fair", "コーヒーフェスティバル", "커피 축제", "festival del café"])
        read = Mock(return_value=self.doc)
        row, = iter_matches(args, json.loads(self.catalog.read_bytes()), read)
        read.assert_called_once_with(self.key)
        self.assertEqual(row["matched_query"], args.query)
        self.assertEqual(row["score"], 10)

    def test_adaptive_ratio_keeps_exact_then_closest_unseen_templates(self):
        paths = ["items/poster/tpl-" + c * 20 for c in "abcdef"]
        docs = {path: dict(self.doc, aspect_ratios=[ratio]) for path, ratio in
                zip(paths, ["9:16", "4:5", "3:4", "5:4", "1:1", "1:4"])}
        duplicate = "items/old/" + paths[1].split("/")[-1]
        docs[duplicate] = dict(self.doc, aspect_ratios=["3:4"])
        self.write_catalog(list(docs))
        make_index(self.root, docs)
        args = ["--query", "咖啡节海报 4:5 18/09 10:00–16:10"]
        self.assertEqual([row["skill_path"] for row in self.results(*args)], [paths[1]])
        result = json.loads(self.search(*args, "--adaptive").stdout)
        self.assertEqual([row["skill_path"] for row in result["results"]], [paths[1], paths[2], paths[0]])
        exact, close, farther = result["results"]
        self.assertNotIn("relaxed_filters", exact)
        self.assertEqual(close["relaxed_filters"], ["aspect_ratio"])
        self.assertEqual(close["requested_aspect_ratio"], "4:5")
        self.assertEqual(close["aspect_ratios"], ["3:4"])
        self.assertEqual(farther["query_coverage"], 1)
        self.assertEqual(result["expansion"], {"target": 10, "relaxed_count": 2})
        self.assertFalse(any(k.startswith("_") for row in result["results"] for k in row))
        skipped = self.results(*args, "--adaptive", "--limit", "1", "--exclude", duplicate)
        self.assertEqual(skipped, [close])
        self.assertFalse(self.results(*args, "--adaptive", "--type", "Menu"))
        self.assertFalse(self.results(*args, "--adaptive", "--aspect-ratio", "1:1", "--exclude", paths[4]))
        self.assertFalse(self.results(*args, "--adaptive", "--local-only", "--exclude", paths[0]))

    def test_adaptive_target_counts_distinct_ids_before_broadening(self):
        paths = ["items/poster/tpl-" + c * 20 for c in "abcdefghijk"]
        docs = {path: self.doc for path in paths[:-1]}
        docs[paths[-1]] = dict(self.doc, aspect_ratios=["3:4"])
        self.write_catalog(list(docs))
        make_index(self.root, docs)
        args = ["--query", "coffee", "--adaptive", "--aspect-ratio", "4:5", "--limit", "40"]
        initial = json.loads(self.search(*args).stdout)
        self.assertEqual(len(initial["results"]), 10)
        self.assertNotIn("expansion", initial)
        remaining = self.results(*args, "--exclude", self.key, "--exclude", paths[0].split("/")[-1])
        self.assertEqual([row["skill_path"] for row in remaining], paths[1:])
        self.assertEqual(remaining[-1]["relaxed_filters"], ["aspect_ratio"])

    def test_adaptive_topics_context_and_relevance(self):
        from search_catalog import iter_matches, ranked_matches
        data, catalog = {}, {"_meta": {}, "Poster": []}
        def add(name, ratio="4:5", domain="Food & Beverage", **extra):
            path = "items/poster/tpl-" + f"{len(data):020x}"
            data[path] = dict(self.doc, aspect_ratios=[ratio], **extra)
            branch = [path]
            for label in ("Blue", "Modern", name, domain, "Promotion", "Event"):
                branch = [{label: branch}]
            catalog["Poster"].extend(branch)
        add("Lemon Soda")
        add("Lemon Soda", "3:4")
        add("Sparkling Beverage")
        add("Beverage")
        add("Brownie")
        add("Wholemeal Soda Bread", "3:4", content="lemon soda")
        add("Lamp", "3:4", domain="Lighting")
        add("Lemon Soda", "5:4")
        add("Sofa", "3:4", content_keywords=["beverage"])
        args = SimpleNamespace(type="Poster", scenario=None, purpose=None, domain=None, subject=None,
                               visual_style=[], color_palette=[], aspect_ratio=["4:5"], query="lemon soda",
                               variant=["レモンソーダ"], adaptive=True, broader=["sparkling beverage", "beverage"])
        read = Mock(side_effect=data.get)
        def run(limit=40):
            return ranked_matches(iter_matches(args, catalog, read), limit, set())
        rows = run(3)
        self.assertEqual(read.call_count, len(data))
        self.assertEqual([r["subject"] for r in rows], ["Lemon Soda", "Lemon Soda", "Sparkling Beverage"])
        self.assertNotIn("relaxed_filters", rows[0])
        self.assertEqual(rows[1]["relaxed_filters"], ["aspect_ratio"])
        self.assertEqual(rows[2]["relaxed_filters"], ["query"])
        self.assertEqual(rows[2]["matched_query"], "sparkling beverage")
        self.assertEqual([r["subject"] for r in run()], ["Lemon Soda", "Lemon Soda", "Sparkling Beverage",
                                                        "Beverage", "Sofa"])
        args.visual_style, args.color_palette, args.scenario, args.purpose = ["Retro"], ["Red"], "Festival", "Sale"
        self.assertEqual(run(1)[0]["relaxed_filters"], ["scenario", "purpose", "visual_style", "color_palette"])
        args.subject = "Juice"
        self.assertEqual(run(), [])
        args.subject, args.domain = None, "Lighting"
        self.assertEqual(run(), [])

    def test_adaptive_argument_bounds(self):
        for flags in (["--broader", "tea"], ["--adaptive", "--broader", " "],
                      ["--adaptive", "--broader", "a" * 1025], ["--adaptive", *(["--broader", "tea"] * 4)]):
            proc = self.run_cli(SCRIPTS / "search_catalog.py", "--catalog", self.catalog,
                                "--query", "soda", *flags, code=2)
            self.assertIn("--broader", proc.stderr)

    def test_variant_arguments_are_bounded(self):
        for flags in (["--variant", "term"], ["--query", "topic", "--variant", " "],
                      ["--query", "topic", "--variant", "x" * 1025],
                      ["--query", "topic", *(["--variant", "term"] * 6)]):
            proc = self.run_cli(SCRIPTS / "search_catalog.py", "--catalog", self.catalog,
                                *flags, code=2)
            self.assertIn("--variant", proc.stderr)

    def test_index_coverage_and_local_scope(self):
        remote = "items/poster/tpl-" + "b" * 20
        self.write_catalog([self.key, remote])
        make_index(self.root, {self.key: self.doc, remote: self.doc})
        flags = ["--aspect-ratio", "portrait"]
        self.assertEqual(len(self.results(*flags)), 2)
        self.catalog.write_bytes(self.catalog.read_bytes() + b"\n")
        result = self.search(*flags)
        self.assertEqual(len(json.loads(result.stdout)["results"]), 1)
        self.assertIn("stale", result.stderr)
        self.assertIn("incomplete", json.loads(result.stdout)["warnings"][0])
        self.assertNotIn("warnings", json.loads(self.search(*flags, "--local-only").stdout))
        wrapped = self.run_cli(ROOT / "dx", "search", "coffee", "--directory", self.root, "--no-previews")
        self.assertIn("warnings", json.loads(wrapped.stdout))
        self.assertIn("WARNING", wrapped.stderr)
        with closing(sqlite3.connect(self.root / "search-index.sqlite3")) as db, db:
            db.execute("UPDATE header SET value=? WHERE key='catalog_sha256'",
                       (hashlib.sha256(self.catalog.read_bytes()).hexdigest(),))
            db.execute("DELETE FROM templates WHERE path=?", (remote,))
        self.assertIn("missing 1 catalog paths", self.search(*flags).stderr)

    def test_python_files_required_only_for_complete_local_matches(self):
        self.metadata.write_text(json.dumps(dict(self.doc, rendering_method="python")), encoding="utf8")
        script = self.folder / "scripts/reference_plot.py"
        data = self.folder / "references/example_data.json"
        for file in (script, data):
            file.parent.mkdir()
            file.write_text("{}", encoding="utf8")
        for file in (script, data):
            file.unlink()
            self.assertEqual(len(self.results()), 1)
            self.assertFalse(self.results("--local-only"))
            self.assertFalse(self.results("--library", self.root))
            file.write_text("{}", encoding="utf8")
            self.assertTrue(self.results("--local-only"))
            self.assertTrue(self.results("--library", self.root))

    def indexed_archive(self):
        schema = (SCRIPTS.parent / "references/archive-schema.md").read_text(encoding="utf8")
        record, catalog = map(json.loads, re.findall(r"\x60{3}json\n(.*?)\n\x60{3}", schema, re.S)[:2])
        payload = json.loads(self.catalog.read_bytes())
        payload["_meta"] = catalog["_meta"]
        self.catalog.write_text(json.dumps(payload), encoding="utf8")
        make_index(self.root, {self.key: self.doc})
        candidate = self.root / "record.json"
        candidate.write_text(json.dumps(record), encoding="utf8")
        return [SCRIPTS / "archive_template.py", "--record", candidate, "--english-skill",
                self.folder / "SKILL.en.md", "--asset", ROOT / "imagegen/assets/imagegen.png"]

    @unittest.skipUnless(find_spec("PIL"), "Pillow is required for archival")
    def test_active_index_survives_archive_and_facet_rebuild(self):
        for args in (self.indexed_archive(), [SCRIPTS / "rebuild_catalog_facets.py", "--apply"]):
            ran = subprocess.run([sys.executable, "-B", *args, "--library", self.root],
                                 cwd=self.root, capture_output=True, encoding="utf8", timeout=30)
            self.assertEqual(ran.returncode, 0, ran.stderr)
            found = self.search()
            self.assertFalse(found.stderr)
            self.assertEqual(len(json.loads(found.stdout)["results"]), 2)
            self.assertEqual(len(self.results("--aspect-ratio", "4:5")), 1)

    @unittest.skipUnless(find_spec("PIL"), "Pillow is required for archival")
    def test_index_install_failure_rolls_back_new_item_and_catalog(self):
        command = self.indexed_archive()
        index = self.root / "search-index.sqlite3"
        before = self.catalog.read_bytes(), index.read_bytes()
        simulate = """
import runpy, sys
from pathlib import Path
sys.argv.pop(0)
sys.path.insert(0, str(Path(sys.argv[0]).parent))
replace = Path.replace
def fail_once(source, target):
    if target == Path.cwd() / "search-index.sqlite3" and source.name == target.name:
        Path.replace = replace
        assert len(list(Path("items").glob("*/*/metadata.json"))) == 2
        assert Path("catalog.json").read_text(encoding="utf-8").count("items/") == 2
        raise OSError("simulated index replacement failure")
    return replace(source, target)
Path.replace = fail_once
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        ran = subprocess.run([sys.executable, "-B", "-c", simulate, *command, "--library", self.root],
                             cwd=self.root, capture_output=True, encoding="utf8", timeout=30)
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("simulated index replacement failure", ran.stderr)
        self.assertEqual((self.catalog.read_bytes(), index.read_bytes()), before)
        self.assertEqual(list(self.root.glob("items/*/*/metadata.json")), [self.metadata])
        self.assertFalse((self.root / ".designx/pull-rollback").exists())


if __name__ == "__main__":
    unittest.main()

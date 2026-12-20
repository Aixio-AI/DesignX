"""Offline checks for ordered preview retrieval, cache reuse and read-only searches."""
from importlib.util import find_spec
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "classify-design-figure/scripts"))
import search_previews as previews
from archive_template import asset_digest
from host_tools import DesignXTools


@unittest.skipUnless(find_spec("PIL"), "Requires Pillow")
class SearchPreviews(unittest.TestCase):
    def setUp(self):
        from PIL import Image

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.item = "tpl-" + "a" * 20
        self.skill = "items/poster/" + self.item
        self.origin = {"repo_id": "tester/library", "path": "batch/catalog.json", "revision": "b" * 40}
        self.remote = self.root / "remote"
        self.remote.mkdir()
        self.rows = [{"id": self.item, "pages": 3, "preview": f"previews/{self.item}/001.webp"}]
        self.index = self.remote / "templates.json"
        self.index.write_text(json.dumps(self.rows), encoding="utf-8")
        self.files = {"browse/templates.json": self.index}
        for page in range(1, 4):
            path = self.remote / f"{page:03d}.webp"
            Image.new("RGB", (10 * page, 24), "blue").save(path, "WEBP")
            self.files[f"previews/{self.item}/{path.name}"] = path

    def search(self, pages=3, platform="hf"):
        result = {"skill_path": self.skill, "pages": pages}
        meta = {"designx_source": {"repo_id": "unused"},
                "designx_item_sources": {self.item: dict(self.origin, platform=platform)}}
        with patch.object(previews, "download", side_effect=lambda src, name: self.files[name]) as fetch:
            previews.attach_previews(self.root, meta, [result])
        for call in fetch.call_args_list:
            self.assertEqual(call.args[0], (platform, "tester/library", "b" * 40, PurePosixPath("batch")))
        return result, [call.args[1] for call in fetch.call_args_list]

    def test_pages_order_cache_and_repair(self):
        result, calls = self.search(pages=None)
        self.assertCountEqual(calls, list(self.files))
        self.assertEqual(result["pages"], 3)
        paths = list(map(Path, result["previews"]))
        for page, path in enumerate(paths, 1):
            self.assertEqual(path.name, f"{page:03d}.webp")
            self.assertEqual(path.read_bytes(), (self.remote / path.name).read_bytes())
        self.assertEqual(self.search(), (result, []))
        paths[1].write_bytes(b"corrupt")
        self.assertEqual(self.search(), (result, ["browse/templates.json", f"previews/{self.item}/002.webp"]))
        other, calls = self.search(platform="ms")
        self.assertCountEqual(calls, list(self.files))
        self.assertIn("modelscope", Path(other["previews"][0]).parts)

    def test_official_sharded_previews(self):
        origin = dict(self.origin, repo_id="AIXIO/DesignX", path="catalog.json")
        meta = {"designx_source": origin}
        prefix = "shards/0/"
        self.files = {prefix + name if name.startswith("previews/") else name: file
                      for name, file in self.files.items()}
        for folder in ("shards/../", "shards/0/../../", prefix):
            self.rows[0]["preview"] = f"{folder}previews/{self.item}/001.webp"
            self.index.write_text(json.dumps(self.rows), encoding="utf-8")
            result = {"skill_path": self.skill, "pages": 3}
            with patch.object(previews, "download", side_effect=lambda src, name: self.files[name]) as fetch:
                previews.attach_previews(self.root, meta, [result])
            if folder != prefix:
                self.assertIn("preview_error", result)
                self.assertEqual(fetch.call_count, 1)
            else:
                self.assertCountEqual([c.args[1] for c in fetch.call_args_list], list(self.files))
                self.assertEqual([Path(p).name for p in result["previews"]], ["001.webp", "002.webp", "003.webp"])

    def test_missing_middle_page_and_invalid_count(self):
        del self.files[f"previews/{self.item}/002.webp"]
        result, calls = self.search()
        self.assertEqual(result["missing_preview_pages"], [2])
        self.assertEqual([Path(p).name for p in result["previews"]], ["001.webp", "003.webp"])
        self.assertEqual(len(calls), 4)
        self.rows[0]["pages"] = 2**31
        self.index.write_text(json.dumps(self.rows), encoding="utf-8")
        invalid, calls = self.search(pages=None)
        self.assertIn("preview_error", invalid)
        self.assertEqual(calls, ["browse/templates.json"])

    def test_legacy_cover(self):
        old = f"previews/{self.item}.webp"
        self.rows[0].update(preview=old, pages=1)
        self.index.write_text(json.dumps(self.rows), encoding="utf-8")
        self.files[old] = self.remote / "001.webp"
        result, calls = self.search(pages=1)
        self.assertEqual(calls, ["browse/templates.json", old])
        self.assertEqual(Path(result["previews"][0]).name, "001.webp")

    def test_cli_and_read_only_adapter(self):
        files = [self.remote / name for name in ("003.webp", "001.webp")]
        digest = asset_digest((path.name, path) for path in files)
        item = "tpl-" + digest[:20]
        skill = "items/poster/" + item
        folder = self.root / skill
        (folder / "assets").mkdir(parents=True)
        for path in files:
            (folder / "assets" / path.name).write_bytes(path.read_bytes())
        data = {"id": item, "reference_assets": [p.name for p in files], "sha256": digest, "content": "travel"}
        (folder / "metadata.json").write_bytes(json.dumps(data).encode())
        tree = [skill]
        for label in ("Blue", "Flat", "Shenzhen", "Travel", "Advertising", "Event"):
            tree = [{label: tree}]
        (self.root / "catalog.json").write_bytes(json.dumps({"_meta": {"schema_version": "5.0"}, "Poster": tree}).encode())
        cmd = [sys.executable, "-B", str(ROOT / "dx"), "search", "Shenzhen", "--directory", str(self.root)]
        ranking = DesignXTools(self.root).designx_search("Shenzhen")
        self.assertEqual(ranking, json.loads(subprocess.check_output([*cmd, "--no-previews"])))
        self.assertFalse((self.root / ".designx-cache").exists())
        result = json.loads(subprocess.check_output(cmd))["results"][0]
        self.assertEqual((result["pages"], result["skill_path"]), (2, skill))
        from PIL import Image
        for path, width in zip(result["previews"], (30, 10), strict=True):
            with Image.open(path) as image:
                self.assertEqual(image.width, width)

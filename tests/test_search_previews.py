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
from shard_sources import local_manifests, save_local_manifest
from template_sources import TemplateSources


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

    def test_repository_manifests_resolve_the_same_id_independently(self):
        private = ("hf", "my-team/my-private", "c" * 40, PurePosixPath("private/shards/2"))
        official = ("hf", "AIXIO/DesignX", "d" * 40, PurePosixPath("shards/10"))
        state = self.root / ".designx"
        state.mkdir()
        for name, source, sequence in (("sync-base", private, 4001), ("catalog-source", official, 39400)):
            _, repo, revision, folder = source
            prefix = folder.parent.parent
            workspace = {"repo_id": repo, "revision": revision if name == "sync-base" else "f" * 40,
                         "path": str(prefix / "catalog.json")}
            (state / (name + ".json")).write_bytes(json.dumps(workspace).encode())
            manifest = {"repo_id": repo, "capacity": 4000, "templates": 1,
                        "sequence_by_id": {self.item: sequence}}
            # Personal copies can take their revision from sync-base; the official
            # asset commit in the manifest must win over the root catalog commit.
            save_local_manifest(self.root, manifest, folder=str(prefix),
                                revision=revision if name == "catalog-source" else None)

        def download(source, name):
            if source == private:
                raise OSError("Private Dataset unavailable")
            self.assertEqual(source, official)
            return self.files[name]

        result = {"skill_path": self.skill, "pages": 3}
        with patch("template_sources.local_manifests", wraps=local_manifests) as load, \
                patch("template_sources.resolve_head", side_effect=AssertionError("Unexpected lookup")), \
                patch.object(previews, "download", side_effect=download) as fetch:
            previews.attach_previews(self.root, {}, [result])
            load.assert_called_once_with(self.root)
        self.assertEqual(fetch.call_args_list[0].args, (private, "browse/templates.json"))
        self.assertCountEqual([c.args for c in fetch.call_args_list[1:]], [(official, name) for name in self.files])
        self.assertEqual(len(result["previews"]), 3)
        self.assertIn("shards/10/previews/", Path(result["previews"][0]).as_posix())

    def test_only_matching_local_manifests_are_used_on_the_right_platform(self):
        meta = {"designx_source": dict(self.origin, repo_id="AIXIO/DesignX-MS", platform="ms")}
        private = {"repo_id": "my-team/my-library", "revision": "a" * 40,
                   "capacity": 4000, "templates": 1, "sequence_by_id": {self.item: 4000}}
        save_local_manifest(self.root, private)
        for name, data in (("some-other-shards.json", dict(private, repo_id="wrong/repo")),
                           ("bad-path-shards.json", dict(private, repo_id="bad/path", folder="../escaped"))):
            (self.root / name).write_bytes(json.dumps(data).encode())
        self.assertEqual(TemplateSources(self.root, {}).ordered(self.item),
                         [("hf", private["repo_id"], "a" * 40, PurePosixPath("shards/1"))])
        self.assertEqual(TemplateSources(self.root, meta).ordered(self.item),
                         [("ms", "AIXIO/DesignX-MS", "b" * 40, PurePosixPath("batch"))])

    def test_skip_absent_personal_item_but_retain_other_pinned_revisions(self):
        state = self.root / ".designx"
        state.mkdir()
        synced = dict(self.origin, path="catalog.json")
        (state / "sync-base.json").write_bytes(json.dumps(synced).encode())
        private = {"repo_id": synced["repo_id"], "capacity": 4000, "templates": 0, "sequence_by_id": {}}
        save_local_manifest(self.root, private, revision=synced["revision"])
        official = dict(private, repo_id="AIXIO/DesignX", templates=1, sequence_by_id={self.item: 4001})
        save_local_manifest(self.root, official, revision="d" * 40)
        shard = ("hf", official["repo_id"], "d" * 40, PurePosixPath("shards/2"))
        self.assertEqual(TemplateSources(self.root, {}).ordered(self.item), [shard])
        # A personal manifest from another commit does not prove absence here.
        save_local_manifest(self.root, private, revision="e" * 40)
        self.assertEqual(TemplateSources(self.root, {}).ordered(self.item),
                         [("hf", synced["repo_id"], synced["revision"], PurePosixPath(".")), shard])

    def test_personal_sharded_previews(self):
        prefix = "shards/11/"
        self.files = {prefix + name if name.startswith("previews/") else name: file
                      for name, file in self.files.items()}
        row = self.rows[0]
        for folder in ("shards/0/", "shards/f/", "shards/01/", "shards/../", "shards/12/", prefix):
            bundle_folder = prefix if folder == "shards/12/" else folder
            row["download"] = f"{bundle_folder}bundles/{self.item}.zip"
            row["preview"] = f"{folder}previews/{self.item}/001.webp"
            self.index.write_text(json.dumps(self.rows), encoding="utf-8")
            if folder != prefix:
                result, calls = self.search()
                self.assertIn("preview_error", result)
                self.assertEqual(calls, ["browse/templates.json"])
        result, calls = self.search(platform="ms")
        self.assertIn("preview_error", result)
        self.assertEqual(calls, ["browse/templates.json"])
        result, calls = self.search()
        self.assertCountEqual(calls, list(self.files))
        self.assertEqual([Path(p).name for p in result["previews"]], ["001.webp", "002.webp", "003.webp"])

    def search_with_dev(self, library, *, fault=None):
        # The Dev root browse paths include a shard. The pinned official catalog
        # already lives inside a different shard and uses shard-relative paths.
        dev = dict(self.origin, repo_id="tester/DesignX-dev")
        official = {"repo_id": "AIXIO/DesignX", "path": "shards/3/catalog.json", "revision": "c" * 40}
        meta = {"designx_item_sources": {self.item: official}}
        state = library / ".designx"
        state.mkdir(parents=True, exist_ok=True)
        (state / "sync-base.json").write_text(json.dumps(dev), encoding="utf-8")
        dev_index = self.remote / "dev.json"
        row = dict(self.rows[0], preview=f"shards/11/previews/{self.item}/001.webp",
                   download=f"shards/11/bundles/{self.item}.zip")
        dev_index.write_text(json.dumps([] if fault == "absent" else [row]), encoding="utf-8")
        dev_files = {"shards/11/" + name: path for name, path in self.files.items() if name.startswith("previews/")}
        dev_files["browse/templates.json"] = dev_index

        def download(source, name):
            if source[1] == dev["repo_id"]:
                self.assertEqual(source, ("hf", dev["repo_id"], dev["revision"], PurePosixPath("batch")))
                if name == fault:
                    raise OSError("Unavailable Dev resource")
                return dev_files[name]
            self.assertEqual(source, ("hf", official["repo_id"], official["revision"], PurePosixPath("shards/3")))
            return self.files[name]

        result = {"skill_path": self.skill, "pages": 3}
        with patch.object(previews, "download", side_effect=download) as fetch:
            previews.attach_previews(library, meta, [result])
        self.assertNotIn("preview_error", result)
        self.assertNotIn("missing_preview_pages", result)
        self.assertEqual([Path(p).name for p in result["previews"]], ["001.webp", "002.webp", "003.webp"])
        return result, [(c.args[0][1], c.args[1]) for c in fetch.call_args_list]

    def test_dev_precedes_pinned_official(self):
        _, calls = self.search_with_dev(self.root)
        names = ["browse/templates.json", *(f"shards/11/previews/{self.item}/{p:03d}.webp" for p in range(1, 4))]
        self.assertCountEqual(calls, [("tester/DesignX-dev", name) for name in names])

    def test_dev_fallback_and_official_cache(self):
        second = f"shards/11/previews/{self.item}/002.webp"
        for number, fault in enumerate(("absent", "browse/templates.json", second)):
            with self.subTest(fault=fault):
                library = self.root / str(number)
                result, calls = self.search_with_dev(library, fault=fault)
                self.assertEqual(calls[0], ("tester/DesignX-dev", "browse/templates.json"))
                if fault == second:
                    self.assertIn(("tester/DesignX-dev", second), calls)
                self.assertCountEqual([name for repo, name in calls if repo == "AIXIO/DesignX"], list(self.files))
                # No local archive exists, but the complete official cache now
                # takes precedence even if Dev has recovered.
                self.assertEqual(self.search_with_dev(library), (result, []))

    def test_saved_dev_is_pinned_once_and_only_after_local_cache(self):
        state = self.root / ".designx/huggingface"
        state.mkdir(parents=True)
        (state / "repo.json").write_bytes(json.dumps({"repo_id": "alice/library", "repo_path": "private"}).encode())
        official = dict(self.origin, repo_id="AIXIO/DesignX")
        meta = {"designx_source": official, "designx_item_sources": {self.item: official}}
        dev = ("hf", "alice/library", "a" * 40, PurePosixPath("private"))
        empty = self.remote / "empty.json"
        empty.write_bytes(b"[]")

        def download(source, name):
            if source == dev:
                self.assertEqual(name, "browse/templates.json")
                return empty
            self.assertEqual(source[1], "AIXIO/DesignX")
            return self.files[name]

        with patch("template_sources.resolve_head", return_value=dev[2]) as head, \
                patch.object(previews, "download", side_effect=download) as fetch:
            result = {"skill_path": self.skill, "pages": 3}
            second = {"skill_path": "items/poster/tpl-" + "f" * 20, "pages": 1}
            previews.attach_previews(self.root, meta, [result, second])
            head.assert_called_once_with("hf", "alice/library")
            self.assertEqual(fetch.call_args_list[0].args, (dev, "browse/templates.json"))
            self.assertEqual(sum(c.args[0] == dev for c in fetch.call_args_list), 1)
            self.assertEqual(len(result["previews"]), 3)
            head.reset_mock()
            fetch.reset_mock()
            again = {"skill_path": self.skill, "pages": 3}
            previews.attach_previews(self.root, meta, [again])
            self.assertEqual(again, result)
            head.assert_not_called()
            fetch.assert_not_called()

    def test_modelscope_dev_unreachable_uses_modelscope_official(self):
        state = self.root / ".designx/modelscope"
        state.mkdir(parents=True)
        (state / "repo.json").write_bytes(b'{"repo_id":"alice/DesignX-dev"}')
        meta = {"designx_source": dict(self.origin, repo_id="AIXIO/DesignX-MS", platform="ms")}
        result = {"skill_path": self.skill, "pages": 3}
        with patch("template_sources.resolve_head", side_effect=OSError("unreachable")) as head, \
                patch.object(previews, "download", side_effect=lambda src, name: self.files[name]) as fetch:
            previews.attach_previews(self.root, meta, [result])
        head.assert_called_once_with("ms", "alice/DesignX-dev")
        self.assertEqual(len(result["previews"]), 3)
        self.assertTrue(all(c.args[0][:2] == ("ms", "AIXIO/DesignX-MS") for c in fetch.call_args_list))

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

        # A local copy may still have its former category after catalog sync.
        moved = {"skill_path": f"items/advertisement/{item}", "pages": 2}
        with patch.object(previews, "download") as fetch:
            previews.attach_previews(self.root, {"designx_source": self.origin}, [moved])
            fetch.assert_not_called()
        self.assertEqual(moved["previews"], result["previews"])

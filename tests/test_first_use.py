"""First-use detection must be independent of login, language and the current project."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from urllib.error import URLError


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/designx/scripts"))
sys.path.insert(0, str(ROOT / "designx-update/scripts"))
from dataset_platform import platform_decision, route
import first_use
from host_tools import DesignXTools
import reminder


class FirstUseTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX 首次 ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.library = self.home / "new library"
        self.cache = self.home / ".designx/environment.json"
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.dict(os.environ, {"DESIGNX_OFFLINE": "0", "HF_HUB_OFFLINE": "0"}))
        self.opener = self.enterContext(patch.object(first_use, "build_opener")).return_value
        self.opener.open.side_effect = AssertionError("Unexpected network request")

    def test_read_only_and_explicit_paths(self):
        info = DesignXTools(self.library).designx_info()
        self.assertEqual(info["selection"], "unresolved")
        self.assertIsNone(info["platform"])
        self.assertIn("venv_python", info)
        route(["clone", "--help"], self.library)
        route(["--platform", "ms", "clone"], self.library)
        route(["clone", "--source", "https://huggingface.co/datasets/AIXIO/DesignX"], self.library)
        with self.assertRaisesRegex(ValueError, "--platform"):
            route(["push"], self.library)
        self.assertFalse(self.cache.parent.exists())

    def test_read_prefixes_and_cache(self):
        reads = []

        def respond(request, timeout):
            self.assertGreater(timeout, 0)
            self.assertEqual(request.get_header("Range"), f"bytes=0-{first_use.SAMPLE - 1}")
            self.assertIsNone(request.get_header("Authorization"))
            self.assertIsNone(request.get_header("Cookie"))
            reads.append(request.full_url)
            data = io.BytesIO(b'{"_meta": {"schema_version":"5.0"}}' if request.full_url.endswith(".json")
                              else b"SQLite format 3\0")
            data.status = 206
            return closing(data)

        self.opener.open.side_effect = respond
        first = platform_decision(self.library, detect=True)
        self.assertEqual(first["selection"], "detected")
        self.assertEqual(first["platform"], "hf")
        self.assertEqual(platform_decision(self.library, detect=True)["selection"], "cached")
        self.assertEqual(reads, [
            "https://huggingface.co/datasets/AIXIO/DesignX/resolve/main/catalog.json",
            "https://huggingface.co/datasets/AIXIO/DesignX/resolve/main/search-index.sqlite3",
        ])
        self.assertEqual(set(json.loads(self.cache.read_bytes())), {"os", "architecture", "platform", "checked_at"})
        self.assertFalse(self.library.exists())
        self.assertFalse((self.home / ".designx/config.json").exists())

    def test_portal_and_invalid_index_fall_back(self):
        def response(prefix):
            raw = io.BytesIO(prefix)
            raw.status = 200
            return closing(raw)

        for invalid in ([b"<html>Sign in</html>"], [b'{"_meta": {}}', b"access denied"]):
            self.opener.open.side_effect = [response(prefix) for prefix in
                                            [*invalid, b'\xef\xbb\xbf{ "_meta": {}}', b"SQLite format 3\0"]]
            result = platform_decision(self.library, refresh=True)
            self.assertEqual(result["platform"], "ms")
            self.assertEqual(result["checks"]["ms"], "ok")
            self.assertEqual([c.args[0].full_url for c in self.opener.open.call_args_list[-2:]], [
                "https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/resolve/master/catalog.json",
                "https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/resolve/master/search-index.sqlite3",
            ])
            self.assertEqual(route(["clone"], self.library)[0].parents[1].name, "DX-ms-command")
            self.assertEqual(route(["sync-local", "--dry-run"], self.library)[0].parents[1].name, "DX-ms-command")

    def test_no_service_then_recover(self):
        self.opener.open.side_effect = [TimeoutError(), URLError("blocked")]
        with self.assertRaisesRegex(ValueError, "No public"):
            route(["clone"], self.library)
        self.assertFalse(self.cache.exists())
        with patch.object(first_use, "probe", return_value="ok"):
            self.assertEqual(platform_decision(self.library, detect=True)["platform"], "hf")

    def test_bound_workspace_and_manual_refresh(self):
        with patch.object(first_use, "probe", side_effect=["unreachable", "ok", "ok"]) as probe:
            self.assertEqual(route(["clone"], self.library)[0].parents[1].name, "DX-ms-command")
            self.assertEqual(platform_decision(self.library, "hf", detect=True)["platform"], "hf")
            self.assertEqual(platform_decision(self.library)["platform"], "ms")
            markers = self.home / "existing/.designx"
            markers.mkdir(parents=True)
            (markers / "catalog-source.json").write_text('{"repo_id":"AIXIO/DesignX"}', encoding="utf-8-sig")
            bound = platform_decision(markers.parent, refresh=True)
            self.assertEqual(bound, {"platform": "hf", "selection": "workspace"})
            self.assertEqual(platform_decision(self.library, refresh=True)["platform"], "hf")
            self.assertEqual(probe.call_args_list, [call("hf"), call("ms"), call("hf")])

    def test_offline_and_legacy(self):
        with patch.dict(os.environ, {"DESIGNX_OFFLINE": "1"}):
            self.assertEqual(platform_decision(self.library, detect=True)["selection"], "offline")
        self.library.mkdir()
        (self.library / "catalog.json").write_text('{"_meta":{}}', encoding="utf-8-sig")
        self.assertEqual(platform_decision(self.library, detect=True)["selection"], "legacy")
        self.assertFalse(self.cache.exists())

    def test_os_and_architecture(self):
        for raw, name, executable in (("Windows", "Windows", ".venv/Scripts/python.exe"),
                                      ("Darwin", "macOS", ".venv/bin/python"),
                                      ("Linux", "Linux", ".venv/bin/python")):
            with patch.object(first_use.platform, "system", return_value=raw):
                info = first_use.system_info()
                self.assertEqual((info["os"], info["venv_python"]), (name, executable))
                with patch.object(first_use, "probe", return_value="ok"):
                    self.assertEqual(platform_decision(self.library, detect=True)["selection"], "detected")

    def test_preview_and_parallel_first_use(self):
        with patch.object(first_use, "probe", side_effect=["timeout", "ok"]) as probe:
            with ThreadPoolExecutor(max_workers=3) as pool:
                choices = list(pool.map(lambda _: platform_decision(self.library, detect=True), range(3)))
            self.assertEqual([c["platform"] for c in choices], ["ms"] * 3)
            self.assertEqual(probe.call_count, 2)
        with patch("github_update.preview", return_value={"can_apply": False}), \
                patch.object(reminder, "template_preview", return_value={"available": []}) as preview:
            self.assertEqual(reminder.preview_updates(self.library)["platform"], "ms")
            preview.assert_called_once_with(self.library, "ms")


if __name__ == "__main__":
    unittest.main()

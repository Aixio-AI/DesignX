"""Offline checks for renderer selection and the user's Aixio fallback preference."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).resolve().parents[1] / "aixio-fallback/scripts/fallback.py"
TEST_KEY = "offline-test-key-should-stay-private"


class AixioFallbackTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX 测试 ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.workspace = self.home / "project"
        self.workspace.mkdir()
        self.state = self.home / ".designx/aixio-fallback.json"
        self.profile = self.home / "config/designx/imagegen.json"
        # Keep runtime paths without inheriting profiles, API keys or offline flags.
        keep = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LD_LIBRARY_PATH"}
        self.env = {k: v for k, v in os.environ.items() if k.upper() in keep}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home),
                        XDG_CONFIG_HOME=str(self.home / "config"), PYTHONUTF8="1")

    def cli(self, *args):
        result = subprocess.run([sys.executable, "-B", CLI, *args], env=self.env, cwd=self.workspace,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        self.assertNotIn(TEST_KEY.encode(), result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def route(self, operation, host="missing", *options):
        return self.cli("route", operation, "--host", host, *options)["action"]

    def test_consent_across_processes(self):
        self.assertEqual(self.cli("status")["mode"], "ask")
        self.assertEqual(self.route("generate"), "offer_aixio")
        self.assertEqual(self.route("edit", "available"), "use_host")
        self.assertFalse(self.state.exists())
        for command, mode, action in (("enable", "enabled", "check_aixio"),
                                      ("disable", "disabled", "brief_only"),
                                      ("reset", "ask", "offer_aixio")):
            with self.subTest(command=command):
                self.assertEqual(self.cli(command)["mode"], mode)
                self.assertEqual(self.cli("status")["mode"], mode)
                self.assertEqual(self.route("video"), action)
                self.assertEqual(self.route("layers", "available"), "use_host")

    @unittest.skipUnless(find_spec("httpx") and find_spec("PIL"), "Requires httpx and Pillow")
    def test_compatible_loopback_and_unavailable_api(self):
        self.profile.parent.mkdir(parents=True)
        local = {"provider": "compatible", "base_url": "http://127.0.0.1:5000/v1", "model": "local"}
        self.profile.write_text(json.dumps(local), encoding="utf-8")
        self.cli("enable")
        self.assertEqual(self.route("edit"), "use_api")
        self.assertEqual(self.route("edit", "missing", "--local-only"), "use_api")
        self.assertEqual(self.route("edit", "available"), "use_host")
        self.profile.write_text(json.dumps(dict(local, prefer_api=True)), encoding="utf-8")
        self.assertEqual(self.route("edit", "available"), "use_api")
        self.assertEqual(self.route("edit", "available", "--api-unavailable"), "use_host")
        self.assertEqual(self.route("edit", "missing", "--api-unavailable"), "check_aixio")
        self.assertEqual(self.route("layers"), "check_aixio")

    def test_invalid_profile_and_unusable_key_file(self):
        self.profile.parent.mkdir(parents=True)
        self.profile.write_text("{invalid", encoding="utf-8")
        self.assertEqual(self.route("generate"), "offer_aixio")
        self.assertEqual(self.route("edit", "available"), "use_host")
        self.profile.write_text('{"provider":"gemini","api_key_file":"key"}', encoding="utf-8")
        key = self.profile.parent / "key"
        key.write_text("    ", encoding="utf-8")
        self.assertEqual(self.route("edit"), "offer_aixio")
        key.write_text(TEST_KEY, encoding="utf-8")
        self.assertEqual(self.route("edit"), "use_api")
        self.assertFalse(self.state.exists())

    def test_profile_credentials_and_operation_support(self):
        profile = self.home / "自选配置.json"
        self.env["DESIGNX_IMAGEGEN_CONFIG"] = str(profile)
        profile.write_text('{"provider":"modelscope"}', encoding="utf-8")
        self.assertEqual(self.route("generate"), "offer_aixio")
        original = json.dumps({"provider": "modelscope", "api_key": TEST_KEY}).encode()
        profile.write_bytes(original)
        self.cli("enable")
        self.assertEqual(self.route("generate"), "use_api")
        self.assertEqual(self.route("edit"), "check_aixio")
        self.assertEqual(self.route("video"), "check_aixio")
        self.assertEqual(self.route("generate", "missing", "--local-only"), "brief_only")
        self.env["DESIGNX_OFFLINE"] = "1"
        self.assertEqual(self.route("video"), "brief_only")
        self.assertNotIn(TEST_KEY.encode(), self.state.read_bytes())
        self.assertEqual(profile.read_bytes(), original)
        self.assertFalse(list(self.workspace.iterdir()))


if __name__ == "__main__":
    unittest.main()

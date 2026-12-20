"""Exercise connector setup without touching a real account or launching any client."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aixio-fallback/scripts"))
import connect


MOCK_AUTH_HEADER = "DesignX-test-only-auth-header-8cf4107e"


def listing(name="aixio", url=connect.URL, auth="o_auth", enabled=True):
    return json.dumps([{"name": name, "enabled": enabled, "auth_status": auth,
                        "transport": {"url": url, "http_headers": {"Authorization": MOCK_AUTH_HEADER}}}])


class ConnectTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX 接入 ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch.dict(os.environ, CLAUDE_CONFIG_DIR=""))
        self.cli = self.enterContext(patch.object(connect, "run_cli"))
        self.skills = self.enterContext(patch.object(connect, "install_skills", return_value={
            "aixio": "present", "aixio-design": "present"}))

    def test_check_and_reuse(self):
        self.cli.return_value = "[]"
        self.assertEqual(connect.setup("codex")["connector"], "missing")
        self.skills.assert_called_once_with(self.home / ".agents/skills", apply=False)
        self.cli.assert_called_once_with("codex", "mcp", "list", "--json")
        self.cli.reset_mock()
        self.cli.return_value = listing("my-studio")
        result = connect.setup("codex", apply=True)
        self.assertEqual(result["connector"], "configured")
        self.assertEqual(result["verification"], "check_live_tools")
        self.assertNotIn(MOCK_AUTH_HEADER, json.dumps(result))
        self.assertEqual(self.cli.call_count, 1)
        self.assertFalse(list(self.home.iterdir()))

    def test_codex_add_and_login_once(self):
        self.cli.side_effect = ["[]", "", listing(auth="not_logged_in"), "", listing()]
        self.assertEqual(connect.setup("codex", apply=True)["connector"], "configured")
        check = call("codex", "mcp", "list", "--json")
        self.assertEqual(self.cli.call_args_list, [
            check, call("codex", "mcp", "add", "aixio", "--url", connect.URL, timeout=180), check,
            call("codex", "mcp", "login", "aixio", timeout=180), check])
        self.cli.reset_mock()
        self.cli.side_effect = ["[]", "", listing()]
        self.assertEqual(connect.setup("codex", apply=True)["connector"], "configured")
        self.assertEqual(self.cli.call_count, 3)

    def test_codex_reauth_and_no_retry_on_timeout(self):
        self.cli.side_effect = [listing("studio"), subprocess.TimeoutExpired("login", 180)]
        self.assertEqual(connect.setup("codex", apply=True, reauth=True)["connector"], "timeout")
        self.cli.assert_called_with("codex", "mcp", "login", "studio", timeout=180)
        self.assertEqual(self.cli.call_count, 2)
        self.cli.reset_mock()
        self.cli.side_effect = FileNotFoundError()
        self.assertEqual(connect.setup("codex", apply=True)["connector"], "cli_missing")
        self.assertEqual(connect.setup("codex", apply=True, skills_only=True)["connector"], "skipped")
        self.assertEqual(self.cli.call_count, 1)

    def test_codex_preserves_conflicts_and_partial_progress(self):
        self.skills.return_value = {"aixio": "installed", "aixio-design": "download_failed"}
        for output, expected in ((listing(url="https://example.org"), "name_conflict"),
                                 (listing(enabled=False), "disabled"), ("bad-json", "inspection_failed")):
            self.cli.reset_mock()
            self.cli.return_value = output
            result = connect.setup("codex", apply=True)
            self.assertEqual(result["connector"], expected)
            self.assertEqual(result["skills"], self.skills.return_value)
            self.assertEqual(self.cli.call_count, 1)

    def test_claude_connect_and_reuse(self):
        self.cli.side_effect = ["No MCP servers configured.", "",
                                f"aixio: {connect.URL} (HTTP) - ! Needs authentication",
                                f"studio: {connect.URL} (HTTP) - Connected"]
        self.assertEqual(connect.setup("claude-code", apply=True)["connector"], "needs_login")
        self.cli.assert_any_call("claude", "mcp", "add", "--transport", "http", "--scope", "user",
                                 "aixio", connect.URL)
        self.assertEqual(connect.setup("claude-code", apply=True)["connector"], "configured")
        self.assertEqual(self.cli.call_count, 4)
        self.skills.assert_called_with(self.home / ".claude/skills", apply=True)

    def test_cursor_merge_reuse_and_conflict(self):
        path = self.home / ".cursor/mcp.json"
        self.assertEqual(connect.setup("cursor")["connector"], "missing")
        self.assertFalse(path.parent.exists())
        path.parent.mkdir()
        other = {"url": "https://example.org", "headers": {"Authorization": MOCK_AUTH_HEADER}}
        path.write_text(json.dumps({"mcpServers": {"other": other}, "custom": 7}), encoding="utf-8")
        result = connect.setup("cursor", apply=True)
        self.assertEqual(result["connector"], "configured")
        self.assertNotIn(MOCK_AUTH_HEADER, json.dumps(result))
        data = json.loads(path.read_bytes())
        self.assertEqual(data["custom"], 7)
        self.assertEqual(data["mcpServers"]["other"], other)
        self.assertEqual(data["mcpServers"]["aixio"]["url"], connect.URL)
        self.assertEqual(data["mcpServers"]["aixio"]["auth"]["CLIENT_ID"], connect.CURSOR_CLIENT_ID)
        for raw, expected in [(path.read_bytes(), "configured"), (b"invalid", "config_conflict"),
                              (b'{"mcpServers": {}, "mcpServers": {}}', "config_conflict"),
                              (b'{"mcpServers": {"aixio": {"command":"my-server"}}}', "name_conflict")]:
            path.write_bytes(raw)
            self.assertEqual(connect.setup("cursor", apply=True)["connector"], expected)
            self.assertEqual(path.read_bytes(), raw)
        self.cli.assert_not_called()


if __name__ == "__main__":
    unittest.main()

"""Offline compatibility tests for the shared installer, CLI, JSON and MCP adapters."""
import asyncio
from contextlib import redirect_stdout
import hashlib
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/designx/scripts"))
import install
from host_tools import DesignXTools, skill_index


class ClientInstallation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "DesignX 测试 🖼"
        self.config = self.home / ".designx/config.json"

    def setup_clients(self, **kwargs):
        with redirect_stdout(io.StringIO()):
            install.install(self.home, ROOT, **kwargs)

    def test_one_checkout_many_clients(self):
        self.setup_clients()
        self.assertEqual(json.loads(self.config.read_bytes()), {"checkout": str(ROOT)})
        due = self.config.stat().st_mtime + 15 * 86400
        extra = self.home / "custom tools"
        self.setup_clients(clients=tuple(install.CLIENT_DIRS), skills_dirs=[extra])
        config = json.loads(self.config.read_bytes())
        self.assertEqual(config["next_update_prompt"], due)
        self.assertEqual(len(config["skill_dirs"]), 4)
        for path in [extra, *(self.home / sub for sub in install.CLIENT_DIRS.values())]:
            self.assertEqual((path / "designx/SKILL.md").read_text(encoding="utf-8"),
                             install.USER_SKILL)
            self.assertFalse((path / "designx-update").exists())
        removed = extra / "designx/SKILL.md"
        removed.unlink()
        self.setup_clients(refresh=True)
        self.assertFalse(removed.exists())

        edited = self.home / ".agents/skills/designx/SKILL.md"
        edited.write_text("My custom instructions", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "different Skill"):
            self.setup_clients(refresh=True)
        self.assertEqual(edited.read_text(encoding="utf-8"), "My custom instructions")

    def test_retires_only_managed_standalone_update_skills(self):
        extra = self.home / "custom tools"
        self.setup_clients(clients=["codex", "claude-code"], skills_dirs=[extra])
        default_legacy = self.home / ".agents/skills/designx-update/SKILL.md"
        saved_legacy = extra / "designx-update/SKILL.md"
        custom = self.home / ".claude/skills/designx-update/SKILL.md"
        for path in (default_legacy, saved_legacy, custom):
            path.parent.mkdir()

        managed_content = "A known legacy launcher\n"
        default_legacy.write_text(managed_content, encoding="utf-8")
        saved_legacy.write_text(managed_content, encoding="utf-8")
        custom.write_text("My custom update procedure", encoding="utf-8")
        attachment = saved_legacy.with_name("notes.txt")
        attachment.write_text("User notes", encoding="utf-8")

        managed_hash = hashlib.sha256(managed_content.encode("utf-8")).hexdigest()
        with patch.object(install, "LEGACY_UPDATE_SKILL_HASHES", {managed_hash}):
            self.setup_clients(library_only=True)
            self.assertTrue(default_legacy.is_file())
            self.setup_clients(clients=["codex"])
            self.assertFalse(default_legacy.parent.exists())
            self.assertTrue(saved_legacy.is_file())
            self.setup_clients(refresh=True)

        self.assertFalse(saved_legacy.exists())
        self.assertEqual(attachment.read_text(encoding="utf-8"), "User notes")
        self.assertEqual(custom.read_text(encoding="utf-8"), "My custom update procedure")

    def test_library_only_and_explicit_client(self):
        self.setup_clients(library_only=True)
        self.setup_clients(refresh=True)
        self.assertFalse((self.home / ".agents").exists())
        self.setup_clients(clients=["claude-code"])
        self.assertTrue((self.home / ".claude/skills/designx/SKILL.md").is_file())
        self.assertFalse((self.home / ".agents").exists())


class LocalTools(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="dx 兼容性 ")
        self.addCleanup(tmp.cleanup)
        self.workspace = Path(tmp.name).resolve()
        self.tools = DesignXTools(self.workspace)
        self.item = "items/poster/tpl-" + "a" * 20
        folder = self.workspace / self.item
        folder.mkdir(parents=True)
        (folder / "SKILL.en.md").write_text("深圳 café — 東京", encoding="utf-8")
        entries = [self.item]
        for key in ("blue", "flat", "Shenzhen", "travel", "advertising", "event"):
            entries = [{key: entries}]
        (self.workspace / "catalog.json").write_text(
            json.dumps({"_meta": {"schema_version": "5.0"}, "poster": entries}), encoding="utf-8")

    def cli(self, *args, request=None, expected=0):
        p = subprocess.run([sys.executable, "-B", str(ROOT / "dx"), *args], cwd=self.workspace,
                           env={**os.environ, "PYTHONIOENCODING": "ascii"},
                           input=json.dumps(request, ensure_ascii=False).encode("utf-8"),
                           capture_output=True, timeout=30)
        self.assertEqual(p.returncode, expected, p.stderr)
        return json.loads(p.stdout)

    def test_catalog_and_template(self):
        request = {"name": "designx_search", "arguments": {"query": "Shenzhen poster", "limit": 1}}
        result = self.cli("tool", "--directory", ".", request=request)
        self.assertEqual(result["results"][0]["skill_path"], self.item)
        self.assertEqual(self.cli("search", "Shenzhen poster", "--directory", "."), result)
        selected = self.cli("tool", "--directory", ".", request={
            "name": "designx_template", "arguments": {"skill_path": self.item}})
        self.assertEqual(selected["reference"], "深圳 café — 東京")
        bad = self.cli("tool", request={"name": "designx_search", "arguments": {"query": "深圳", "limit": -1}},
                       expected=1)
        self.assertIn("error", bad)

    def test_exclusions_on_cli_and_tool(self):
        result = self.cli("search", "Shenzhen", "--directory", ".", "--exclude", self.item)
        self.assertEqual(result["results"], [])
        request = {"name": "designx_search", "arguments": {
            "query": "Shenzhen", "shown_ids": [self.item.split("/")[-1]]}}
        self.assertEqual(self.cli("tool", "--directory", ".", request=request), result)
        self.assertEqual(self.tools.designx_search("Shenzhen")["results"][0]["skill_path"], self.item)

    def test_schemas_and_all_workflows(self):
        schemas = self.cli("tools")["tools"]
        self.assertEqual({s["name"] for s in schemas}, set(self.tools.methods))
        self.assertTrue(all(not s["inputSchema"]["additionalProperties"] for s in schemas))
        skills = self.cli("doctor", "--directory", ".")["skills"]
        self.assertTrue({"designx", "designx-update", "ms-clone", "clone", "imagegen", "aixio-fallback"} <= set(skills))
        self.assertEqual(set(skills), set(skill_index()))
        for name in skills:
            self.assertTrue(self.tools.designx_skill(name)["markdown"].startswith("---"))

    def test_rejects_untrusted_arguments(self):
        for bad in [
            {"name": "shell"}, {"name": "designx_info", "arguments": {"directory": ".."}},
            {"name": "designx_search", "arguments": {"limit": True, "query": "poster"}},
            {"name": "designx_search", "arguments": {"query": "poster", "shown_ids": "tpl-123"}},
            {"name": "designx_search", "arguments": {"query": "poster", "shown_ids": [None]}},
            {"name": "designx_template", "arguments": {"skill_path": "../../.env"}},
            {"name": "designx_skill", "arguments": {"name": "../README.md"}},
        ]:
            with self.subTest(bad=bad), self.assertRaises((ValueError, TypeError)):
                self.tools.call(bad)

    def test_provider_declarations(self):
        common = self.cli("tools")["tools"]
        for style in ("chat-completions", "responses", "anthropic", "gemini"):
            with self.subTest(style=style):
                tools = self.cli("tools", "--format", style)["tools"]
                if style == "gemini":
                    tools = tools[0]["functionDeclarations"]
                if style == "chat-completions":
                    tools = [entry["function"] for entry in tools]
                field = {"anthropic": "input_schema", "gemini": "parametersJsonSchema"}.get(style, "parameters")
                self.assertEqual([tool["name"] for tool in tools], [tool["name"] for tool in common])
                self.assertEqual([tool[field] for tool in tools], [tool["inputSchema"] for tool in common])

    @unittest.skipUnless(find_spec("mcp"), "Install optional MCP dependency")
    def test_stdio_interoperability(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def communicate():
            params = StdioServerParameters(command=sys.executable, args=[
                "-B", str(ROOT / "dx"), "mcp", "--directory", str(self.workspace)])
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    handshake = await session.initialize()
                    self.assertEqual(handshake.serverInfo.name, "DesignX")
                    names = {tool.name for tool in (await session.list_tools()).tools}
                    self.assertEqual(names, set(self.tools.methods))
                    for name, args in (("designx_info", {}), ("designx_skill", {"name": "designx-update"}),
                                       ("designx_search", {"query": "Shenzhen"}),
                                       ("designx_template", {"skill_path": self.item})):
                        result = await session.call_tool(name, arguments=args)
                        self.assertFalse(result.isError, result.content)
                        self.assertEqual(json.loads(result.content[0].text), self.tools.methods[name](**args))

        asyncio.run(asyncio.wait_for(communicate(), timeout=60))


if __name__ == "__main__":
    unittest.main()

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
        self.assertEqual(self.cli("search", "Shenzhen poster", "--limit", "1", "--directory", "."), result)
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

    def test_multilingual_search_on_cli_and_tool(self):
        (self.workspace / self.item / "metadata.json").write_text(
            json.dumps({"aspect_ratios": ["4:5"]}), encoding="utf-8")
        # An unreadable test index should retain both the match and its coverage warning.
        (self.workspace / "search-index.sqlite3").write_bytes(b"invalid index")
        args = {"query": "cityscape", "variants": ["街並み", "Shenzhen"],
                "template_type": "Poster", "aspect_ratio": "4:5", "limit": 1}
        result = self.cli("tool", "--directory", ".", request={"name": "designx_search", "arguments": args})
        self.assertTrue(result["warnings"])
        self.assertEqual([row["skill_path"] for row in result["results"]], [self.item])
        self.assertEqual(result["results"][0]["matched_query"], "Shenzhen")
        cli = ("search", "cityscape", "--directory", ".", "--variant", "街並み", "--variant", "Shenzhen",
               "--type", "Poster", "--aspect-ratio", "4:5", "--limit", "1", "--no-previews")
        self.assertEqual(self.cli(*cli), result)
        self.assertEqual(self.cli(*cli, "--exclude", self.item)["results"], [])
        for change in ({"template_type": "Business Card"}, {"aspect_ratio": "5:4"},
                       {"shown_ids": [self.item.split("/")[-1]]}, {"variants": []}):
            self.assertEqual(self.tools.designx_search(**{**args, **change}, strict=True)["results"], [])
        self.assertEqual(self.tools.designx_search("Shenzhen", variants=[]), self.tools.designx_search("Shenzhen"))

    def test_short_list_expands_by_default_and_strict_opts_out(self):
        (self.workspace / self.item / "metadata.json").write_text(
            json.dumps({"aspect_ratios": ["4:5"], "aspect_ratio_keywords": ["portrait"]}), encoding="utf-8")
        base = ("--directory", ".", "--type", "Poster", "--aspect-ratio", "4:5", "--limit", "1", "--no-previews")
        cli = self.cli("search", "cityscape", *base, "--broader", "coast", "--broader", "Shenzhen")
        args = {"query": "cityscape", "template_type": "Poster", "aspect_ratio": "4:5", "limit": 1}
        result = self.cli("tool", "--directory", ".", request={
            "name": "designx_search", "arguments": {**args, "broader_queries": ["coast", "Shenzhen"]}})
        self.assertEqual(cli, result)
        row, = result["results"]
        self.assertEqual(row["matched_query"], "Shenzhen")
        self.assertEqual(row["relaxed_filters"], ["query"])
        self.assertEqual(row["aspect_ratios"], ["4:5"])
        excluded = self.tools.designx_search(**args, broader_queries=["Shenzhen"], shown_ids=[self.item])
        self.assertEqual(excluded["results"], [])
        strict = self.cli("search", "cityscape", *base, "--strict")
        self.assertEqual(strict, self.tools.designx_search(**args, strict=True))
        self.assertEqual(strict["results"], [])
        exact = self.tools.designx_search("Shenzhen", limit=1, broader_queries=["travel"])
        self.assertFalse(exact["results"][0].get("relaxed_filters"))
        wider = self.tools.designx_search("Shenzhen", aspect_ratio="9:16")
        self.assertIn("aspect_ratio", wider["results"][0]["relaxed_filters"])
        self.assertEqual(wider["results"][0]["aspect_ratios"], ["4:5"])
        self.assertEqual(self.tools.designx_search("Shenzhen", aspect_ratio="9:16", strict=True)["results"], [])

    def test_search_arguments_remain_literal_and_previews_are_cli_only(self):
        phrases = ["--no-previews", "深圳 市场", "fête", "海" * 1024, "--exclude=x"]
        fallback = ["--strict", "sea coast", "城" * 1024]
        response = subprocess.CompletedProcess([], 0, b'{"results":[]}')
        with patch("host_tools.subprocess.run", return_value=response) as run:
            self.tools.designx_search("--limit=3", variants=phrases, template_type="--scenario=test",
                                      shown_ids=[self.item], aspect_ratio="4:5", broader_queries=fallback)
            cmd = run.call_args.args[0]
            self.assertEqual([value for value in cmd if value.startswith("--variant=")],
                             ["--variant=" + phrase for phrase in phrases])
            self.assertEqual([value for value in cmd if value.startswith("--broader=")],
                             ["--broader=" + phrase for phrase in fallback])
            self.assertNotIn("--strict", cmd)
            for value in ("--query=--limit=3", "--type=--scenario=test", "--aspect-ratio=4:5",
                          "--exclude-stdin", "--no-previews", "--adaptive"):
                self.assertIn(value, cmd)
            self.assertEqual(json.loads(run.call_args.kwargs["input"]), [self.item])
            self.tools.search("Shenzhen", 1, previews=True, variants=phrases, template_type="x" * 128)
            self.assertNotIn("--no-previews", run.call_args.args[0])
            self.assertIn("--type=" + "x" * 128, run.call_args.args[0])
            self.assertIn("--adaptive", run.call_args.args[0])
            self.tools.designx_search("Shenzhen", strict=True)
            self.assertNotIn("--adaptive", run.call_args.args[0])
            self.assertNotIn("--strict", run.call_args.args[0])

    def test_invalid_variants_and_template_types(self):
        invalid = {
            "variants": ("深圳", 1, {}, ["term"] * 6, [None], [5], [""], ["\u3000"], ["a\0b"], ["x" * 1025]),
            "broader_queries": ("coast", 1, {}, [], ["term"] * 4, [None], [5], [""], ["\u3000"],
                                ["a\0b"], ["x" * 1025]),
            "strict": (0, 1, None, "false", [], {}),
            "template_type": (["Poster"], True, 3, "", "   ", "\0", "x" * 129),
        }
        with patch("host_tools.subprocess.run") as run:
            for name, values in invalid.items():
                for value in values:
                    with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, name):
                        self.tools.call({"name": "designx_search", "arguments": {"query": "test", name: value}})
            with self.assertRaisesRegex(ValueError, "strict.*broader_queries"):
                self.tools.designx_search("cityscape", strict=True, broader_queries=["Shenzhen"])
            run.assert_not_called()
        conflict = self.cli("search", "topic", "--directory", ".", "--broader", "coast", "--strict", expected=1)
        self.assertIn("--strict", conflict["error"])
        extra = ["--broader", "theme"] * 4
        self.assertIn("broader_queries", self.cli("search", "topic", "--directory", ".", *extra, expected=1)["error"])
        extra = ["--variant", "theme"] * 6
        self.assertIn("variants", self.cli("search", "topic", "--directory", ".", *extra, expected=1)["error"])
        self.assertIn("--type", self.cli("search", "topic", "--directory", ".", "--type", "Poster",
                                        "--type", "Menu", expected=1)["error"])

    def test_schemas_and_all_workflows(self):
        schemas = self.cli("tools")["tools"]
        self.assertEqual({s["name"] for s in schemas}, set(self.tools.methods))
        self.assertTrue(all(not s["inputSchema"]["additionalProperties"] for s in schemas))
        search = next(s for s in schemas if s["name"] == "designx_search")
        self.assertIn("English", search["description"])
        self.assertIn("relaxed_filters", search["description"])
        self.assertEqual(search["inputSchema"]["required"], ["query"])
        properties = search["inputSchema"]["properties"]
        self.assertEqual(properties["variants"], {"type": "array", "maxItems": 5,
                                                  "items": {"type": "string", "minLength": 1, "maxLength": 1024}})
        self.assertEqual(properties["template_type"], {"type": "string", "minLength": 1, "maxLength": 128})
        self.assertEqual(properties["strict"], {"type": "boolean", "default": False})
        self.assertEqual(properties["broader_queries"], {"type": "array", "minItems": 1, "maxItems": 3,
                                                         "items": properties["variants"]["items"]})
        skills = self.cli("doctor", "--directory", ".")["skills"]
        self.assertTrue({"designx", "designx-update", "ms-clone", "clone", "imagegen", "aixio-fallback", "code2video"} <= set(skills))
        video = self.cli("tool", request={"name": "designx_skill", "arguments": {"name": "code2video"}})
        self.assertEqual(video["path"], "code2video/SKILL.md")
        self.assertEqual(video["markdown"], (ROOT / video["path"]).read_text(encoding="utf-8"))
        self.assertEqual(set(skills), set(skill_index()))
        for name in skills:
            self.assertTrue(self.tools.designx_skill(name)["markdown"].startswith("---"))

    def test_layer_splitting_messages(self):
        workflow = self.cli("tool", request={"name": "designx_skill"})
        messages = workflow["layer_splitting"]["zh"]
        self.assertEqual(messages["option_1"], messages["option_1_basic"] + "可使用账户中的免费体验额度。")
        self.assertNotIn("免费", messages["option_1_basic"])
        self.assertNotIn("积分", messages["option_1"])
        self.assertEqual(messages["confirm_total"].format(balance=80.5, credits=20, remaining=60.5),
                         "当前余额 80.5 积分，本次预计消耗 20 积分，预计剩余 60.5 积分。确认开始吗？")
        warning = messages["insufficient"].format(balance=12.5, credits=20, shortfall=7.5)
        self.assertIn("当前余额 12.5 积分，本次需要 20 积分，还差 7.5 积分", warning)
        self.assertIn("[Aixio 官网](https://aixio.app/)", warning)
        self.assertNotIn("确认开始", warning)
        for key, message in messages.items():
            if key != "insufficient":
                self.assertNotIn("充值", message)
                self.assertNotIn("https://aixio.app/", message)
        for count, expected in [(1, "1–2"), (4, "4–8"), (12, "12–24")]:
            estimate = messages["estimate"].format(count=count, upper=2 * count)
            self.assertEqual(estimate, f"Aixio 拆层预计需要 {expected} 分钟（共 {count} 张图）。")
        self.assertEqual(messages["elapsed"].format(elapsed="46 秒"), "已用时 46 秒")
        self.assertIn("32 秒", messages["waiting"].format(wait="32 秒"))
        delayed = messages["delayed"].format(status="仍在排队", next_check="30 秒后再查")
        self.assertIn("仍在排队", delayed)
        self.assertIn("30 秒后再查", delayed)
        self.assertIn("尚未提交", messages["import_blocked"])
        verified = messages["verified"].format(pages=1, text_boxes=17, pictures=12)
        self.assertIn("17 个可编辑文本框和 12 张独立图片", verified)
        for key in ("confirm_total", "insufficient", "estimate", "elapsed", "waiting", "delayed", "import_blocked", "verified"):
            self.assertIn(f"zh.{key}", workflow["markdown"])
            self.assertNotIn("1/1", messages[key])
        self.assertNotIn("layer_splitting", self.tools.designx_skill("imagegen"))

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
                    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                    self.assertEqual(set(tools), set(self.tools.methods))
                    schema = tools["designx_search"].inputSchema
                    self.assertEqual(schema["required"], ["query"])
                    self.assertTrue({"variants", "template_type"} <= schema["properties"].keys())
                    self.assertEqual(schema["properties"]["strict"], {"type": "boolean", "default": False})
                    self.assertEqual(schema["properties"]["broader_queries"]["maxItems"], 3)
                    for name, args in (("designx_info", {}), ("designx_skill", {}),
                                       ("designx_skill", {"name": "designx-update"}),
                                       ("designx_skill", {"name": "code2video"}),
                                       ("designx_search", {"query": "Shenzhen"}),
                                       ("designx_search", {"query": "cityscape", "strict": True}),
                                       ("designx_search", {"query": "cityscape", "broader_queries": ["Shenzhen"]}),
                                       ("designx_search", {"query": "cityscape", "variants": ["街並み", "Shenzhen"],
                                                           "template_type": "Poster"}),
                                       ("designx_template", {"skill_path": self.item})):
                        result = await session.call_tool(name, arguments=args)
                        self.assertFalse(result.isError, result.content)
                        self.assertEqual(json.loads(result.content[0].text), self.tools.methods[name](**args))
                    for bad in ({"variants": ["Shenzhen"] * 6}, {"broader_queries": [" "]},
                                {"strict": True, "broader_queries": ["Shenzhen"]}, {"strict": "false"}):
                        invalid = await session.call_tool("designx_search", arguments={"query": "cityscape", **bad})
                        self.assertTrue(invalid.isError, bad)

        asyncio.run(asyncio.wait_for(communicate(), timeout=60))


if __name__ == "__main__":
    unittest.main()

"""Review decisions and official receipts use isolated local working copies."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "hf": "https://huggingface.co/datasets/AIXIO/DesignX/discussions/1",
    "ms": "https://modelscope.cn/datasets/AIXIO/DesignX-MS/feedback/issueDetail/1",
}
TIME = "2026-12-08T12:25:00Z"


class ReviewRegressionTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory(prefix="DesignX review ")))

    def command(self, platform, module, action, *options, entries=None, error=None):
        script = ROOT / f"DX-{platform}-command/commands/merge/scripts/review_{module}.py"
        command = [sys.executable, "-B", str(script), "--database", str(self.folder / platform), action, *options]
        if entries is not None:
            batch = self.folder / "entries.json"
            batch.write_text(json.dumps(entries), encoding="utf-8")
            command.extend(["--entries", str(batch)])
        result = subprocess.run(command, text=True, capture_output=True, timeout=30)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_new_and_missing_ledgers(self):
        for platform in SOURCES:
            with self.subTest(platform=platform):
                self.command(platform, "decisions", "init")
                self.assertEqual(self.command(platform, "decisions", "list", "--reviewer", "bob"), {"decisions": []})
                self.assertEqual(self.command(platform, "updates", "list"), {"operations": []})
                self.command(platform, "decisions", "init", error="already exists")
                (self.folder / platform).rename(self.folder / (platform + "-moved"))
                self.command(platform, "decisions", "list", "--reviewer", "bob", error="existing SQLite")
                self.command(platform, "updates", "list", error="existing SQLite")
                self.assertFalse((self.folder / platform).exists())

    def test_reason_change_rolls_back_whole_batch(self):
        for platform, url in SOURCES.items():
            with self.subTest(platform=platform):
                args = (platform, "decisions", "record", "--reviewer", "bob")
                first = dict(contributor="alice", item_id="tpl-" + "a" * 20, content_sha256="a" * 64,
                             decision="rejected", reason="contrast", timestamp=TIME, discussion_url=url,
                             source_repo="alice/DesignX", source_revision="f" * 40, source_operations_path="operations.json")
                other = dict(first, item_id="tpl-" + "b" * 20, decision="approved", reason="")
                self.assertEqual(self.command(*args, entries=[first])["added"], 1)
                self.assertEqual(self.command(*args, entries=[dict(first, reason=" contrast ")])["added"], 0)
                self.command(*args, entries=[other, dict(first, reason="spacing")], error=first["item_id"])
                saved = self.command(platform, "decisions", "list", "--reviewer", "bob")["decisions"]
                self.assertEqual([(row["item_id"], row["reason"]) for row in saved], [(first["item_id"], "contrast")])
                self.assertEqual(self.command(*args, entries=[other])["added"], 1)

    def test_receipts_split_previous_commits_and_retry_without_a_new_round(self):
        for platform, url in SOURCES.items():
            with self.subTest(platform=platform):
                args = (platform, "updates", "append", "--contributor", "alice", "--at", TIME, "--official-commit")
                entries = []
                for c in ("a", "d"):
                    item = "tpl-" + c * 20
                    entries.append(dict(op="add", item_id=item, path=f"items/poster/{item}",
                                        bundle_path=f"bundles/{item}.zip", bundle_sha256=c * 64,
                                        discussion_url=url, source=dict(repo_id="alice/DesignX",
                                            revision="f" * 40, operations_path="operations.json")))
                first = self.command(*args, "1" * 40, entries=entries[:1])
                mixed = self.command(*args, "2" * 40, entries=entries)
                self.assertEqual(mixed["added"], 1)
                self.assertEqual(mixed["previously_applied"], first["operations"])
                history = self.command(platform, "updates", "list", "--official-commit", "2" * 40)
                self.assertEqual(mixed["operations"], history["operations"])
                self.assertEqual([op["item_id"] for op in history["operations"]], [entries[-1]["item_id"]])
                retry = self.command(*args, "2" * 40, entries=entries)
                self.assertEqual(retry, dict(mixed, added=0))
                self.assertEqual([row["round"] for row in self.command(platform, "updates", "list")["operations"]], [1, 2])


if __name__ == "__main__":
    unittest.main()

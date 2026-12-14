"""Check all shipped workflows, including command startup outside the checkout."""
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/designx/scripts"))
sys.path.insert(0, str(ROOT / "designx-update/scripts"))
import github_update
from host_tools import SKILL_ROOTS, skill_index
from portable_files import is_portable_path, portable_path_key


def workflows():
    yield ROOT / "dx"
    yield ROOT / "README.md"
    for folder in SKILL_ROOTS:
        for path in (ROOT / folder).rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                yield path


class RepositoryTest(unittest.TestCase):
    def test_portable_names_and_python(self):
        names = {}
        for path in workflows():
            relative = path.relative_to(ROOT).as_posix()
            self.assertTrue(is_portable_path(relative), relative)
            key = portable_path_key(relative)
            self.assertNotIn(key, names, relative)
            names[key] = relative
            if path.suffix == ".py" or path.name == "dx":
                compile(path.read_bytes(), relative, "exec")

    @unittest.skipUnless(find_spec("yaml"), "Install PyYAML for the Skill checks")
    def test_skill_manifests_and_relative_links(self):
        import yaml
        for name, file in skill_index().items():
            meta = yaml.safe_load(file.read_text(encoding="utf-8").split("---", 2)[1])
            self.assertEqual(meta["name"], name)
            self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
            self.assertLessEqual(len(name), 64)
            self.assertTrue(0 < len(meta["description"]) <= 1024)
        for file in workflows():
            if file.suffix != ".md":
                continue
            for href in re.findall(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)", file.read_text(encoding="utf-8")):
                if ":" in href or href.startswith(("#", "/")):
                    continue
                linked = file.parent / unquote(href.split("#")[0])
                self.assertTrue(linked.exists(), f"{file} -> {href}")

    def test_git_preview_handles_case_and_unicode_aliases(self):
        with patch.object(github_update, "git", return_value="!! Café/\0"):
            edits, conflicts = github_update.local_changes(
                [{"path": "CAFE\u0301/item.json"}, {"path": "docs/NUL.txt"}, {"path": "ok.txt"}], [])
            self.assertEqual(edits, [])
            self.assertEqual(conflicts, ["CAFE\u0301/item.json", "docs/NUL.txt"])

    @unittest.skipUnless(find_spec("PIL"), "Install Pillow to check all image CLI entry points")
    def test_cli_help(self):
        scripts = [p for p in workflows() if p.name == "dx" or
                   (p.suffix == ".py" and "__main__" in p.read_text(encoding="utf-8"))]
        with TemporaryDirectory(prefix="DesignX 目录 ") as directory:
            def help_result(path):
                result = subprocess.run([sys.executable, "-B", str(path), "--help"], cwd=directory,
                                        env={**os.environ, "PYTHONIOENCODING": "ascii"},
                                        stdin=subprocess.DEVNULL, capture_output=True, timeout=35)
                return path, result
            with ThreadPoolExecutor(max_workers=4) as pool:
                for script, result in pool.map(help_result, scripts):
                    with self.subTest(script=script.relative_to(ROOT)):
                        self.assertEqual(result.returncode, 0, result.stderr[-600:])
                        self.assertIn(b"--help", result.stdout)
            self.assertFalse(list(Path(directory).iterdir()))


if __name__ == "__main__":
    unittest.main()

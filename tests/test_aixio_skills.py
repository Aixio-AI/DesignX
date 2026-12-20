"""Offline checks for automatic installation and safe recovery."""
from io import BytesIO
from pathlib import Path
import stat
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aixio-fallback/scripts"))
import official_skills as skills


def manifest(name):
    return f'---\nname: "{name}"\ndescription: Test\n---\n\n# {name}\n'.encode()


def response(data):
    stream = BytesIO(data)
    stream.status = 200
    stream.headers = {"Content-Length": str(len(data))}
    return stream


class OfficialSkillsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "本地 skills"
        self.fetch = self.enterContext(patch.object(skills, "build_opener")).return_value.open
        self.fetch.side_effect = lambda url, timeout: response(manifest(url.split("/")[-2]))

    def test_inspect_install_and_reuse(self):
        self.assertEqual(skills.install_skills(self.root, apply=False),
                         {"aixio": "missing", "aixio-design": "missing"})
        self.assertFalse(self.root.exists())
        self.fetch.assert_not_called()
        self.assertEqual(skills.install_skills(self.root, apply=True),
                         {"aixio": "installed", "aixio-design": "installed"})
        for call, name in zip(self.fetch.call_args_list, skills.SKILLS, strict=True):
            self.assertEqual(call.args[0], f"https://aixio.app/skills/{name}/SKILL.md")
            self.assertGreater(call.kwargs["timeout"], 0)
            self.assertEqual((self.root / name / "SKILL.md").read_bytes(), manifest(name))
        self.fetch.reset_mock()
        self.assertEqual(skills.install_skills(self.root, apply=True),
                         {"aixio": "present", "aixio-design": "present"})
        self.fetch.assert_not_called()

    def test_partial_failure_and_retry(self):
        self.fetch.side_effect = [TimeoutError(), response(manifest("aixio-design")), response(manifest("aixio"))]
        self.assertEqual(skills.install_skills(self.root, apply=True),
                         {"aixio": "download_failed", "aixio-design": "installed"})
        self.assertEqual(skills.install_skills(self.root, apply=True),
                         {"aixio": "installed", "aixio-design": "present"})

    def test_invalid_responses_leave_no_files(self):
        for bad in (b"not markdown", b"\xff", manifest("unrelated"), b"---\nname: aixio\n---\n",
                    manifest("aixio") + bytes(skills.MAX_BYTES)):
            self.fetch.side_effect = [response(bad), response(bad)]
            self.assertEqual(skills.install_skills(self.root, apply=True),
                             {"aixio": "download_failed", "aixio-design": "download_failed"})
        self.assertFalse(self.root.exists())

    def test_keep_conflicting_files_and_directories(self):
        path = self.root / "aixio" / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_bytes(manifest("custom"))
        (self.root / "aixio-design").write_bytes(b"mine")
        self.assertEqual(skills.install_skills(self.root, apply=True),
                         {"aixio": "conflict", "aixio-design": "conflict"})
        self.fetch.assert_not_called()
        self.assertEqual(path.read_bytes(), manifest("custom"))

    def test_race_during_download(self):
        path = self.root / "aixio" / "SKILL.md"

        def concurrent_setup(url, timeout):
            if url.endswith("/aixio/SKILL.md"):
                path.parent.mkdir(parents=True)
                path.write_bytes(b"custom")
            return response(manifest(url.split("/")[-2]))

        self.fetch.side_effect = concurrent_setup
        self.assertEqual(skills.install_skills(self.root, apply=True),
                         {"aixio": "conflict", "aixio-design": "installed"})
        self.assertEqual(path.read_bytes(), b"custom")

    def test_refuse_linked_destination(self):
        for link in (SimpleNamespace(st_mode=stat.S_IFLNK),
                     SimpleNamespace(st_mode=stat.S_IFDIR, st_reparse_tag=0xA0000003)):
            with patch.object(Path, "lstat", return_value=link):
                self.assertEqual(skills.install_skills(self.root, apply=True),
                                 {"aixio": "conflict", "aixio-design": "conflict"})
        self.fetch.assert_not_called()

    def test_write_failure_keeps_other_skill(self):
        original = Path.open

        def open_file(path, *args, **kwargs):
            if path.parent.name == "aixio":
                raise PermissionError()
            return original(path, *args, **kwargs)

        with patch.object(Path, "open", open_file):
            self.assertEqual(skills.install_skills(self.root, apply=True),
                             {"aixio": "write_failed", "aixio-design": "installed"})


if __name__ == "__main__":
    unittest.main()

"""Offline checks for the framework-neutral image entry point."""
import base64
import errno
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from imagegen.scripts import compatible_image, image_api, image_output


class ImagePortabilityTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="DesignX 空格 ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.profile = self.root / "配置.json"
        self.prompt = self.root / "海报 🏙.txt"
        self.prompt.write_text("深圳日落", encoding="utf-8-sig")

    def configure(self, provider, **fields):
        self.profile.write_text(json.dumps({"provider": provider, **fields}), encoding="utf-8-sig")

    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, "-B", image_api.__file__, "--config", self.profile, *args],
            env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONDONTWRITEBYTECODE": "1"},
            cwd=self.root, capture_output=True, encoding="utf-8", check=True,
        ).stdout

    def test_framework_entry_points(self):
        for provider in ("openai", "gemini", "modelscope", "compatible"):
            with self.subTest(provider=provider):
                options = ({"model": "local/image-v1", "base_url": "http://127.0.0.1:5000/v1"}
                           if provider == "compatible" else {})
                self.configure(provider, **options)
                status = json.loads(self.invoke("status"))
                self.assertEqual(status["anonymous_local"], provider == "compatible")
                self.assertIn("generate", status["supported_commands"])
                output = self.invoke("generate", "--prompt-file", self.prompt,
                                     "--out", "海报 1.png", "--dry-run")
                if provider == "openai":
                    output = json.loads(output)["outputs"][0]
                self.assertIn("海报 1.png", output)
                self.assertFalse((self.root / "海报 1.png").exists())

    def test_custom_endpoint_requires_explicit_credential(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "unused"}):
            self.configure("compatible", base_url="https://images.example.org/v1", model="custom")
            profile = image_api.load_profile(str(self.profile))
            with self.assertRaises(image_api.ProfileError):
                image_api.run_adapter(profile, "generate", ["--prompt", "test"])
        self.configure("compatible", base_url="http://images.example.org")
        with self.assertRaises(image_api.ProfileError):
            image_api.load_profile(str(self.profile))
        (self.root / "image.key").write_text("demo-key", encoding="utf-8-sig")
        self.configure("compatible", base_url="https://images.example.org/v1", api_key_file="image.key")
        profile = image_api.load_profile(str(self.profile))
        self.assertEqual(profile.credential(image_api.ADAPTERS["compatible"]), "demo-key")
        self.assertNotIn("demo-key", self.invoke("status"))

    def test_utf8_batch_and_edit(self):
        self.configure("openai")
        image = ROOT / "imagegen/assets/imagegen.png"
        preview = self.invoke("edit", "--prompt-file", self.prompt, "--image", image, "--dry-run")
        self.assertTrue(json.loads(preview)["prompt"].endswith("深圳日落"))
        jobs = self.root / "批次.jsonl"
        jobs.write_text('{"prompt":"深圳湾","out":"深圳湾.png"}', encoding="utf-8-sig")
        batch = self.invoke("generate-batch", "--input", jobs, "--out-dir", self.root, "--dry-run")
        self.assertEqual(Path(json.loads(batch)["outputs"][0]).name, "深圳湾.png")

    def test_install_without_hard_links(self):
        dest = self.root / "输出" / "海报.png"
        with patch("os.link", side_effect=OSError(errno.ENOTSUP, "no hard links")):
            image_output.save_image(b"first", dest, False)
            with self.assertRaises(FileExistsError):
                image_output.save_image(b"second", dest, False)
            self.assertEqual(dest.read_bytes(), b"first")
            image_output.save_image(b"second", dest, True)
            self.assertEqual(dest.read_bytes(), b"second")

    @unittest.skipUnless(find_spec("httpx") and find_spec("PIL"), "Requires httpx and Pillow")
    def test_compatible_generate_and_edit(self):
        import httpx
        from PIL import Image

        source = self.root / "输入.png"
        Image.new("RGB", (2, 2)).save(source)
        data = source.read_bytes()
        encoded = base64.b64encode(data).decode()
        client = httpx.Client
        calls = []

        def receive(request):
            calls.append(request.url.path)
            self.assertEqual(request.headers["authorization"], "Bearer fake")
            self.assertIn("深圳日落".encode(), request.content)
            if request.url.path.endswith("edits"):
                self.assertIn(data, request.content)
                self.assertNotIn(source.name.encode(), request.content)
            else:
                self.assertEqual(json.loads(request.content)["model"], "org/other-model")
            return httpx.Response(200, json={"data": [{"b64_json": encoded}]})

        def offline(**kwargs):
            self.assertFalse(kwargs["follow_redirects"])
            return client(transport=httpx.MockTransport(receive), **kwargs)

        config = {"DESIGNX_IMAGE_BASE_URL": "https://example.org/v1", "DESIGNX_IMAGE_API_KEY": "fake"}
        with patch.object(httpx, "Client", offline), patch.dict(os.environ, config):
            for command in ("generate", "edit"):
                out = self.root / (command + ".png")
                args = [command, "--model", "org/other-model", "--prompt-file", str(self.prompt), "--out", str(out)]
                if command == "edit":
                    args.extend(["--image", str(source)])
                with patch("builtins.print"):
                    self.assertEqual(compatible_image.main(args), 0)
                self.assertEqual(out.read_bytes(), data)
        self.assertEqual(calls, ["/v1/images/generations", "/v1/images/edits"])
        with self.assertRaises(ValueError):
            compatible_image._decode({"data": [{"url": "https://example.org/file"}]}, "PNG")

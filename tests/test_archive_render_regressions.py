"""Offline regression cases for catalog authoring and image provider responses."""
import base64
from contextlib import redirect_stderr, redirect_stdout
from importlib.util import find_spec
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
CLASSIFIER = ROOT / "classify-design-figure"
sys.path.insert(0, str(ROOT))
from imagegen.scripts import compatible_image, gemini_image, image_gen, modelscope_image


def sample(fmt="PNG", *, orientation=None):
    from PIL import Image

    image = Image.new("RGB", (40, 30), "white")
    image.paste("black", (0, 0, 10, 10))
    out = BytesIO()
    if orientation:
        image.getexif()[274] = orientation
    image.save(out, fmt, exif=image.getexif() if orientation else b"")
    return out.getvalue()


class TempCase(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="DesignX case ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)


@unittest.skipUnless(find_spec("PIL"), "Requires Pillow")
class ArchiveRegression(TempCase):
    def setUp(self):
        super().setUp()
        schema = (CLASSIFIER / "references/archive-schema.md").read_text(encoding="utf-8")
        examples = re.findall(r"```json\n(.*?)\n```", schema, re.S)
        self.record, catalog = map(json.loads, examples[:2])
        self.catalog = self.root / "catalog.json"
        self.catalog.write_text(json.dumps({"_meta": catalog["_meta"]}), encoding="utf-8")
        self.assets = self.root / "pages"
        self.assets.mkdir()
        (self.assets / "cover.png").write_bytes(sample())

    def cli(self, script, *args, error=None):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", script, *args],
            cwd=self.root, capture_output=True, encoding="utf-8", timeout=20,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def archive(self, instructions="Use a full-width headline above the product.", *, error=None):
        record = self.root / "candidate.json"
        record.write_text(json.dumps(self.record), encoding="utf-8")
        skill = self.root / "SKILL.en.md"
        skill.write_text(instructions, encoding="utf-8")
        return self.cli(CLASSIFIER / "scripts/archive_template.py", "--record", record,
                        "--asset", self.assets, "--library", self.root, "--english-skill", skill, error=error)

    def test_schema_example_and_placeholder(self):
        result = self.archive("TODO")
        self.assertEqual(result["status"], "created")
        target = self.root / result["skill_path"]
        self.assertFalse(json.loads((target / "metadata.json").read_text("utf-8"))["generation_ready"])
        self.assertEqual((target / "SKILL.en.md").read_bytes(), b"TODO")
        self.assertEqual(self.archive("TODO")["status"], "duplicate")
        self.record["vocabulary_decisions"].pop()
        (self.assets / "second.png").write_bytes(sample())
        self.archive(error="missing vocabulary decision for style:high_contrast")

    def test_alias_is_canonical_and_survives_repeat_rebuild(self):
        catalog = json.loads(self.catalog.read_text(encoding="utf-8"))
        catalog["_meta"]["aliases"]["subject"]["手机"] = "Apple iPhone"
        self.catalog.write_text(json.dumps(catalog), encoding="utf-8")
        self.record["subject"] = "手机"
        decision = next(d for d in self.record["vocabulary_decisions"] if d["facet"] == "subject")
        decision["term"] = "手机"
        result = self.archive("Center the hero product. Keep the headline clear.\nTODO: optional subtitle.")
        meta = json.loads((self.root / result["skill_path"] / "metadata.json").read_text("utf-8"))
        self.assertEqual(meta["subject"], "Apple iPhone")
        self.assertTrue(meta.get("generation_ready", True))
        for options in ([], ["--apply"], ["--apply"]):
            result = self.cli(CLASSIFIER / "scripts/rebuild_catalog_facets.py", "--library", self.root, *options)
            self.assertEqual(result["alias_conflicts"][0]["alias"], "手机")
            self.assertEqual(result["subject_nodes"], {"Apple iPhone": 1})
            saved = json.loads(self.catalog.read_text("utf-8"))
            self.assertEqual(saved["_meta"]["aliases"]["subject"]["手机"], "Apple iPhone")

    def test_inspection_and_archive_use_nested_pages_in_display_orientation(self):
        original = sample("JPEG", orientation=6)
        (self.assets / "inside").mkdir()
        (self.assets / "inside/second.jpg").write_bytes(original)
        report = self.cli(ROOT / "rewrite-reverse-image-prompt/scripts/inspect_images.py", self.assets)
        target = self.root / self.archive()["skill_path"]
        meta = json.loads((target / "metadata.json").read_text("utf-8"))
        for pages in (report["images"], meta["image_geometry"]):
            self.assertEqual([(page["width"], page["height"]) for page in pages], [(40, 30), (30, 40)])
        self.assertEqual((target / "assets" / meta["reference_assets"][1]).read_bytes(), original)


@unittest.skipUnless(find_spec("PIL"), "Requires Pillow")
class ImageRegression(TempCase):
    def test_corrupt_response_cannot_replace_last_good_file(self):
        png = sample()
        dest = self.root / "image.png"
        dest.write_bytes(png)
        args = ["generate", "--prompt", "test", "--out", str(dest), "--force"]
        with patch.dict(os.environ, GEMINI_API_KEY="test", MODELSCOPE_API_KEY="test"):
            damaged_end = png[:-1] + bytes([png[-1] ^ 1])
            truncated = [png[:-n] for n in range(1, 13)]
            for raw in (b"", png[:32], png[:len(png) // 2], *truncated, damaged_end, png):
                encoded = base64.b64encode(raw).decode()
                part = {"type": "image", "mime_type": "image/png", "data": encoded}
                response = {"steps": [{"type": "model_output", "content": [part]}]}
                for provider, method, reply in ((gemini_image, "_call_api", response),
                                                (modelscope_image, "_generate", raw)):
                    with self.subTest(provider=provider.__name__, size=len(raw)), \
                            patch.object(provider, method, return_value=reply), \
                            redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                        self.assertEqual(provider.main(args), 0 if raw == png else 1)
                        self.assertEqual(dest.read_bytes(), png)

    def test_incomplete_pixels_in_jpeg_are_rejected(self):
        raw = sample("JPEG")[:-12]
        encoded = base64.b64encode(raw).decode()
        with self.assertRaises(ValueError):
            compatible_image._decode({"data": [{"b64_json": encoded}]}, "JPEG")
        dest = self.root / "file.jpg"
        with self.assertRaises(ValueError):
            image_gen._decode_write_and_downscale([encoded], [dest], force=True,
                downscale_max_dim=None, downscale_suffix="-web", output_format="jpeg")
        self.assertFalse(dest.exists())

    def test_converted_image_keeps_exif_display_orientation(self):
        from PIL import Image, ImageOps
        for orientation in range(1, 9):
            with self.subTest(orientation=orientation):
                original = sample("JPEG", orientation=orientation)
                self.assertEqual(modelscope_image._convert_image(original, "JPEG"), original)
                png = modelscope_image._convert_image(original, "PNG")
                with Image.open(BytesIO(png)) as converted, Image.open(BytesIO(original)) as source:
                    expected = ImageOps.exif_transpose(source)
                    self.assertEqual(converted.size, expected.size)
                    self.assertEqual(converted.tobytes(), expected.tobytes())

    def test_downscaled_copy_keeps_exif_display_orientation(self):
        from PIL import Image
        original = sample("JPEG", orientation=6)
        thumb = image_gen._downscale_image_bytes(original, max_dim=20, output_format="jpeg")
        with Image.open(BytesIO(thumb)) as image:
            self.assertEqual(image.size, (15, 20))
            # The black upper-left corner moves to the upper right under EXIF 6.
            self.assertLess(image.getpixel((12, 2))[0], 60)
            self.assertGreater(image.getpixel((2, 2))[0], 190)

    def batch(self, rows, *options):
        jobs = self.root / "jobs.jsonl"
        jobs.write_text("# jobs\n" + "\n".join(map(json.dumps, rows)), encoding="utf-8")
        args = ["image_gen.py", "generate-batch", "--input", str(jobs), "--out-dir", str(self.root),
                "--model", "gpt-image-1.5", "--size", "2048x1152",
                "--output-format", "webp", "--output-compression", "80", *options]
        with patch.object(sys, "argv", args), patch.dict(os.environ, OPENAI_API_KEY="test"):
            return image_gen.main()

    def test_effective_batch_parameters_match_dry_run(self):
        rows = [{"prompt": "first", "model": "gpt-image-2"},
                {"prompt": "second", "size": "1024x1536", "output_format": "png"},
                {"prompt": "third", "size": "1024x1024", "output_format": "jpeg"}]
        submitted = []

        async def generate(**payload):
            submitted.append(payload)
            data = base64.b64encode(sample(payload["output_format"].upper())).decode()
            return SimpleNamespace(data=[SimpleNamespace(b64_json=data)])

        client = SimpleNamespace(images=SimpleNamespace(generate=generate))
        with patch.object(image_gen, "_create_async_client", return_value=client), \
                patch.object(image_gen, "_print_request") as preview, \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(self.batch(rows, "--dry-run"), 0)
            self.assertEqual(self.batch(rows), 0)
        self.assertEqual([job.get("output_compression") for job in submitted], [80, None, 80])
        self.assertNotIn("output_compression", submitted[1])
        self.assertEqual([job["size"] for job in submitted], ["2048x1152", "1024x1536", "1024x1024"])
        for call, submitted_job in zip(preview.call_args_list, submitted, strict=True):
            props = {k: v for k, v in call.args[0].items()
                     if k not in {"job", "endpoint", "outputs", "outputs_downscaled"}}
            self.assertEqual(props, submitted_job)

    def test_bad_job_reports_line_before_live_requests(self):
        with patch.object(image_gen, "_create_async_client") as create, redirect_stderr(StringIO()) as errors:
            with self.assertRaises(SystemExit):
                self.batch([{"prompt": "good", "model": "gpt-image-2"}, {"prompt": "bad"}])
        create.assert_not_called()
        self.assertIn("line 3", errors.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Offline checks with small, generated presentation packages."""
from base64 import b64decode
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile


SCRIPTS = Path(__file__).resolve().parents[1] / "aixio-fallback/scripts"
sys.path.insert(0, str(SCRIPTS))
from check_pptx import inspect_pptx


R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="{R}"')
RELS = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
PIC = '<p:pic><p:blipFill><a:blip r:embed="art"/></p:blipFill></p:pic>'
TEXT = '<p:sp><p:txBody><a:p><a:r><a:t>Title</a:t></a:r></a:p></p:txBody></p:sp>'


def parts(*slides):
    ids = "".join(f'<p:sldId id="{256+i}" r:id="s{i}"/>' for i in range(len(slides)))
    deck = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.'
            'openxmlformats-officedocument.presentationml.presentation.main+xml"/></Types>'),
        "ppt/presentation.xml": f'<p:presentation {NS}><p:sldIdLst>{ids}</p:sldIdLst></p:presentation>',
        "ppt/media/art.gif": b64decode("R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=="),
    }
    links = []
    for i, shapes in enumerate(slides):
        name = f"slide{len(slides)-i}.xml"  # Reverse file order relative to slide order.
        links.append(f'<Relationship Id="s{i}" Type="{R}/slide" Target="slides/{name}"/>')
        deck[f"ppt/slides/{name}"] = (
            f'<p:sld {NS}><p:cSld><p:spTree>{shapes}</p:spTree></p:cSld></p:sld>')
        if "<p:pic" in shapes:
            deck[f"ppt/slides/_rels/{name}.rels"] = (
                f'{RELS}<Relationship Id="art" Type="{R}/image" Target="../media/art.gif"/></Relationships>')
    deck["ppt/_rels/presentation.xml.rels"] = RELS + "".join(reversed(links)) + "</Relationships>"
    return deck


class CheckPptxTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "example.pptx"

    def write(self, deck):
        with ZipFile(self.path, "w") as package:
            for part, data in deck.items():
                package.writestr(part, data)

    def test_order_groups_and_unreferenced_slides(self):
        deck = parts(f"<p:grpSp>{PIC}{TEXT}</p:grpSp><p:cxnSp/>", TEXT * 2)
        deck["ppt/slides/slide3.xml"] = b"unreferenced"
        self.write(deck)
        before = self.path.read_bytes()
        self.assertEqual(inspect_pptx(self.path, 2), {"pages": 2, "slides": [
            {"objects": 3, "pictures": 1, "text_boxes": 1},
            {"objects": 2, "pictures": 0, "text_boxes": 2},
        ]})
        self.assertEqual(self.path.read_bytes(), before)

    def test_every_slide_must_be_layered(self):
        for shapes in ("", PIC, TEXT, f"<p:grpSp>{PIC}</p:grpSp>", PIC + TEXT.replace("Title", " "),
                       f"<p:graphicFrame>{PIC}</p:graphicFrame>"):
            self.write(parts(PIC + TEXT, shapes))
            with self.subTest(shapes=shapes), self.assertRaisesRegex(ValueError, "Slide 2"):
                inspect_pptx(self.path)

    def test_incomplete_packages(self):
        for part in parts(PIC + TEXT):
            deck = parts(PIC + TEXT)
            del deck[part]
            self.write(deck)
            with self.subTest(part=part), self.assertRaises(ValueError):
                inspect_pptx(self.path)

    def test_missing_or_external_image(self):
        for target in ('Target="../media/missing.gif"', 'Target="../media/art.gif" TargetMode="External"'):
            deck = parts(TEXT * 2, PIC + TEXT)
            rels = "ppt/slides/_rels/slide1.xml.rels"
            deck[rels] = deck[rels].replace('Target="../media/art.gif"', target)
            self.write(deck)
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "Slide 2"):
                inspect_pptx(self.path)

    def test_invalid_content(self):
        with self.assertRaises(ValueError):
            inspect_pptx(self.path)
        self.path.write_bytes(b"%PDF-1.5")
        with self.assertRaises(ValueError):
            inspect_pptx(self.path)
        for deck in ({"other.txt": b"zip"}, parts(), parts("<bad"), parts("<p:pic/>" + TEXT),
                     parts(PIC.replace("art", "unknown") + TEXT), {**parts(PIC + TEXT), "ppt/media/art.gif": b""}):
            self.write(deck)
            with self.assertRaises(ValueError):
                inspect_pptx(self.path)

    def test_cli(self):
        self.write(parts(PIC * 2))
        command = [sys.executable, "-B", "-S", SCRIPTS / "check_pptx.py", self.path, "--pages"]
        result = subprocess.run(command + ["1"], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), inspect_pptx(self.path))
        result = subprocess.run(command + ["2"], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Expected 2 pages", json.loads(result.stderr)["error"])


if __name__ == "__main__":
    unittest.main()

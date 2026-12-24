"""Offline round-trip tests for local layer export."""
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path
import sys
import unittest


HAS_EXPORT = find_spec("PIL") and find_spec("pptx")
if HAS_EXPORT:
    from PIL import Image, features
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Pt

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aixio-fallback/scripts"))
    from layers_to_pptx import build_pptx, text_content


def sample(image_format="PNG"):
    stream = BytesIO()
    Image.new("RGB", (16, 9), "#214263").save(stream, image_format)
    image = dict(kind="image", z_index=-1, image_bytes=stream.getvalue(),
                 position=dict(left=0, top=0, width=960, height=540))
    title = dict(kind="text", z_index=2, text="Title", text_unit_px=24,
                 position=dict(left=16, top=24, width=300, height=60))
    return dict(width=960, height=540, layers=[title, image])


def export(*pages):
    stream = BytesIO()
    build_pptx(list(pages), stream)
    return Presentation(stream)


@unittest.skipUnless(HAS_EXPORT, "Requires Pillow and python-pptx")
class LayersToPptxTest(unittest.TestCase):
    def test_native_objects_z_order_and_transforms(self):
        page = sample()
        title, image = page["layers"]
        title["position"].update(angle=-30, flipX=True)
        image["position"].update(flipY=True)
        page["layers"].append(dict(title, text="Same z"))
        deck = export(page)
        background, first, second = deck.slides[0].shapes
        self.assertEqual(background.shape_type, MSO_SHAPE_TYPE.PICTURE)
        self.assertEqual(background.image.blob, image["image_bytes"])
        self.assertTrue(background.element.flipV)
        self.assertEqual(first.shape_type, MSO_SHAPE_TYPE.TEXT_BOX)
        self.assertEqual((first.text, second.text), ("Title", "Same z"))
        self.assertEqual((first.left, first.top, first.width, first.height),
                         (Pt(16), Pt(24), Pt(300), Pt(60)))
        self.assertEqual(first.rotation, 330)
        self.assertTrue(first.element.flipH)
        self.assertEqual(first.text_frame.paragraphs[0].runs[0].font.size, Pt(24))

    def test_runs_and_unmatched_text(self):
        page = sample()
        page["layers"][0].update(text="One 2\nExact", fonts=[{"family": "Arial"}],
                                 layer={"fontSize": 18, "paragraphs": [
                                     {"align": "center", "runs": [
                                         {"text": "One ", "bold": True},
                                         {"text": "2", "style": {"color": "#336699"}}]},
                                     {"runs": [{"text": "Stale"}]}]})
        title = export(page).slides[0].shapes[1]
        self.assertEqual(title.text, "One 2\nExact")
        para = title.text_frame.paragraphs[0]
        self.assertEqual(para.alignment, PP_ALIGN.CENTER)
        self.assertTrue(para.runs[0].font.bold)
        self.assertEqual(para.runs[0].font.size, Pt(18))
        self.assertEqual(para.runs[0].font.name, "Arial")
        self.assertEqual(str(para.runs[1].font.color.rgb), "336699")

    def test_equal_scale_and_centering(self):
        square = sample("JPEG")
        square["height"] = square["layers"][1]["position"]["height"] = 960
        deck = export(sample(), square)
        self.assertEqual((deck.slide_width, deck.slide_height), (Pt(960), Pt(540)))
        image, title = deck.slides[1].shapes
        self.assertEqual(image.image.ext, "jpg")
        self.assertEqual((image.left, image.top, image.width, image.height),
                         (Pt(210), 0, Pt(540), Pt(540)))
        self.assertEqual(title.text_frame.paragraphs[0].runs[0].font.size, Pt(13.5))

    def test_reconstruct_text_only_from_complete_runs(self):
        page = sample()
        layer = page["layers"][0]
        del layer["text"]
        layer["fonts"] = [{"name": "Arial"}]
        layer["layer"] = {"font_size_px": 20, "color": "2255AA", "paragraphs": [
            {"runs": [{"text": "A"}, {"text": " B"}]}, {"runs": [{"text": "C"}]}]}
        self.assertEqual(text_content(layer), "A B\nC")
        title = export(page).slides[0].shapes[1]
        self.assertEqual(title.text, "A B\nC")
        font = title.text_frame.paragraphs[0].runs[0].font
        self.assertEqual((font.name, font.size, str(font.color.rgb)), ("Arial", Pt(20), "2255AA"))
        layer["layer"]["paragraphs"][0]["runs"].append({})
        with self.assertRaisesRegex(ValueError, "Missing text"):
            export(page)

    def test_rotated_layer_may_partly_extend_outside_page(self):
        page = sample()
        page["layers"][0]["position"].update(top=-90, angle=90)
        self.assertEqual(export(page).slides[0].shapes[1].top, Pt(-90))

    def test_webp_transcoding(self):
        if not features.check("webp"):
            self.skipTest("Requires Pillow with WebP")
        image = export(sample("WEBP")).slides[0].shapes[0].image
        self.assertEqual((image.ext, image.size), ("png", (16, 9)))

    def test_invalid_input_never_publishes_a_partial_deck(self):
        with self.assertRaises(ValueError):
            export()
        page = sample()
        title, picture = page["layers"]
        invalid = [dict(page, layers=[]), dict(page, layers=[picture]),
                   dict(page, decomposition={"fallback": True}), dict(page, width=0)]
        for change in (dict(text=" "), dict(text=None), dict(kind="unknown"),
                       dict(z_index=float("nan")), dict(position=None)):
            invalid.append(dict(page, layers=[picture, dict(title, **change)]))
        for change in (dict(top=False), dict(width=-2), dict(left=float("inf")), dict(left=960),
                       dict(height=0), dict(width=1e30), dict(angle="bad"), dict(flipX=1)):
            bad = dict(title, position={**title["position"], **change})
            invalid.append(dict(page, layers=[picture, bad]))
        for blob in (None, b"", b"corrupt", picture["image_bytes"][:32]):
            invalid.append(dict(page, layers=[title, dict(picture, image_bytes=blob)]))
        for i, bad_page in enumerate(invalid):
            with self.subTest(case=i):
                destination = BytesIO()
                with self.assertRaisesRegex(ValueError, "Page 2"):
                    build_pptx([page, bad_page], destination)
                self.assertEqual(destination.getvalue(), b"")


if __name__ == "__main__":
    unittest.main()

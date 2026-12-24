"""Package already downloaded Aixio layers as native PowerPoint objects."""
from io import BytesIO
from math import cos, isfinite, radians, sin
import re

from PIL import Image, ImageColor
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.simpletypes import ST_Coordinate
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt


def _number(data, key, *, positive=False):
    value = data.get(key)
    if type(value) not in (float, int) or not isfinite(value) or (positive and value <= 0):
        raise ValueError(f"Invalid {key}.")
    return value


def _dimensions(data):
    return _number(data, "width", positive=True), _number(data, "height", positive=True)


def _picture(blob):
    if not isinstance(blob, bytes) or not blob:
        raise ValueError("Missing image_bytes.")
    stream = BytesIO(blob)
    try:
        with Image.open(stream, formats=("PNG", "JPEG", "WEBP")) as image:
            image.load()
            if image.format == "WEBP":  # PowerPoint needs a supported image format.
                stream = BytesIO()
                image.save(stream, "PNG")
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError("Invalid PNG, JPEG or WebP layer.") from error
    stream.seek(0)
    return stream


def _style(data):
    if not isinstance(data, dict):
        return {}
    style = data.get("style")
    props = {**data, **style} if isinstance(style, dict) else dict(data)
    for key, alias in (("fontSize", "font_size"), ("fontSize", "font_size_px"),
                       ("fontFamily", "font_family"), ("fontFamily", "family"),
                       ("fontWeight", "font_weight"), ("fontStyle", "font_style"),
                       ("textAlign", "text_align")):
        if alias in props:
            props.setdefault(key, props[alias])
    return props


def _format_run(run, style, size, scale):
    font = run.font
    px = style.get("fontSize", size)
    if type(px) not in (int, float) or not isfinite(px) or px <= 0:
        px = size
    font.size = max(Pt(1), round(px * scale))
    family = style.get("fontFamily")
    if isinstance(family, str) and family.strip():
        font.name = family
        # python-pptx sets only the Latin typeface. Set the East Asian one too.
        east_asian = OxmlElement("a:ea")
        east_asian.set("typeface", family)
        run._r.get_or_add_rPr().append(east_asian)
    font.bold = style.get("bold") is True or str(style.get("fontWeight")) in ("bold", "700", "800", "900")
    font.italic = style.get("italic") is True or style.get("fontStyle") == "italic"
    color = style.get("color") or style.get("fill")
    if isinstance(color, str):
        if re.fullmatch(r"[a-fA-F0-9]{6}", color):
            color = "#" + color
        try:
            font.color.rgb = RGBColor(*ImageColor.getrgb(color)[:3])
        except ValueError:
            pass  # Keep the theme color for unsupported fills such as gradients.


def _run_text(runs):
    if isinstance(runs, list) and all(isinstance(r, dict) and isinstance(r.get("text"), str) for r in runs):
        return "".join(r["text"] for r in runs)
    return None


def text_content(layer):
    """Read plain text or reconstruct it from complete paragraph runs."""
    text = layer.get("text")
    if text is None:
        paragraphs = _style(layer.get("layer")).get("paragraphs")
        if isinstance(paragraphs, list):
            lines = [_run_text(_style(p).get("runs")) for p in paragraphs]
            if None not in lines:
                text = "\n".join(lines)
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Missing text content.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _text(shape, layer, scale):
    lines = text_content(layer).split("\n")
    size = layer.get("text_unit_px")
    if type(size) not in (int, float) or not isfinite(size) or size <= 0:
        size = 0.8 * layer["position"]["height"] / len(lines)
    fonts = layer.get("fonts")
    default = _style(fonts[0]) if isinstance(fonts, list) and fonts else {}
    default.setdefault("fontFamily", default.get("name"))
    style = {**default, **_style(layer.get("layer"))}
    paragraphs = style.get("paragraphs")
    if not isinstance(paragraphs, list) or len(paragraphs) != len(lines):
        paragraphs = [{}] * len(lines)

    frame = shape.text_frame
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.word_wrap = False
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    for i, line in enumerate(lines):
        paragraph = frame.add_paragraph() if i else frame.paragraphs[0]
        props = {**style, **_style(paragraphs[i])}
        align = props.get("align") or props.get("textAlign")
        paragraph.alignment = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT,
                               "justify": PP_ALIGN.JUSTIFY}.get(str(align), PP_ALIGN.LEFT)
        runs = props.get("runs")
        # Top-level text remains authoritative if run boundaries do not match it.
        if not runs or _run_text(runs) != line:
            runs = [{"text": line}]
        for part in runs:
            run = paragraph.add_run()
            run.text = part["text"]
            _format_run(run, {**props, **_style(part)}, size, scale)


def _add_layer(slide, layer, scale, offset, canvas):
    position = layer.get("position")
    if not isinstance(position, dict):
        raise ValueError("Missing position.")
    width, height = _dimensions(position)
    left, top = _number(position, "left"), _number(position, "top")
    angle = _number(position, "angle") % 360 if "angle" in position else 0
    # Allow bleed but reject layers whose rotated bounds miss the entire page.
    c, s = abs(cos(radians(angle))), abs(sin(radians(angle)))
    rx, ry = (c * width + s * height) / 2, (s * width + c * height) / 2
    if not (-rx < left + width / 2 < canvas[0] + rx and -ry < top + height / 2 < canvas[1] + ry):
        raise ValueError("Layer is outside the page.")
    x, y = round(offset[0] + left * scale), round(offset[1] + top * scale)
    w, h = round(width * scale), round(height * scale)
    if w <= 0 or h <= 0:
        raise ValueError("Layer is too small to represent.")
    for value in (x, y, w, h):
        ST_Coordinate.validate(value)
    if layer.get("kind") == "image":
        shape = slide.shapes.add_picture(_picture(layer.get("image_bytes")), x, y, w, h)
    elif layer.get("kind") == "text":
        shape = slide.shapes.add_textbox(x, y, w, h)
        _text(shape, layer, scale)
    else:
        raise ValueError("Expected an image or text layer.")
    shape.rotation = angle
    for key, attr in (("flipX", "flipH"), ("flipY", "flipV")):
        if not isinstance(position.get(key, False), bool):
            raise ValueError(f"Invalid {key}.")
        if position.get(key):
            setattr(shape.element, attr, True)


def build_pptx(pages, destination):
    """Write a deck to a path or binary stream, fitting pages to the first aspect ratio."""
    if not isinstance(pages, list) or not pages:
        raise ValueError("Expected at least one page.")
    deck = Presentation()
    for index, page in enumerate(pages, 1):
        try:
            if not isinstance(page, dict):
                raise ValueError("Expected a page object.")
            layers = page.get("layers")
            info = page.get("decomposition") or {}
            if page.get("fallback") or not isinstance(info, dict) or info.get("fallback"):
                raise ValueError("Decomposition did not produce editable layers.")
            if (not isinstance(layers, list) or len(layers) < 2
                    or not all(isinstance(layer, dict) for layer in layers)):
                raise ValueError("Expected at least two layers.")
            width, height = _dimensions(page)
            if index == 1:
                # Standard widescreen long side, respecting PowerPoint's one-inch minimum.
                scale = max(Pt(960) / max(width, height), Inches(1) / min(width, height))
                deck.slide_width, deck.slide_height = round(width * scale), round(height * scale)
            scale = min(deck.slide_width / width, deck.slide_height / height)
            offset = (deck.slide_width - width * scale) / 2, (deck.slide_height - height * scale) / 2
            slide = deck.slides.add_slide(deck.slide_layouts[6])
            for layer in sorted(layers, key=lambda item: _number(item, "z_index")):
                _add_layer(slide, layer, scale, offset, (width, height))
        except (ValueError, OverflowError) as error:
            raise ValueError(f"Page {index}: {error}") from error
    deck.save(destination)

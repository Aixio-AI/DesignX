#!/usr/bin/env python3
"""Check a local PPTX export for multiple objects per slide and embedded images."""
import argparse
import json
from pathlib import Path
import posixpath
from urllib.parse import unquote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
import zlib


P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MAIN = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"


def _xml(package, part, root):
    if package.getinfo(part).file_size > 32 * 1024 * 1024:
        raise ValueError(f"Oversized XML part {part}")
    node = ET.fromstring(package.read(part))
    if node.tag != root:
        raise ValueError(f"Unexpected root element in {part}")
    return node


def _targets(package, source, kind):
    folder, name = posixpath.split(source)
    part = f"{folder}/_rels/{name}.rels"
    ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    targets = {}
    for rel in _xml(package, part, ns + "Relationships").findall(ns + "Relationship"):
        if rel.get("Type") == f"{R}/{kind}" and rel.get("TargetMode") != "External":
            target = posixpath.join(folder, unquote(rel.attrib["Target"]))
            targets[rel.attrib["Id"]] = posixpath.normpath(target).lstrip("/")
    return targets


def _shapes(tree):
    # Recurse only into groups. A frame's preview image is part of the frame.
    for child in tree:
        if child.tag == P + "grpSp":
            yield from _shapes(child)
        else:
            yield child


def _slide(package, part, number):
    slide = _xml(package, part, P + "sld")
    tree = slide.find(f"{P}cSld/{P}spTree")
    if tree is None:
        raise ValueError(f"Slide {number} has no shape tree.")
    if slide.find(f".//{A}blip") is not None:
        try:
            images = _targets(package, part, "image")
            for blip in slide.iter(A + "blip"):
                image = images[blip.attrib[f"{{{R}}}embed"]]
                if not package.getinfo(image).file_size:
                    raise ValueError(f"Slide {number} has an empty embedded image.")
        except KeyError as error:
            raise ValueError(f"Slide {number} is missing an embedded image or relationship.") from error

    objects = pictures = text_boxes = 0
    for shape in _shapes(tree):
        if shape.tag == P + "pic":
            if shape.find(f"{P}blipFill/{A}blip") is None:
                raise ValueError(f"Slide {number} has a picture without an image.")
            pictures += 1
        elif shape.tag == P + "sp":
            if any((t.text or "").strip() for t in shape.iter(A + "t")):
                text_boxes += 1
            elif not any(shape.find(f"{P}spPr/{A}{tag}") is not None
                         for tag in ("prstGeom", "custGeom", "blipFill")):
                continue
        elif shape.tag not in (P + "cxnSp", P + "graphicFrame"):
            continue
        objects += 1
    if objects < 2:
        raise ValueError(f"Slide {number} has {objects} objects. Expected at least two layers.")
    return {"objects": objects, "pictures": pictures, "text_boxes": text_boxes}


def inspect_pptx(path: Path, expected_pages=None):
    """Return slide counts in presentation order, or raise ValueError on failure."""
    if expected_pages is not None and (type(expected_pages) is not int or expected_pages < 1):
        raise ValueError("Expected page count must be a positive integer.")
    try:
        with ZipFile(path) as package:
            ns = "{http://schemas.openxmlformats.org/package/2006/content-types}"
            types = _xml(package, "[Content_Types].xml", ns + "Types")
            part = "ppt/presentation.xml"
            if not any(t.get("PartName") == "/" + part and t.get("ContentType") == MAIN
                       for t in types.findall(ns + "Override")):
                raise ValueError("Missing PPTX presentation content type.")
            deck = _xml(package, part, P + "presentation")
            targets = _targets(package, part, "slide")
            slides = [targets[s.attrib[f"{{{R}}}id"]] for s in deck.findall(f"{P}sldIdLst/{P}sldId")]
            if not slides or len(slides) != len(set(slides)):
                raise ValueError("Empty presentation or duplicate slide references.")
            if expected_pages is not None and len(slides) != expected_pages:
                raise ValueError(f"Expected {expected_pages} pages, found {len(slides)}.")
            return {"pages": len(slides),
                    "slides": [_slide(package, s, i) for i, s in enumerate(slides, 1)]}
    except (OSError, BadZipFile, ET.ParseError, LookupError, RuntimeError, EOFError, zlib.error) as error:
        raise ValueError(f"Invalid or incomplete PPTX. {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", type=Path)
    parser.add_argument("--pages", type=int, help="Expected number of slides")
    args = parser.parse_args()
    try:
        print(json.dumps(inspect_pptx(args.path, args.pages)))
    except ValueError as error:
        parser.exit(1, json.dumps({"error": str(error)}) + "\n")


if __name__ == "__main__":
    main()

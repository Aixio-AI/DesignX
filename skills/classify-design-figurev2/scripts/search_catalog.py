#!/usr/bin/env python3
"""Search a Type→Scenario→Purpose→Domain→Subject→Visual Style→Color Palette tree."""

import argparse
import hashlib
import heapq
import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from image_geometry import canonical_ratio, ORIENTATION_ZH


INDEX_SCHEMA = "designx-search-index-v1"
INDEX_ROW_LIMIT = 1024 * 1024
INDEX_LABEL_LISTS = (
    "subject_path", "visual_styles", "color_palettes", "aspect_ratios",
    "aspect_ratio_keywords",
)
INDEX_FIELDS = frozenset((*INDEX_LABEL_LISTS, "image_geometry", "structure",
                          "content_keywords", "style", "content"))


def norm(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold().replace("_", " ").strip()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def tokens(value):
    if isinstance(value, str):
        return set(norm(value).split())
    if isinstance(value, list):
        result = set()
        for item in value:
            result |= tokens(item)
        return result
    if isinstance(value, dict):
        result = set()
        for item in value.values():
            result |= tokens(item)
        return result
    return set()


def canonical(meta, facet, value):
    if value is None:
        return None
    for candidate in meta.get("vocabulary", {}).get(facet, []):
        if norm(candidate) == norm(value):
            return candidate
    for alias, target in meta.get("aliases", {}).get(facet, {}).items():
        if norm(alias) == norm(value):
            return target
    return value


def canonical_many(meta, facet, values):
    return [canonical(meta, facet, value) for value in (values or [])]


def matches_any(actual, requested):
    if not requested:
        return True
    if not isinstance(actual, list):
        return False
    actual_norm = {norm(value) for value in actual if isinstance(value, str)}
    return any(norm(value) in actual_norm for value in requested)


def root_types(catalog, requested):
    for label, children in catalog.items():
        if label == "_meta":
            continue
        if requested is None or norm(label) == norm(requested):
            if isinstance(children, list):
                yield label, children


def named_children(array, requested):
    if not isinstance(array, list):
        return
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            continue
        label, children = next(iter(item.items()))
        if requested is None or norm(label) == norm(requested):
            if isinstance(children, list):
                yield label, children


def subject_children(array, requested):
    if not isinstance(array, list):
        return
    requested_norm = norm(requested) if requested is not None else None
    requested_text = unicodedata.normalize("NFKC", str(requested)).casefold().strip() if requested is not None else None
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            continue
        label, children = next(iter(item.items()))
        label_norm = norm(label)
        label_text = unicodedata.normalize("NFKC", str(label)).casefold().strip()
        is_refined_child = requested_text is not None and label_text.startswith(requested_text + " —")
        if requested_norm is None or label_norm == requested_norm or is_refined_child:
            if isinstance(children, list):
                yield label, children


def subject_matches(label, requested, subject_path):
    """Match an exact Subject, a conventional child, or a declared family."""
    if requested is None:
        return True
    requested_text = unicodedata.normalize("NFKC", str(requested)).casefold().strip()
    label_text = unicodedata.normalize("NFKC", str(label)).casefold().strip()
    if norm(label) == norm(requested) or label_text.startswith(requested_text + " —"):
        return True
    return isinstance(subject_path, list) and any(
        isinstance(parent, str) and norm(parent) == norm(requested)
        for parent in subject_path
    )


def open_search_index(catalog_path, catalog_sha256):
    path = catalog_path.with_name("search-index.sqlite3")
    connection = None
    try:
        if not path.is_file():
            return None
        connection = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
        connection.execute("PRAGMA cache_size = -1024")
        if hasattr(connection, "setlimit"):
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, INDEX_ROW_LIMIT)
        header = dict(connection.execute(
            "SELECT key, value FROM header WHERE key IN ('schema_version', 'catalog_sha256')"
        ))
        if (header.get("schema_version") == INDEX_SCHEMA
                and header.get("catalog_sha256") == catalog_sha256):
            connection.execute("SELECT path, document FROM templates LIMIT 0")
            return connection
    except (OSError, sqlite3.Error, ValueError):
        pass
    if connection is not None:
        connection.close()
    return None


def indexed_metadata(index, skill_path):
    if index is None:
        return None
    try:
        row = index.execute(
            "SELECT document FROM templates WHERE path = ? AND length(CAST(document AS BLOB)) <= ?",
            (skill_path, INDEX_ROW_LIMIT),
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            return None
        metadata = json.loads(row[0])
    except (sqlite3.Error, ValueError, RecursionError):
        return None
    if not isinstance(metadata, dict) or not INDEX_FIELDS.intersection(metadata):
        return None
    for field in INDEX_LABEL_LISTS:
        labels = metadata.get(field, [])
        if not isinstance(labels, list) or any(not isinstance(label, str) for label in labels):
            return None
    geometry = metadata.get("image_geometry", [])
    if not isinstance(geometry, list) or any(
        not isinstance(image, dict) or not isinstance(image.get("orientation"), str)
        for image in geometry
    ):
        return None
    return metadata


def read_metadata(library, skill_path, index):
    indexed = indexed_metadata(index, skill_path)
    if indexed is not None:
        return indexed
    path = library / skill_path / "metadata.json"
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def iter_matches(args, catalog, meta, library, index):
    filters = {
        "type": canonical(meta, "type", args.type),
        "scenario": canonical(meta, "scenario", args.scenario),
        "purpose": canonical(meta, "purpose", args.purpose),
        "domain": canonical(meta, "domain", args.domain),
        "subject": canonical(meta, "subject", args.subject),
        "visual_style": canonical_many(meta, "visual_style", args.visual_style),
        "color_palette": canonical_many(meta, "color_palette", args.color_palette),
    }
    # Treat a ratio as a single ordered value: 16:9 must not match 9:16.
    ratio_pattern = r"(?<![\w])(?:(?:aspect_ratio_|ratio_)?\d+\s*[:：/_]\s*\d+)(?![\w])"
    query_ratios = [canonical_ratio(v) for v in re.findall(ratio_pattern, args.query)]
    ratio_filters = [canonical_ratio(v) for v in args.aspect_ratio]
    query = tokens(re.sub(ratio_pattern, " ", args.query))
    for type_name, scenarios in root_types(catalog, filters["type"]):
        for scenario, purposes in named_children(scenarios, filters["scenario"]):
            for purpose, domains in named_children(purposes, filters["purpose"]):
                for domain, visual_style_nodes in named_children(domains, filters["domain"]):
                    # A semantically refined child need not repeat the parent
                    # label. Read its metadata before evaluating Subject.
                    for subject, visual_style_nodes in subject_children(visual_style_nodes, None):
                      for primary_visual_style, color_palette_nodes in named_children(visual_style_nodes, None):
                        for primary_color_palette, skill_paths in named_children(color_palette_nodes, None):
                            for skill_path in skill_paths:
                                if not isinstance(skill_path, str):
                                    continue
                                metadata = read_metadata(library, skill_path, index)
                                if not subject_matches(subject, filters["subject"], metadata.get("subject_path", [])):
                                    continue
                                visual_styles = metadata.get("visual_styles", [primary_visual_style])
                                color_palettes = metadata.get("color_palettes", [primary_color_palette])
                                if not matches_any(visual_styles, filters["visual_style"]):
                                    continue
                                if not matches_any(color_palettes, filters["color_palette"]):
                                    continue
                                ratio_values = set(metadata.get("aspect_ratios", [])) | set(metadata.get("aspect_ratio_keywords", []))
                                if ratio_filters and not any(v in ratio_values for v in ratio_filters):
                                    continue
                                if query_ratios and not all(v in ratio_values for v in query_ratios):
                                    continue
                                score = 0
                                matched = {}
                                facets = {
                                    "purpose": (purpose, 5),
                                    "structure": (metadata.get("structure"), 4),
                                    "aspect_ratio_keywords": (metadata.get("aspect_ratio_keywords", []) + [ORIENTATION_ZH.get(g["orientation"], "") for g in metadata.get("image_geometry", [])], 4),
                                    "content_keywords": (metadata.get("content_keywords"), 4),
                                    "domain": (domain, 3),
                                    "subject": (subject, 5),
                                    "visual_styles": (visual_styles, 3),
                                    "color_palettes": (color_palettes, 3),
                                    "style": (metadata.get("style"), 2),
                                    "content": (metadata.get("content"), 1),
                                }
                                for facet, (value, weight) in facets.items():
                                    overlap = sorted(query & tokens(value))
                                    if overlap:
                                        score += weight * len(overlap)
                                        matched[facet] = overlap
                                if query and score <= 0:
                                    continue
                                yield {
                                    "type": type_name,
                                    "scenario": scenario,
                                    "purpose": purpose,
                                    "domain": domain,
                                    "subject": subject,
                                    "visual_style": primary_visual_style,
                                    "color_palette": primary_color_palette,
                                    "visual_styles": visual_styles,
                                    "color_palettes": color_palettes,
                                    "skill_path": skill_path,
                                    "aspect_ratios": metadata.get("aspect_ratios", []),
                                    "score": score,
                                    "matched": matched,
                                }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--query", default="")
    parser.add_argument("--type")
    parser.add_argument("--scenario")
    parser.add_argument("--purpose")
    parser.add_argument("--domain")
    parser.add_argument("--subject")
    parser.add_argument("--visual-style", action="append", default=[])
    parser.add_argument("--color-palette", action="append", default=[])
    parser.add_argument("--aspect-ratio", action="append", default=[], help="Exact width:height, portrait, landscape, square, or mixed_aspect_ratios; repeat for OR")
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()

    catalog_path = Path(args.catalog).resolve()
    catalog_bytes = catalog_path.read_bytes()
    catalog = json.loads(catalog_bytes.decode("utf-8"))
    catalog_sha256 = hashlib.sha256(catalog_bytes).hexdigest()
    del catalog_bytes
    meta = catalog.get("_meta", {})
    if meta.get("schema_version") != "5.0":
        raise SystemExit("ERROR: catalog must use seven-facet schema_version 5.0")
    index = open_search_index(catalog_path, catalog_sha256)
    try:
        matches = iter_matches(args, catalog, meta, catalog_path.parent, index)
        results = heapq.nsmallest(
            max(args.limit, 0), matches, key=lambda item: (-item["score"], item["skill_path"]),
        )
    finally:
        if index is not None:
            index.close()
    print(json.dumps({"results": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

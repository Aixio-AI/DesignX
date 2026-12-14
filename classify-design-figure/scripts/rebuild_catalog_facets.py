#!/usr/bin/env python3
"""Rebuild catalog.json with Domain, Subject, Visual Style, and Color Palette levels."""

import argparse
import json
import re
import shutil
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

from library_paths import archive_lock, checked_child, configure_utf8, template_directory


def fail(message):
    raise SystemExit(f"ERROR: {message}")


def norm(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold().replace("_", " ").strip()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read {path}: {exc}")


def write_json_atomic(path, payload):
    temporary = path.with_name(f".{path.name}.facets.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def named_nodes(array, facet):
    if not isinstance(array, list):
        fail(f"{facet} parent must be an array")
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            fail(f"invalid {facet} node")
        label, children = next(iter(item.items()))
        if not isinstance(label, str) or not label.strip() or not isinstance(children, list):
            fail(f"invalid {facet} node")
        yield label, children


def catalog_entries(catalog):
    schema = catalog.get("_meta", {}).get("schema_version")
    if schema not in {"3.0", "4.0", "5.0"}:
        fail("catalog must use schema_version 3.0, 4.0, or 5.0")
    for type_name, scenarios in catalog.items():
        if type_name == "_meta":
            continue
        for scenario, purposes in named_nodes(scenarios, "Scenario"):
            for purpose, domains in named_nodes(purposes, "Purpose"):
                for domain, descendants in named_nodes(domains, "Domain"):
                    if all(isinstance(path, str) for path in descendants):
                        for path in descendants:
                            yield type_name, scenario, purpose, domain, None, path
                        continue
                    if schema == "5.0":
                        for subject, style_nodes in named_nodes(descendants, "Subject"):
                            for _, palette_nodes in named_nodes(style_nodes, "Visual Style"):
                                for _, paths in named_nodes(palette_nodes, "Color Palette"):
                                    if any(not isinstance(path, str) for path in paths):
                                        fail("Color Palette leaf must contain only Skill paths")
                                    for path in paths:
                                        yield type_name, scenario, purpose, domain, subject, path
                    else:
                        for _, palette_nodes in named_nodes(descendants, "Visual Style"):
                            for _, paths in named_nodes(palette_nodes, "Color Palette"):
                                if any(not isinstance(path, str) for path in paths):
                                    fail("Color Palette leaf must contain only Skill paths")
                                for path in paths:
                                    yield type_name, scenario, purpose, domain, None, path


def find_or_add(array, label):
    for item in array:
        key = next(iter(item))
        if norm(key) == norm(label):
            return item[key]
    child = []
    array.append({label: child})
    array.sort(key=lambda item: norm(next(iter(item))))
    return child


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    args.library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args)
    with archive_lock(args.library):
        return run(args)


def run(args):
    library = args.library
    catalog_path = checked_child(library, "catalog.json")
    catalog = load_json(catalog_path)
    source_schema = catalog.get("_meta", {}).get("schema_version")
    entries = list(catalog_entries(catalog))
    paths = [entry[-1] for entry in entries]
    if len(paths) != len(set(paths)):
        fail("a Template Skill path appears more than once in the source catalog")

    meta = catalog.get("_meta", {})
    meta["schema_version"] = "5.0"
    rebuilt = {"_meta": meta}
    used_styles = Counter()
    used_palettes = Counter()
    used_subjects = Counter()
    for type_name, scenario, purpose, domain, source_subject, skill_path in entries:
        metadata_path = checked_child(template_directory(library, skill_path), "metadata.json")
        metadata = load_json(metadata_path)
        visual_styles = metadata.get("visual_styles")
        color_palettes = metadata.get("color_palettes")
        subject = metadata.get("subject") or source_subject
        if not isinstance(subject, str) or not subject.strip():
            fail(f"missing subject: {metadata_path}")
        if not isinstance(visual_styles, list) or not visual_styles or not all(isinstance(value, str) and value.strip() for value in visual_styles):
            fail(f"missing visual_styles: {metadata_path}")
        if not isinstance(color_palettes, list) or not color_palettes or not all(isinstance(value, str) and value.strip() for value in color_palettes):
            fail(f"missing color_palettes: {metadata_path}")
        primary_style = visual_styles[0]
        primary_palette = color_palettes[0]
        used_subjects[subject] += 1
        used_subjects.update(value for value in metadata.get("subject_path", []) if isinstance(value, str) and value.strip())
        used_styles[primary_style] += 1
        used_palettes[primary_palette] += 1

        scenarios = rebuilt.setdefault(type_name, [])
        purposes = find_or_add(scenarios, scenario)
        domains = find_or_add(purposes, purpose)
        subjects = find_or_add(domains, domain)
        styles = find_or_add(subjects, subject)
        palettes = find_or_add(styles, primary_style)
        template_paths = find_or_add(palettes, primary_palette)
        template_paths.append(skill_path)
        template_paths.sort()
        if len(template_paths) > 10:
            fail(f"leaf exceeds 10 paths; refine Subject near {skill_path}")

    vocabulary = meta.setdefault("vocabulary", {})
    for facet, used in (("subject", used_subjects), ("visual_style", used_styles), ("color_palette", used_palettes)):
        existing = vocabulary.setdefault(facet, [])
        vocabulary[facet] = sorted(set(existing) | set(used), key=norm)
    aliases = meta.setdefault("aliases", {})
    aliases.setdefault("subject", {}).update({
        "开学季": "Back-to-School Season", "手机": "Smartphone", "电脑": "Computer",
        "笔记本电脑": "Laptop Computer", "苹果手机": "Apple iPhone", "耳机": "Headphones",
    })
    aliases.setdefault("visual_style", {}).update({
        "现代": "Modern", "编辑风": "Editorial", "电影感": "Cinematic", "奢华": "Luxury",
        "极简": "Minimal", "经典": "Classic", "活泼": "Playful", "学术": "Academic",
        "企业风": "Corporate", "未来感": "Futuristic", "复古": "Retro", "手绘": "Hand-drawn",
        "扁平矢量": "Flat Vector", "写实": "Photorealistic", "三维": "3D", "字体设计": "Typographic",
    })
    aliases.setdefault("color_palette", {}).update({
        "蓝色系": "Blue", "红色系": "Red", "绿色系": "Green", "金色系": "Gold",
        "黑白系": "Monochrome", "紫色系": "Purple", "粉色系": "Pink", "橙色系": "Orange",
        "棕色系": "Brown", "黄色系": "Yellow", "青色系": "Cyan", "蓝绿色系": "Teal",
        "米色系": "Beige", "粉彩系": "Pastel", "大地色系": "Earth Tone", "多彩": "Multicolor",
    })
    for facet in ("subject", "visual_style", "color_palette"):
        vocabulary[facet] = sorted(
            set(vocabulary.get(facet, [])) | set(aliases.get(facet, {}).values()), key=norm
        )

    summary = {
        "mode": "apply" if args.apply else "dry-run",
        "source_schema": source_schema,
        "target_schema": "5.0",
        "template_paths": len(paths),
        "subject_nodes": dict(sorted(used_subjects.items(), key=lambda item: (-item[1], norm(item[0])))),
        "visual_style_nodes": dict(sorted(used_styles.items(), key=lambda item: (-item[1], norm(item[0])))),
        "color_palette_nodes": dict(sorted(used_palettes.items(), key=lambda item: (-item[1], norm(item[0])))),
    }
    if args.apply:
        backup_dir = library / ".taxonomy-backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = backup_dir / f"catalog-before-visual-facets-{stamp}.json"
        shutil.copy2(catalog_path, backup_path)
        write_json_atomic(catalog_path, rebuilt)
        summary["backup"] = str(backup_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()

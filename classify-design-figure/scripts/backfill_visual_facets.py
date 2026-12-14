#!/usr/bin/env python3
"""Backfill controlled Visual Style and Color Palette facets for template Skills."""

import argparse
import colorsys
import json
import re
import statistics
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat

from archive_template import TEMPLATE_SKILL_FILENAME, is_generated_skill
from library_paths import archive_lock, checked_child, configure_utf8, metadata_files


VISUAL_STYLES = (
    "Modern", "Editorial", "Cinematic", "Luxury", "Minimal", "Classic", "Playful",
    "Academic", "Corporate", "Futuristic", "Retro", "Hand-drawn", "Flat Vector",
    "Photorealistic", "3D", "Typographic",
)
COLOR_PALETTES = (
    "Blue", "Red", "Green", "Gold", "Monochrome", "Purple", "Pink", "Orange", "Brown",
    "Yellow", "Cyan", "Teal", "Beige", "Pastel", "Earth Tone", "Multicolor",
)
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def fail(message):
    raise SystemExit(f"ERROR: {message}")


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read {path}: {exc}")


def write_json_atomic(path, payload):
    temporary = path.with_name(f".{path.name}.visual-facets.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def image_paths(item_dir, metadata):
    assets_dir = checked_child(item_dir, "assets")
    named = metadata.get("reference_assets", [])
    paths = [checked_child(assets_dir, name) for name in named]
    if paths and all(path.is_file() for path in paths):
        return paths
    return sorted(
        checked_child(assets_dir, path.relative_to(assets_dir).as_posix()) for path in assets_dir.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )


def palette_bucket(red, green, blue):
    hue, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
    hue *= 360
    if value > 0.965 and saturation < 0.10:
        return None, 0.0
    if saturation < 0.12:
        return "Monochrome", 0.72
    if 25 <= hue < 65 and 0.12 <= saturation < 0.36 and value > 0.68:
        return "Beige", 0.82
    if 15 <= hue < 48 and value < 0.58 and saturation > 0.22:
        return "Brown", 0.95
    if hue < 15 or hue >= 345:
        bucket = "Red"
    elif hue < 42:
        bucket = "Orange"
    elif hue < 55 and value < 0.82:
        bucket = "Gold"
    elif hue < 70:
        bucket = "Yellow"
    elif hue < 165:
        bucket = "Green"
    elif hue < 190:
        bucket = "Teal"
    elif hue < 210:
        bucket = "Cyan"
    elif hue < 260:
        bucket = "Blue"
    elif hue < 320:
        bucket = "Purple"
    else:
        bucket = "Pink"
    return bucket, 0.65 + 0.35 * saturation


def inspect_image(path):
    try:
        with Image.open(path) as source:
            rgba = source.convert("RGBA")
            rgba.thumbnail((192, 192), Image.Resampling.LANCZOS)
            background = Image.new("RGBA", rgba.size, "white")
            background.alpha_composite(rgba)
            image = background.convert("RGB")
    except (OSError, ValueError) as exc:
        fail(f"cannot inspect image {path}: {exc}")

    quantized = image.quantize(colors=48, method=Image.Quantize.FASTOCTREE).convert("RGB")
    colors = quantized.getcolors(maxcolors=48) or []
    scores = Counter()
    weighted_pixels = 0.0
    saturation_sum = 0.0
    value_sum = 0.0
    dark_pixels = 0
    light_pixels = 0
    total_pixels = max(image.width * image.height, 1)
    for count, (red, green, blue) in colors:
        _, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
        saturation_sum += count * saturation
        value_sum += count * value
        dark_pixels += count if value < 0.28 else 0
        light_pixels += count if value > 0.90 and saturation < 0.12 else 0
        bucket, weight = palette_bucket(red, green, blue)
        if bucket:
            contribution = count * weight
            scores[bucket] += contribution
            weighted_pixels += contribution

    grayscale = image.convert("L")
    luma_std = ImageStat.Stat(grayscale).stddev[0] / 255
    edge_mean = ImageStat.Stat(grayscale.filter(ImageFilter.FIND_EDGES)).mean[0] / 255
    normalized_scores = {
        label: score / weighted_pixels for label, score in scores.items()
    } if weighted_pixels else {"Monochrome": 1.0}
    return {
        "palette_scores": normalized_scores,
        "saturation": saturation_sum / total_pixels,
        "brightness": value_sum / total_pixels,
        "contrast": luma_std,
        "dark_fraction": dark_pixels / total_pixels,
        "light_fraction": light_pixels / total_pixels,
        "edge_density": edge_mean,
    }


def aggregate_images(paths):
    inspected = [inspect_image(path) for path in paths]
    if not inspected:
        fail("template has no readable reference images")
    palette_scores = Counter()
    for result in inspected:
        palette_scores.update(result["palette_scores"])
    count = len(inspected)
    return {
        "palette_scores": {key: value / count for key, value in palette_scores.items()},
        "saturation": statistics.fmean(item["saturation"] for item in inspected),
        "brightness": statistics.fmean(item["brightness"] for item in inspected),
        "contrast": statistics.fmean(item["contrast"] for item in inspected),
        "dark_fraction": statistics.fmean(item["dark_fraction"] for item in inspected),
        "light_fraction": statistics.fmean(item["light_fraction"] for item in inspected),
        "edge_density": statistics.fmean(item["edge_density"] for item in inspected),
        "asset_count": count,
    }


def choose_palettes(metrics, metadata):
    ranked = sorted(metrics["palette_scores"].items(), key=lambda item: (-item[1], COLOR_PALETTES.index(item[0])))
    if not ranked:
        return ["Monochrome"]
    monochrome_score = metrics["palette_scores"].get("Monochrome", 0.0)
    chromatic = [(label, score) for label, score in ranked if label != "Monochrome"]
    chromatic_total = sum(score for _, score in chromatic)
    if chromatic_total < 0.12 or not chromatic:
        return ["Monochrome"]
    chromatic_significant = [(label, score) for label, score in chromatic if score >= 0.09]
    tags = set(metadata.get("style", []))
    if "luxurious_palette" in tags and sum(metrics["palette_scores"].get(label, 0.0) for label in ("Gold", "Yellow", "Beige")) >= 0.08:
        return ["Gold", "Monochrome"] if monochrome_score >= 0.28 else ["Gold"]
    if len(chromatic_significant) >= 4 and chromatic[0][1] < 0.34:
        return ["Multicolor"]
    earth_score = sum(metrics["palette_scores"].get(label, 0.0) for label in ("Brown", "Orange", "Beige", "Green"))
    if earth_score >= 0.68 and metrics["saturation"] < 0.42:
        return ["Earth Tone"]
    if tags & {"pastel_palette", "muted_palette"} and metrics["brightness"] > 0.68:
        return ["Pastel", chromatic[0][0]]
    top_score = chromatic[0][1]
    chosen = [chromatic[0][0]]
    for label, score in chromatic[1:]:
        if len(chosen) == 3:
            break
        if score >= 0.13 and score >= top_score * 0.32:
            chosen.append(label)
    if len(chosen) < 3 and monochrome_score >= 0.45 and chromatic_total < 0.45:
        chosen.append("Monochrome")
    return chosen


def text_blob(metadata):
    values = [
        metadata.get("type", ""), metadata.get("scenario", ""), metadata.get("purpose", ""),
        metadata.get("domain", ""), metadata.get("subject", ""), metadata.get("subtype", ""), metadata.get("content", ""),
        metadata.get("content_keywords", []), metadata.get("secondary_purposes", []),
        metadata.get("structure", {}), metadata.get("style", []),
    ]
    return json.dumps(values, ensure_ascii=False).casefold().replace("_", " ")


def contains_any(text, terms):
    return any(term in text for term in terms)


def choose_visual_styles(metadata, metrics, palettes):
    tags = set(metadata.get("style", []))
    text = text_blob(metadata)
    creative_type = metadata.get("type") in {
        "Poster", "Advertisement", "Video Thumbnail", "Social Media Graphic", "Presentation",
        "Banner", "Document", "Postcard", "Logo", "Web UI", "Mobile UI", "Infographic",
    }
    scores = Counter({"Modern": 1.0})

    if metadata.get("type") == "Data Visualization" or "academic_clean" in tags or metadata.get("scenario") in {"Academic", "Research Presentation", "Scholarly Poster"}:
        scores["Academic"] += 7
    if metadata.get("type") == "Presentation" and metadata.get("scenario") in {"Business", "Corporate Reporting", "Sales", "Strategy", "Internal Communication"}:
        scores["Corporate"] += 7
    if "three_dimensional" in tags:
        scores["3D"] += 7
    if "flat_vector" in tags:
        scores["Flat Vector"] += 7
    if "photorealistic" in tags or "photographic" in tags:
        scores["Photorealistic"] += 5

    if "editorial" in tags:
        scores["Editorial"] += 7
    if creative_type and contains_any(text, ("magazine", "newspaper", "editorial layout", "lookbook")):
        scores["Editorial"] += 4

    if "luxurious_palette" in tags:
        scores["Luxury"] += 7
    if creative_type and contains_any(text, ("luxury", "luxurious", "premium", "jewelry", "jewellery", "couture", "glamour")):
        scores["Luxury"] += 4
    if "Gold" in palettes and ("formal" in tags or metrics["dark_fraction"] > 0.28):
        scores["Luxury"] += 3

    if creative_type and contains_any(text, ("cinematic", "movie poster", "film poster", "thriller poster", "title card")):
        scores["Cinematic"] += 6
    if "photorealistic" in tags and "dark_background" in tags and "high_contrast" in tags:
        scores["Cinematic"] += 5

    if "minimal" in tags:
        scores["Minimal"] += 7
    if "sparse" in tags:
        scores["Minimal"] += 5
    if metrics["light_fraction"] > 0.62 and metrics["edge_density"] < 0.11:
        scores["Minimal"] += 2

    if creative_type and contains_any(text, ("vintage", "retro")):
        scores["Retro"] += 7
    if creative_type and contains_any(text, ("classic design", "classical design", "heritage", "traditional style", "historical style")):
        scores["Classic"] += 6
    if "formal" in tags and contains_any(text, ("certificate", "invitation", "ceremony", "religious", "wedding")):
        scores["Classic"] += 5
    if "Brown" in palettes and "muted_palette" in tags and "formal" in tags:
        scores["Classic"] += 3

    if creative_type and contains_any(text, ("playful", "children", "childrens", "kids", "kid ", "cartoon", "toy", "birthday", "cute", "whimsical")):
        scores["Playful"] += 6
    if creative_type and ("illustrative" in tags or "flat_vector" in tags) and metrics["saturation"] > 0.30:
        scores["Playful"] += 4
    if creative_type and contains_any(text, ("hand drawn", "hand-drawn", "watercolor", "sketch", "painted", "botanical illustration")):
        scores["Hand-drawn"] += 7
    if creative_type and contains_any(text, ("futuristic", "cyberpunk", "sci fi", "sci-fi", "neon technology")):
        scores["Futuristic"] += 7
    if creative_type and contains_any(text, ("typographic poster", "typography-led", "type-driven", "kinetic type")):
        scores["Typographic"] += 7

    if metadata.get("type") in {"Web UI", "Mobile UI", "Dashboard", "Presentation", "Data Visualization"}:
        scores["Modern"] += 2
    if tags & {"academic_clean", "ui_design", "presentation_layout", "graphic_design"}:
        scores["Modern"] += 2
    if metrics["brightness"] > 0.58 and metrics["contrast"] > 0.12:
        scores["Modern"] += 1

    ranked = sorted(scores.items(), key=lambda item: (-item[1], VISUAL_STYLES.index(item[0])))
    primary, primary_score = ranked[0]
    chosen = [primary]
    for label, score in ranked[1:]:
        if score >= 3 and score >= primary_score * 0.48:
            chosen.append(label)
            break
    return chosen


def update_skill_text(text, visual_styles, color_palettes):
    text = re.sub(r"(?m)^- Visual Style:.*\n?", "", text)
    text = re.sub(r"(?m)^- Color Palette:.*\n?", "", text)
    lines = (
        f"- Visual Style: {', '.join(f'`{value}`' for value in visual_styles)}\n"
        f"- Color Palette: {', '.join(f'`{value}`' for value in color_palettes)}"
    )
    pattern = r"(?m)^(- Domain(?: / discipline)?:.*)$"
    updated, count = re.subn(pattern, rf"\1\n{lines}", text, count=1)
    if count != 1:
        fail("could not locate Domain line in Template Skill")
    return updated


def validate_catalog(catalog):
    meta = catalog.get("_meta", {})
    if meta.get("schema_version") not in {"3.0", "4.0", "5.0"}:
        fail("catalog must use schema_version 3.0, 4.0, or 5.0")
    for facet in ("visual_style", "color_palette"):
        if not isinstance(meta.get("vocabulary", {}).get(facet), list):
            fail(f"catalog vocabulary {facet} must be an array")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--sample-size", type=int, default=4)
    args = parser.parse_args()
    args.library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args)
    with archive_lock(args.library):
        return run(args)


def run(args):
    library = args.library
    validate_catalog(load_json(library / "catalog.json"))
    metadata_paths = sorted(metadata_files(library))
    if not metadata_paths:
        fail("no template metadata found")

    results = []
    failures = []
    for index, metadata_path in enumerate(metadata_paths, 1):
        metadata = load_json(metadata_path)
        if not args.overwrite and metadata.get("visual_styles") and metadata.get("color_palettes"):
            continue
        item_dir = metadata_path.parent
        paths = image_paths(item_dir, metadata)
        try:
            metrics = aggregate_images(paths)
            palettes = choose_palettes(metrics, metadata)
            styles = choose_visual_styles(metadata, metrics, palettes)
            skill_path = checked_child(item_dir, TEMPLATE_SKILL_FILENAME)
            skill_text = skill_path.read_text(encoding="utf-8")
            updated_skill = None
            if is_generated_skill(skill_text, metadata["id"]):
                updated_skill = update_skill_text(skill_text, styles, palettes)
            results.append({
                "metadata_path": metadata_path,
                "skill_path": skill_path,
                "metadata": metadata,
                "updated_skill": updated_skill,
                "visual_styles": styles,
                "color_palettes": palettes,
                "reference_assets": [
                    path.relative_to(item_dir / "assets").as_posix() for path in paths
                ],
                "metrics": metrics,
            })
        except (OSError, ValueError, SystemExit) as exc:
            failures.append({"path": metadata_path.relative_to(library).as_posix(), "error": str(exc)})
        if index % 100 == 0:
            print(f"inspected {index}/{len(metadata_paths)}", flush=True)

    if failures:
        print(json.dumps({"failures": failures[:20], "failure_count": len(failures)}, ensure_ascii=False, indent=2))
        fail("inspection failures must be resolved before applying")

    style_counts = Counter(value for item in results for value in item["visual_styles"])
    palette_counts = Counter(value for item in results for value in item["color_palettes"])
    samples = defaultdict(list)
    for item in results:
        relative = item["metadata_path"].parent.relative_to(library).as_posix()
        for value in item["visual_styles"] + item["color_palettes"]:
            if len(samples[value]) < max(args.sample_size, 0):
                samples[value].append(relative)

    summary = {
        "mode": "apply" if args.apply else "dry-run",
        "templates_found": len(metadata_paths),
        "templates_selected": len(results),
        "reference_assets_inspected": sum(item["metrics"]["asset_count"] for item in results),
        "visual_style_counts": {key: style_counts[key] for key in VISUAL_STYLES},
        "color_palette_counts": {key: palette_counts[key] for key in COLOR_PALETTES},
        "samples": {key: samples[key] for key in VISUAL_STYLES + COLOR_PALETTES},
    }

    if args.apply and results:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = library / ".facet-backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"visual-facets-{stamp}.zip"
        with zipfile.ZipFile(backup_path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
            for item in results:
                metadata_path = item["metadata_path"]
                archive.write(metadata_path, metadata_path.relative_to(library).as_posix())
                if item["updated_skill"] is not None:
                    skill_path = item["skill_path"]
                    archive.write(skill_path, skill_path.relative_to(library).as_posix())
            archive.writestr("migration-summary.json", json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        for item in results:
            metadata = item["metadata"]
            metadata["schema_version"] = "1.2" if metadata.get("subject") else "1.1"
            metadata["reference_assets"] = item["reference_assets"]
            metadata["visual_styles"] = item["visual_styles"]
            metadata["color_palettes"] = item["color_palettes"]
            write_json_atomic(item["metadata_path"], metadata)
            if item["updated_skill"] is not None:
                item["skill_path"].write_text(item["updated_skill"], encoding="utf-8")
        summary["backup"] = str(backup_path)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()

#!/usr/bin/env python3
"""Archive one template or an ordered batch in the local DesignX library."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import unicodedata
from pathlib import Path

from library_paths import (archive_lock, checked_child, configure_utf8, is_portable_path,
                           template_directory, template_paths_by_id)
from catalog_index import install_catalog, search_document


HIERARCHY = ("type", "scenario", "purpose", "domain", "subject")
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
ASSET_DIGEST_SCHEMA = "designx-assets-v1"
TEMPLATE_SKILL_FILENAME = "SKILL.en.md"
INVALID_UI_SUBJECTS = {
    "website", "saas product", "business service", "digital product", "software product",
    "design tool", "social media tool", "email platform", "marketing platform",
    "health platform", "real estate platform", "mobile app", "online store",
}
INVALID_UI_SUBJECT_PREFIX = re.compile(
    r"^(?:website|saas product|business service|digital product|software product|design tool|"
    r"social media tool|email platform|marketing platform|health platform|real estate platform|"
    r"mobile app|online store)\s*[—–-]\s*",
    flags=re.IGNORECASE,
)


def die(message):
    raise SystemExit(f"ERROR: {message}")


def norm(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold().replace("_", " ").strip()
    return re.sub(r"[^\w]+", " ", value, flags=re.UNICODE).strip()


def snake(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[a-z0-9]+(?:_[a-z0-9]+)*", value))


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        die(str(exc))


def facet_values(record):
    return {
        "type": [record.get("type")],
        "scenario": [record.get("scenario")],
        "purpose": [record.get("purpose")] + record.get("secondary_purposes", []),
        "domain": [record.get("domain")],
        "subject": [record.get("subject")],
        "visual_style": record.get("visual_styles", []),
        "color_palette": record.get("color_palettes", []),
        "content_keywords": record.get("content_keywords", []),
        "structure": record.get("structure", {}).get("forms", []),
        "style": record.get("style", []),
    }


def validate_record(record):
    for key in HIERARCHY:
        if not isinstance(record.get(key), str) or not record[key].strip():
            die(f"{key} must be one non-empty readable string")
    if re.search(r"\bReference Set\s+\d+\b", record["subject"], flags=re.IGNORECASE):
        die("subject must use a meaningful semantic refinement, not a Reference Set bucket")
    if record["type"] in {"Web UI", "Mobile UI"}:
        subject_key = norm(record["subject"])
        if subject_key in INVALID_UI_SUBJECTS or INVALID_UI_SUBJECT_PREFIX.search(record["subject"]):
            die("Web/Mobile UI subject must name the actual service, product, workflow, or function; vendor names are provenance only")
    if record["type"].strip() == "_meta":
        die("_meta is reserved and cannot be a Type")
    for key in ("visual_styles", "color_palettes", "content_keywords", "style", "vocabulary_decisions"):
        if not isinstance(record.get(key), list):
            die(f"{key} must be an array")
    for key in ("domain_path", "subject_path", "secondary_purposes"):
        if key in record and not isinstance(record[key], list):
            die(f"{key} must be an array when provided")
    for decision in record["vocabulary_decisions"]:
        if not isinstance(decision, dict) or not isinstance(decision.get("facet"), str):
            die("Each vocabulary decision must be an object with a facet.")
    if not 1 <= len(record["visual_styles"]) <= 2:
        die("visual_styles must contain 1 or 2 controlled labels")
    if not 1 <= len(record["color_palettes"]) <= 3:
        die("color_palettes must contain 1 to 3 controlled labels")
    if any(not isinstance(value, str) or not value.strip() for value in record["visual_styles"]):
        die("visual_styles must contain non-empty strings")
    if any(not isinstance(value, str) or not value.strip() for value in record["color_palettes"]):
        die("color_palettes must contain non-empty strings")
    if len(set(record["visual_styles"])) != len(record["visual_styles"]):
        die("visual_styles cannot contain duplicates")
    if len(set(record["color_palettes"])) != len(record["color_palettes"]):
        die("color_palettes cannot contain duplicates")
    if not record["content_keywords"]:
        die("content_keywords cannot be empty")
    if not isinstance(record.get("content"), str) or not record["content"].strip():
        die("content must be a non-empty string")
    structure = record.get("structure")
    if not isinstance(structure, dict) or not isinstance(structure.get("forms"), list) or not structure["forms"]:
        die("structure.forms must be a non-empty array")
    for facet in ("content_keywords", "structure", "style"):
        for value in facet_values(record)[facet]:
            if not snake(value):
                die(f"detailed {facet} tag must be snake_case: {value!r}")
    rendering_method = record.get("rendering_method")
    if rendering_method not in (None, "python"):
        die("rendering_method must be omitted or 'python'")
    if rendering_method == "python":
        plot = record.get("python_plot")
        if not isinstance(plot, dict):
            die("python_plot must be an object for Python-rendered templates")
        for key in ("chart_type", "visual_intent"):
            if not isinstance(plot.get(key), str) or not plot[key].strip():
                die(f"python_plot.{key} must be a non-empty string")
        for key in ("width", "height"):
            if not isinstance(plot.get(key), (int, float)) or plot[key] <= 0:
                die(f"python_plot.{key} must be a positive number")


def canonical_match(meta, facet, value):
    vocabulary = meta["vocabulary"].setdefault(facet, [])
    wanted = norm(value)
    for candidate in vocabulary:
        if norm(candidate) == wanted:
            return candidate
    for alias, canonical in meta.setdefault("aliases", {}).setdefault(facet, {}).items():
        if norm(alias) == wanted:
            for candidate in vocabulary:
                if norm(candidate) == norm(canonical):
                    return candidate
    return None


def apply_vocabulary(record, meta):
    decisions = {}
    for decision in record["vocabulary_decisions"]:
        key = (decision.get("facet"), norm(decision.get("term", "")))
        if key in decisions:
            die(f"duplicate vocabulary decision: {key}")
        decisions[key] = decision

    values_by_facet = facet_values(record)
    for facet, values in values_by_facet.items():
        vocabulary = meta["vocabulary"].setdefault(facet, [])
        aliases = meta.setdefault("aliases", {}).setdefault(facet, {})
        for index, value in enumerate(values):
            decision = decisions.get((facet, norm(value)))
            if not decision:
                die(f"missing vocabulary decision for {facet}:{value}")
            existing = canonical_match(meta, facet, value)
            if decision.get("action") == "reuse":
                canonical = decision.get("canonical")
                if not existing or norm(canonical) != norm(existing):
                    die(f"invalid reuse for {facet}:{value}; inspect sibling labels and aliases")
                values[index] = existing
            elif decision.get("action") == "create":
                if existing:
                    die(f"cannot create existing or aliased {facet}:{value}; reuse {existing}")
                if not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
                    die(f"new {facet}:{value} needs a necessity reason")
                if not isinstance(decision.get("aliases", []), list):
                    die(f"aliases must be an array for {facet}:{value}")
                canonical = value.strip()
                vocabulary.append(canonical)
                vocabulary.sort(key=lambda item: norm(item))
                for alias in decision.get("aliases", []):
                    if not isinstance(alias, str) or not alias.strip():
                        die("aliases must be non-empty strings")
                    if canonical_match(meta, facet, alias):
                        die(f"alias already resolves to an existing label: {alias}")
                    aliases[alias.strip()] = canonical
                values[index] = canonical
            else:
                die(f"action must be reuse or create for {facet}:{value}")

    record["type"] = values_by_facet["type"][0]
    record["scenario"] = values_by_facet["scenario"][0]
    record["purpose"] = values_by_facet["purpose"][0]
    record["secondary_purposes"] = list(dict.fromkeys(values_by_facet["purpose"][1:]))
    record["domain"] = values_by_facet["domain"][0]
    record["subject"] = values_by_facet["subject"][0]
    record["visual_styles"] = list(dict.fromkeys(values_by_facet["visual_style"]))
    record["color_palettes"] = list(dict.fromkeys(values_by_facet["color_palette"]))
    record["content_keywords"] = sorted(set(values_by_facet["content_keywords"]))
    record["structure"]["forms"] = sorted(set(values_by_facet["structure"]))
    record["style"] = sorted(set(values_by_facet["style"]))


def iter_skill_paths(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from iter_skill_paths(item)
    elif isinstance(value, dict):
        for child in value.values():
            yield from iter_skill_paths(child)


def catalog_templates(catalog):
    paths = (path for name, tree in catalog.items() if name != "_meta" for path in iter_skill_paths(tree))
    try:
        return template_paths_by_id(paths)
    except ValueError as error:
        die(str(error))


def existing_hash(library, skill_path, metadata=None):
    """Return the canonical ordered digest of an archived template."""
    item = template_directory(library, skill_path)
    if metadata is None:
        metadata_path = checked_child(item, "metadata.json")
        metadata = {}
        if metadata_path.is_file():
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError, json.JSONDecodeError):
                return None
    if not isinstance(metadata, dict):
        return None

    digest = metadata.get("sha256")
    if metadata.get("sha256_schema") == ASSET_DIGEST_SCHEMA and valid_image_hash(digest):
        return digest
    certificate = metadata.get("asset_certificate")
    if isinstance(certificate, dict) and certificate.get("schema") == ASSET_DIGEST_SCHEMA:
        page_hashes = certificate.get("images")
        if (isinstance(page_hashes, list) and page_hashes
                and all(valid_image_hash(value) for value in page_hashes)
                and asset_digest_from_hashes(page_hashes) == digest):
            return digest

    asset_root = checked_child(item, "assets")
    names = metadata.get("reference_assets")
    if isinstance(names, list) and names:
        images = []
        for name in names:
            if not is_portable_path(name):
                return None
            path = checked_child(asset_root, name)
            if not path.is_file():
                return None
            images.append((name, path))
    else:
        assets = [path for path in asset_root.glob("reference.*") if checked_child(asset_root, path.name).is_file()]
        if len(assets) != 1:
            return None
        images = [(assets[0].name, assets[0])]
    return asset_digest(images)


def find_or_add(array, label):
    if not isinstance(array, list):
        die("hierarchy child must be an array")
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            die("each hierarchy array item must be a single-key object")
        key = next(iter(item))
        if norm(key) == norm(label):
            if not isinstance(item[key], list):
                die(f"hierarchy value for {key} must be an array")
            return item[key]
    child = []
    array.append({label: child})
    array.sort(key=lambda item: norm(next(iter(item))))
    return child


def slug(value):
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if not text:
        return "template"
    return text if is_portable_path(text) else "type-" + text


def reference_evidence(asset_names):
    if len(asset_names) == 1:
        return f"Inspect [the preserved reference](assets/{asset_names[0]}) before use."
    links = "\n".join(f"- [Reference {index}](assets/{name})" for index, name in enumerate(asset_names, 1))
    return f"Inspect every preserved reference in this template before use:\n\n{links}"


def make_python_skill(metadata, asset_names):
    joined = lambda values: ", ".join(f"`{value}`" for value in values)
    structure = metadata["structure"]
    components = structure.get("components", [])
    plot = metadata["python_plot"]
    return f'''---
name: design-template-{metadata["id"][4:]}
description: Redraw user-supplied {metadata["domain"]} data as a Python {plot["chart_type"]} in the {metadata["scenario"]} family using this archived visual reference and reference plotting code. Use for reproducible data visualization that should follow this composition and style while preserving the user's actual values and labels.
---

# Python Plot Template {metadata["id"]}

Use Python code to render the user's data. Do not use an image-generation model and do not edit the reference bitmap as the final deliverable.

## Evidence

- Inspect [the preserved reference](assets/{asset_names[0]}) at full resolution.
- Read [the example data](references/example_data.json) to understand the expected data roles.
- Read [the reference plotting code](scripts/reference_plot.py) for the concrete drawing technique.
- Visual intent: {plot["visual_intent"]}
- Reference canvas: `{plot["width"]} × {plot["height"]}` inches; aspect ratio `{plot.get("aspect_ratio", "unspecified")}`.

## Hierarchy

- Type: {metadata["type"]}
- Scenario / chart family: {metadata["scenario"]}
- Purpose: {metadata["purpose"]}
- Domain / discipline: {metadata["domain"]}
- Subject / specific topic: {metadata["subject"]}
- Visual Style: {joined(metadata["visual_styles"])}
- Color Palette: {joined(metadata["color_palettes"])}

## Retrieval detail

- Chart type: `{plot["chart_type"]}`
- Content keywords: {joined(metadata["content_keywords"])}
- Style: {joined(metadata["style"])}
- Forms: {joined(structure["forms"])}
- Components: {joined(components) if components else "Not reliably identified."}

## Required workflow

1. Read the user's CSV, TSV, JSON, XLSX, dataframe, or pasted values. Preserve every supplied value, label, order, unit, uncertainty, and missing-value distinction unless the user asks for a transformation.
2. Map user fields to the visual roles demonstrated by the example data and reference code. State any non-obvious mapping in the output script as a concise comment.
3. Create a new Python script for the user's data. Treat `scripts/reference_plot.py` as read-only evidence; never overwrite it or merely return its hard-coded example.
4. Reproduce the reference's chart grammar, subplot arrangement, encodings, palette relationships, typography hierarchy, legend placement, axes, annotations, spacing, and aspect ratio where compatible with the user's data.
5. Adapt responsibly when the user's row, column, or series counts differ. Prevent clipped labels, misleading scales, unreadable legends, and occlusion. Never invent observations to make the layout match.
6. Use deterministic plotting libraries such as Matplotlib, Seaborn, pandas, NumPy, SciPy, NetworkX, or Plotly as appropriate. Set a seed whenever randomness affects layout or sampling.
7. Save a high-resolution PNG and a vector PDF or SVG when the backend supports it. Use a non-interactive backend for automation, close figures, and keep the script rerunnable.
8. Run the new script, inspect the rendered output, and iterate until the data is correct and the layout is legible. Report any reference feature that could not be reproduced and why.

## Visible reference content

{metadata["content"]}
'''


def make_skill(metadata, asset_names):
    from image_geometry import geometry_markdown
    return _make_skill_body(metadata, asset_names) + geometry_markdown(metadata)


def is_generated_skill(text, template_id):
    return text.startswith(f"---\nname: design-template-{template_id[4:]}\n") and any(
        f"\n# {heading} {template_id}\n\n" in text
        for heading in ("Design Template", "Python Plot Template")
    )


def generated_skill_update(path, metadata):
    current = path.read_text(encoding="utf-8")
    if is_generated_skill(current, metadata["id"]):
        updated = make_skill(metadata, metadata["reference_assets"])
        if updated != current:
            return updated
    return None


def refresh_generated_skill(path, metadata):
    updated = generated_skill_update(path, metadata)
    if updated is not None:
        descriptor, name = tempfile.mkstemp(dir=path.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(updated)
            temporary.chmod(stat.S_IMODE(path.stat().st_mode))
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def _make_skill_body(metadata, asset_names):
    if metadata.get("rendering_method") == "python":
        return make_python_skill(metadata, asset_names)
    joined = lambda values: ", ".join(f"`{value}`" for value in values)
    structure = metadata["structure"]
    components = structure.get("components", [])
    subtype = f"\n- Subtype: `{metadata['subtype']}`" if metadata.get("subtype") else ""
    subject_family = metadata.get("subject_path", [])
    subject_family_line = f"\n- Subject family: {joined(subject_family)}" if subject_family else ""
    return f'''---
name: design-template-{metadata["id"][4:]}
description: Use this archived {metadata["type"]} reference for {metadata["scenario"]}, specifically {metadata["purpose"]} designs in {metadata["domain"]} about {metadata["subject"]}.
---

# Design Template {metadata["id"]}

{reference_evidence(asset_names)} Treat these references as design evidence and create an original composition.

## Hierarchy

- Type: {metadata["type"]}
- Scenario: {metadata["scenario"]}
- Purpose: {metadata["purpose"]}
- Domain: {metadata["domain"]}
- Subject: {metadata["subject"]}{subject_family_line}{subtype}
- Visual Style: {joined(metadata["visual_styles"])}
- Color Palette: {joined(metadata["color_palettes"])}

## Retrieval detail

- Content keywords: {joined(metadata["content_keywords"])}
- Style: {joined(metadata["style"])}

## Visible content

{metadata["content"]}

## Composition

- Forms: {joined(structure["forms"])}
- Direction: `{structure.get("direction", "unknown")}`
- Panels/sections: `{structure.get("panels", "unknown")}`
- Components: {joined(components) if components else "Not reliably identified."}

## Reuse guidance

Preserve the communication job, hierarchy, reading order, grouping, and relative emphasis. Adapt wording, entities, palette, and geometry. Inspect typography, annotations, connectors, and whitespace in the reference. Do not copy protected branding or source-specific claims without authorization.
'''


def source_images(source):
    if source.is_file():
        if source.suffix.lower() not in IMAGE_SUFFIXES:
            die(f"asset must be an image file: {source}")
        return [(source.name, source)]
    if source.is_dir():
        images = [path for path in source.rglob("*")
                  if path.suffix.lower() in IMAGE_SUFFIXES and path.is_file() and not path.is_symlink()]
        images.sort(key=lambda path: unicodedata.normalize("NFC", path.relative_to(source).as_posix()))
        if not images:
            die(f"asset folder contains no supported image files: {source}")
        return [(path.relative_to(source).as_posix(), path) for path in images]
    die(f"asset not found: {source}")


def source_digest(images):
    """Preserve the filename-dependent digest for legacy source identifiers."""
    digest = hashlib.sha256()
    for relative_name, path in images:
        digest.update(relative_name.encode("utf-8"))
        digest.update(b"\0")
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
    return digest.hexdigest()


def valid_image_hash(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def asset_digest_from_hashes(hashes):
    certificate = {"schema": ASSET_DIGEST_SCHEMA, "images": list(hashes)}
    encoded = json.dumps(certificate, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def asset_digest(images):
    """Hash the bytes of each page in order, independently of its filename."""
    hashes = []
    for _, path in images:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
        hashes.append(digest.hexdigest())
    return asset_digest_from_hashes(hashes)


def asset_names(images):
    if len(images) == 1:
        return [f"reference{images[0][1].suffix.lower() or '.asset'}"]
    names = []
    for index, (relative_name, path) in enumerate(images, 1):
        name = unicodedata.normalize("NFC", f"{index:03d}_{Path(relative_name).name}")
        if not is_portable_path(name) or len(name.encode("utf-8")) > 255:
            name = f"{index:03d}{path.suffix.lower()}"
        names.append(name)
    return names


def preserve_asset(source, destination):
    shutil.copy2(source, destination)


def read_english_skill(path):
    try:
        content = path.read_bytes()
        text = content.decode("utf-8-sig")
    except (OSError, UnicodeError) as error:
        die(f"--english-skill must point to readable UTF-8 Markdown: {error}")
    if not text.strip():
        die("--english-skill must contain a non-empty Markdown document")
    return content


def placeholder_skill(content):
    """A placeholder-only document can be archived for reference, but cannot guide a render."""
    text = content.decode("utf-8-sig").strip()
    text = re.sub(r"\A---\r?\n.*?\r?\n---(?:\r?\n|$)", "", text, count=1, flags=re.DOTALL)
    return norm(text) in {"", "todo", "to do", "tbd", "placeholder", "coming soon"}


def load_catalog(path):
    catalog = load_json(path)
    meta = catalog.get("_meta") if isinstance(catalog, dict) else None
    if not isinstance(meta, dict) or meta.get("schema_version") != "5.0":
        die("catalog must use seven-facet array-tree schema_version 5.0")
    return catalog


def _stage_template(library, staging, catalog, templates, legacy, documents,
                    images, record, english_skill_path, code, example_data):
    digest = asset_digest(images)
    template_id = f"tpl-{digest[:20]}"
    if template_id in templates:
        path = templates[template_id]
        previous = existing_hash(staging if path in documents else library, path)
        if previous is None:
            die(f"{template_id} already exists at {path}. Retrieve it to verify the full image digest.")
        if previous != digest:
            die(f"Conflicting image digests for template ID {template_id} at {path}.")
        return {"status": "duplicate", "skill_path": path}
    if digest in legacy:
        return {"status": "duplicate", "skill_path": legacy[digest]}

    meta = catalog["_meta"]
    apply_vocabulary(record, meta)
    if english_skill_path is None and record.get("rendering_method") != "python":
        die("new image templates require --english-skill pointing to a prepared SKILL.en.md")
    english_skill = read_english_skill(english_skill_path) if english_skill_path is not None else None

    skill_path = f"items/{slug(record['type'])}/{template_id}"
    item_dir = template_directory(library, skill_path)
    if item_dir.exists():
        die(f"target already exists without a matching catalog entry: {item_dir}")

    type_array = catalog.setdefault(record["type"], [])
    scenario_array = find_or_add(type_array, record["scenario"])
    purpose_array = find_or_add(scenario_array, record["purpose"])
    domain_array = find_or_add(purpose_array, record["domain"])
    subject_array = find_or_add(domain_array, record["subject"])
    visual_style_array = find_or_add(subject_array, record["visual_styles"][0])
    template_paths = find_or_add(visual_style_array, record["color_palettes"][0])
    if any(not isinstance(path, str) for path in template_paths):
        die("Color Palette leaf must contain only Skill path strings")
    if len(template_paths) >= 10:
        die("target leaf already contains 10 templates; refine Subject before archiving")

    references = asset_names(images)
    from image_geometry import measure_assets
    metadata = {
        "schema_version": "1.2",
        "id": template_id,
        "sha256": digest,
        "sha256_schema": ASSET_DIGEST_SCHEMA,
        "reference_assets": references,
        "type": record["type"],
        "scenario": record["scenario"],
        "purpose": record["purpose"],
        "domain": record["domain"],
        "subject": record["subject"],
        "visual_styles": record["visual_styles"],
        "color_palettes": record["color_palettes"],
        "subtype": record.get("subtype"),
        "domain_path": record.get("domain_path", []),
        "subject_path": record.get("subject_path", []),
        "secondary_purposes": record.get("secondary_purposes", []),
        "content_keywords": record["content_keywords"],
        "content": record["content"].strip(),
        "structure": record["structure"],
        "style": record["style"],
    }
    if record.get("generation_ready") is False or (english_skill and placeholder_skill(english_skill)):
        metadata["generation_ready"] = False
    if record.get("rendering_method") == "python":
        metadata["rendering_method"] = "python"
        metadata["python_plot"] = record["python_plot"]

    template_paths.append(skill_path)
    template_paths.sort()

    staged_item = template_directory(staging, skill_path)
    (staged_item / "assets").mkdir(parents=True)
    staged_images = [(name, staged_item / "assets" / name) for name in references]
    for (_, image), (_, staged_image) in zip(images, staged_images):
        preserve_asset(image, staged_image)
    if asset_digest(staged_images) != digest:
        die("Reference images changed during archiving; retry with the current images")
    metadata.update(measure_assets(staged_images))
    if metadata.get("rendering_method") == "python":
        (staged_item / "scripts").mkdir()
        (staged_item / "references").mkdir()
        shutil.copy2(code, staged_item / "scripts" / "reference_plot.py")
        shutil.copy2(example_data, staged_item / "references" / "example_data.json")
    (staged_item / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    staged_skill = staged_item / TEMPLATE_SKILL_FILENAME
    if english_skill is None:
        staged_skill.write_text(make_skill(metadata, references), encoding="utf-8")
    else:
        staged_skill.write_bytes(english_skill)

    documents[skill_path] = search_document(metadata)
    templates[template_id] = skill_path
    return {"status": "created", "id": template_id, "skill_path": skill_path,
            "reference_asset_count": len(references)}


def archive_batch(library, jobs):
    """Called under archive_lock. Stage one batch and append only its new templates."""
    catalog_path = checked_child(library, "catalog.json")
    catalog = load_catalog(catalog_path)
    templates = catalog_templates(catalog)
    legacy = {existing_hash(library, path): path for item, path in templates.items()
              if not re.fullmatch(r"tpl-[0-9a-f]{20}", item)}
    documents = {}
    with tempfile.TemporaryDirectory(prefix=".archive-", dir=library) as directory:
        staging = Path(directory)
        results = []
        for position, job in enumerate(jobs, 1):
            try:
                results.append(_stage_template(library, staging, catalog, templates, legacy, documents, *job))
            except (SystemExit, ValueError, OSError) as error:
                if len(jobs) > 1:
                    die(f"Batch entry {position}: {str(error).removeprefix('ERROR: ')}")
                raise
        if not documents:
            return results
        staged_catalog = staging / "catalog.json"
        staged_catalog.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staged_catalog.chmod(stat.S_IMODE(catalog_path.stat().st_mode))
        events = install_catalog(catalog_path, staged_catalog, templates.values(), documents,
                                 additions=list(documents))
        created = (result for result in results if result["status"] == "created")
        for result, event in zip(created, events, strict=True):
            result.update(event_id=event["event_id"], round=event["round"])
        return results


def archive(library, images, record, english_skill_path, code, example_data):
    """Single-template entry point for callers that already hold the archive lock."""
    result, = archive_batch(library, [(images, record, english_skill_path, code, example_data)])
    print(json.dumps(result, ensure_ascii=False, indent=2))


def _job(row, root):
    fields = {"asset", "record", "english_skill", "code", "example_data"}
    if not isinstance(row, dict) or row.keys() - fields:
        die("Each batch item must specify record and asset, with optional english_skill, code and example_data")

    def file(key, *, required=False):
        value = row.get(key)
        if value is None and not required:
            return None
        if not isinstance(value, str) or not value.strip():
            die(f"Missing or invalid file path for {key}")
        return (root / value).resolve()

    record = row.get("record")
    if not isinstance(record, dict):
        record = load_json(file("record", required=True))
    if not isinstance(record, dict):
        die("candidate record must be a JSON object")
    validate_record(record)
    images = source_images(file("asset", required=True))
    code = file("code")
    example_data = file("example_data")
    if record.get("rendering_method") == "python":
        if len(images) != 1:
            die("Python-rendered templates require exactly one bitmap reference")
        if not code or not code.is_file():
            die("--code must point to a Python file for Python-rendered templates")
        if code.suffix.lower() != ".py":
            die("--code must use a .py extension")
        if not example_data or not example_data.is_file():
            die("--example-data must point to a JSON file for Python-rendered templates")
        example_payload = load_json(example_data)
        if not isinstance(example_payload, (dict, list)):
            die("--example-data JSON must contain an object or array")
    return images, record, file("english_skill"), code, example_data


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dx add" if argv is not None else None, description=__doc__,
                                     allow_abbrev=False)
    parser.add_argument("--library", "--directory", type=Path, required=argv is None,
                        default=Path(__file__).resolve().parents[2],
                        help="Destination library. dx add defaults to the checkout containing dx.")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--record", help="Candidate JSON file")
    inputs.add_argument("--batch", type=Path, help="JSON array of jobs. Relative paths use the batch file's folder.")
    parser.add_argument("--asset", help="Reference image or directory of ordered reference pages")
    parser.add_argument("--english-skill", help="UTF-8 Markdown to archive as SKILL.en.md for a new image template")
    parser.add_argument("--code")
    parser.add_argument("--example-data")
    args = parser.parse_args(argv)
    library = args.library.resolve()
    if args.batch:
        if any((args.asset, args.english_skill, args.code, args.example_data)):
            parser.error("With --batch, place all template input paths in the batch file.")
        root = args.batch.resolve().parent
        rows = load_json(args.batch)
        if not isinstance(rows, list) or not rows:
            parser.error("--batch requires a nonempty JSON array.")
    else:
        root = Path.cwd()
        if not args.asset:
            parser.error("--asset is required when archiving a single template.")
        rows = [dict(record=args.record, asset=args.asset, english_skill=args.english_skill,
                     code=args.code, example_data=args.example_data)]

    try:
        jobs = []
        for position, row in enumerate(rows, 1):
            try:
                jobs.append(_job(row, root))
            except (SystemExit, ValueError, OSError) as error:
                if args.batch:
                    die(f"Batch entry {position}: {str(error).removeprefix('ERROR: ')}")
                raise
        with archive_lock(library):
            if not args.batch:
                return archive(library, *jobs[0])
            results = archive_batch(library, jobs)
        created = [row for row in results if row["status"] == "created"]
        print(json.dumps({"status": "archived", "created": len(created), "duplicates": len(results) - len(created),
                          "round": created[0]["round"] if created else None, "results": results},
                         ensure_ascii=False, indent=2))
    except (OSError, ValueError, sqlite3.Error) as error:
        die(str(error))


if __name__ == "__main__":
    configure_utf8()
    main()

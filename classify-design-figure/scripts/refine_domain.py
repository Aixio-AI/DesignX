#!/usr/bin/env python3
"""Safely rename or split one Domain leaf and migrate its Template Skills."""

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

from archive_template import TEMPLATE_SKILL_FILENAME, refresh_generated_skill
from library_paths import archive_lock, checked_child, configure_utf8, template_directory


def fail(message):
    raise SystemExit(message)


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(f"cannot read JSON {path}: {exc}")


def norm(value):
    return " ".join(value.casefold().split())


def child(array, label, facet):
    if not isinstance(array, list):
        fail(f"{facet} parent must be an array")
    matches = []
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            fail(f"invalid {facet} node")
        key = next(iter(item))
        if norm(key) == norm(label):
            matches.append((item, key, item[key]))
    if len(matches) != 1:
        fail(f"expected one {facet} node for {label!r}, found {len(matches)}")
    return matches[0]


def iter_skill_paths(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from iter_skill_paths(item)
    elif isinstance(value, dict):
        for child_value in value.values():
            yield from iter_skill_paths(child_value)


def faceted_paths(library, paths):
    grouped = {}
    for skill_path in sorted(paths):
        metadata = load(checked_child(template_directory(library, skill_path), "metadata.json"))
        visual_styles = metadata.get("visual_styles")
        color_palettes = metadata.get("color_palettes")
        if not isinstance(visual_styles, list) or not visual_styles:
            fail(f"missing visual_styles: {skill_path}")
        if not isinstance(color_palettes, list) or not color_palettes:
            fail(f"missing color_palettes: {skill_path}")
        subject = metadata.get("subject")
        if not isinstance(subject, str) or not subject.strip():
            fail(f"missing subject: {skill_path}")
        grouped.setdefault(subject, {}).setdefault(visual_styles[0], {}).setdefault(color_palettes[0], []).append(skill_path)
    return [
        {subject: [
            {style: [{palette: grouped[subject][style][palette]}
                     for palette in sorted(grouped[subject][style], key=norm)]}
            for style in sorted(grouped[subject], key=norm)
        ]}
        for subject in sorted(grouped, key=norm)
    ]


def write_atomic(path, data):
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", required=True, type=Path)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    args.library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args)
    with archive_lock(args.library):
        return run(args)


def run(args):
    spec = load(args.spec)
    required = ("type", "scenario", "purpose", "source_domain", "reason", "assignments")
    for key in required:
        if not spec.get(key):
            fail(f"missing refinement field: {key}")
    assignments = spec["assignments"]
    if not isinstance(assignments, dict) or not assignments:
        fail("assignments must be a non-empty object")

    catalog_path = checked_child(args.library, "catalog.json")
    catalog = load(catalog_path)
    if catalog.get("_meta", {}).get("schema_version") != "5.0":
        fail("catalog must use seven-facet schema_version 5.0")
    type_key = next((key for key in catalog if key != "_meta" and norm(key) == norm(spec["type"])), None)
    if type_key is None:
        fail(f"type not found: {spec['type']}")
    _, scenario_key, scenarios = child(catalog[type_key], spec["scenario"], "scenario")
    _, purpose_key, domains = child(scenarios, spec["purpose"], "purpose")
    source_item, source_key, source_descendants = child(domains, spec["source_domain"], "domain")
    source_paths = list(iter_skill_paths(source_descendants))
    if not source_paths:
        fail("source Domain must contain at least one Skill path")

    assigned = [path for paths in assignments.values() for path in paths]
    if any(not isinstance(label, str) or not label.strip() for label in assignments):
        fail("assignment labels must be non-empty strings")
    if any(not isinstance(paths, list) or any(not isinstance(path, str) for path in paths) for paths in assignments.values()):
        fail("each assignment must be a list of Skill paths")
    if len(assigned) != len(set(assigned)):
        fail("a Skill path appears in more than one assignment")
    if set(assigned) != set(source_paths):
        missing = sorted(set(source_paths) - set(assigned))
        extra = sorted(set(assigned) - set(source_paths))
        fail(f"assignments must partition the source exactly; missing={missing}, extra={extra}")

    metadata_updates = []
    for label, paths in assignments.items():
        for skill_path in paths:
            metadata_path = checked_child(template_directory(args.library, skill_path), "metadata.json")
            metadata = load(metadata_path)
            if norm(metadata.get("domain", "")) != norm(source_key):
                fail(f"metadata Domain mismatch: {metadata_path}")
            domain_path = metadata.get("domain_path", [])
            if not isinstance(domain_path, list):
                fail(f"domain_path must be an array: {metadata_path}")
            metadata["domain"] = label
            metadata["schema_version"] = "1.2"
            if norm(label) != norm(source_key) and not any(norm(item) == norm(source_key) for item in domain_path):
                metadata["domain_path"] = [source_key] + domain_path
            metadata_updates.append((metadata_path, metadata, label))

    domains.remove(source_item)
    for label, paths in assignments.items():
        if not paths:
            continue
        existing = next((item for item in domains if norm(next(iter(item))) == norm(label)), None)
        if existing is None:
            domains.append({label: faceted_paths(args.library, paths)})
        else:
            key = next(iter(existing))
            merged = list(iter_skill_paths(existing[key])) + paths
            if len(merged) != len(set(merged)):
                fail(f"duplicate path after merging Domain {key}")
            existing[key] = faceted_paths(args.library, merged)
    domains.sort(key=lambda item: norm(next(iter(item))))

    meta = catalog.get("_meta", {})
    vocabulary = meta.get("vocabulary", {}).get("domain")
    if not isinstance(vocabulary, list):
        fail("catalog Domain vocabulary is missing")
    for label, paths in assignments.items():
        if paths and not any(norm(item) == norm(label) for item in vocabulary):
            vocabulary.append(label)
    source_still_used = any(
        isinstance(item, dict) and any(norm(key) == norm(source_key) for key in item)
        for type_name, type_array in catalog.items() if type_name != "_meta" and isinstance(type_array, list)
        for scenario in type_array if isinstance(scenario, dict)
        for purposes in scenario.values() if isinstance(purposes, list)
        for purpose in purposes if isinstance(purpose, dict)
        for domain_array in purpose.values() if isinstance(domain_array, list)
        for item in domain_array
    )
    if not source_still_used:
        vocabulary[:] = [item for item in vocabulary if norm(item) != norm(source_key)]
    vocabulary.sort(key=norm)

    plan = {
        "hierarchy": [type_key, scenario_key, purpose_key, source_key],
        "reason": spec["reason"],
        "source_count": len(source_paths),
        "assignments": {key: len(value) for key, value in assignments.items() if value},
        "metadata_updates": len(metadata_updates),
        "apply": args.apply,
    }
    if not args.apply:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = args.library / ".taxonomy-backups" / f"domain-refinement-{stamp}"
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copy2(catalog_path, backup / "catalog.json")
    for metadata_path, _, _ in metadata_updates:
        for source in (metadata_path, checked_child(metadata_path.parent, TEMPLATE_SKILL_FILENAME)):
            relative = source.relative_to(args.library)
            destination = backup / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)

    for metadata_path, metadata, _ in metadata_updates:
        write_atomic(metadata_path, metadata)
        refresh_generated_skill(checked_child(metadata_path.parent, TEMPLATE_SKILL_FILENAME), metadata)
    write_atomic(catalog_path, catalog)
    plan["backup"] = str(backup)
    print(json.dumps(plan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()

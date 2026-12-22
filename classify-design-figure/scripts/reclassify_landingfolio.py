#!/usr/bin/env python3
"""Replace Landingfolio vendor-based Subjects with service/function categories."""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import tempfile
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from archive_designkit_aixio import sort_catalog_tree
from archive_landingfolio import (
    build_record,
    load_ocr_evidence,
    ocr_text_for,
    subject_label,
)
from archive_template import (
    TEMPLATE_SKILL_FILENAME,
    facet_values,
    find_or_add,
    generated_skill_update,
    norm,
    refresh_generated_skill,
    validate_record,
)

from library_paths import archive_lock, checked_child, configure_utf8, metadata_files, template_directory, template_paths_by_id


BRAND_SUBJECT_PATTERN = re.compile(
    r"^(?:Website|SaaS Product|Business Service|Digital Product|Software Product|Design Tool|"
    r"Social Media Tool|Email Platform|Marketing Platform|Health Platform|Real Estate Platform|"
    r"Mobile App|Online Store)\s*[—–-]\s*",
    flags=re.IGNORECASE,
)
NON_SEMANTIC_PATTERN = re.compile(
    r"\bReference Set\s+\d+\b|\b(?:Hero[- ]led|Balanced[- ]density|Accent Palette)\b",
    flags=re.IGNORECASE,
)
FALLBACK_SUBJECTS = {
    "Business Operations Software", "Professional Business Services", "Consumer Digital Service",
    "Digital Information Service", "AI Productivity Software",
}
GENERIC_UI_SUBJECTS = {
    "website", "saas product", "business service", "digital product", "software product",
    "design tool", "social media tool", "email platform", "marketing platform",
    "health platform", "real estate platform", "mobile app", "online store",
}


def invalid_ui_subject(value):
    return norm(value) in GENERIC_UI_SUBJECTS or bool(BRAND_SUBJECT_PATTERN.search(value))


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json_atomic(path, payload):
    temporary = path.with_name(f".{path.name}.landingfolio-service.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def write_text_atomic(path, text):
    temporary = path.with_name(f".{path.name}.landingfolio-service.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def load_manifest(path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    grouped = defaultdict(list)
    for row in rows:
        grouped[f"{row['slug']}::{row['page_type']}"].append(row)
    return rows, grouped


def load_report(path):
    result = {}
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                item = json.loads(line)
                result[item["source_key"]] = item
    return result


def choose_source(keys, groups, ocr_index):
    candidates = []
    for key in keys:
        rows = groups.get(key)
        if not rows:
            continue
        subject, subject_path, domain = subject_label(rows, ocr_text_for(rows, ocr_index))
        candidates.append({
            "source_key": key,
            "rows": rows,
            "subject": subject,
            "subject_path": subject_path,
            "domain": domain,
        })
    if not candidates:
        raise RuntimeError(f"no manifest group found for report keys: {keys}")
    votes = Counter((item["subject"], item["domain"]) for item in candidates)
    candidates.sort(key=lambda item: (
        -votes[(item["subject"], item["domain"])],
        item["subject"] in FALLBACK_SUBJECTS,
        item["rows"][0]["page_type"] != "landing-page",
        item["source_key"],
    ))
    return candidates[0]


def updated_metadata(before, chosen, ocr_index):
    rows = chosen["rows"]
    record, _ = build_record(rows, {}, ocr_text_for(rows, ocr_index))
    after = dict(before)
    for key in ("domain", "subject", "subject_path", "content_keywords", "content"):
        after[key] = record[key]
    after["schema_version"] = "1.2"
    validate_record({
        key: after[key]
        for key in (
            "type", "scenario", "purpose", "domain", "subject", "domain_path", "subject_path",
            "visual_styles", "color_palettes", "subtype", "secondary_purposes", "content_keywords",
            "content", "structure", "style",
        )
    } | {"vocabulary_decisions": []})
    return after


def metadata_record(metadata, catalog_meta):
    record = {
        key: metadata[key]
        for key in (
            "type", "scenario", "purpose", "domain", "subject", "domain_path", "subject_path",
            "visual_styles", "color_palettes", "subtype", "secondary_purposes", "content_keywords",
            "content", "structure", "style",
        )
    }
    decisions = []
    for facet, values in facet_values(record).items():
        canonical_values = {norm(value): value for value in catalog_meta["vocabulary"].get(facet, [])}
        for value in values:
            canonical = canonical_values.get(norm(value), value)
            decisions.append({"facet": facet, "term": value, "action": "reuse", "canonical": canonical})
    record["vocabulary_decisions"] = decisions
    return record


def rebuild_catalog(catalog, metadata_by_path):
    template_paths_by_id(metadata_by_path)
    meta = json.loads(json.dumps(catalog["_meta"], ensure_ascii=False))
    rebuilt = {"_meta": meta}
    used = defaultdict(set)
    leaves = Counter()
    for skill_path, metadata in sorted(metadata_by_path.items()):
        if metadata.get("schema_version") != "1.2":
            raise RuntimeError(f"metadata schema is not 1.2: {skill_path}")
        scenarios = rebuilt.setdefault(metadata["type"], [])
        purposes = find_or_add(scenarios, metadata["scenario"])
        domains = find_or_add(purposes, metadata["purpose"])
        subjects = find_or_add(domains, metadata["domain"])
        styles = find_or_add(subjects, metadata["subject"])
        palettes = find_or_add(styles, metadata["visual_styles"][0])
        paths = find_or_add(palettes, metadata["color_palettes"][0])
        paths.append(skill_path)
        # Catalog insertion matches labels by normalized spelling, so capacity
        # accounting must do the same (for example, `Fashion Styling` and
        # `Fashion & Styling` resolve to one catalog node).
        key = tuple(norm(value) for value in (
            metadata["type"], metadata["scenario"], metadata["purpose"], metadata["domain"],
            metadata["subject"], metadata["visual_styles"][0], metadata["color_palettes"][0],
        ))
        leaves[key] += 1
        for facet, values in facet_values(metadata).items():
            used[facet].update(values)
        used["subject"].update(metadata.get("subject_path", []))
    over = sorted((count, key) for key, count in leaves.items() if count > 10)
    if over:
        count, key = over[-1]
        raise RuntimeError(f"leaf exceeds 10 paths ({count}): {' / '.join(key)}")
    sort_catalog_tree(rebuilt)
    vocabulary = meta.setdefault("vocabulary", {})
    for facet, values in used.items():
        if facet == "subject":
            vocabulary[facet] = sorted(values, key=norm)
        else:
            vocabulary[facet] = sorted(set(vocabulary.get(facet, [])) | values, key=norm)
    subject_values = {norm(value) for value in vocabulary.get("subject", [])}
    aliases = meta.setdefault("aliases", {}).setdefault("subject", {})
    meta["aliases"]["subject"] = {
        alias: canonical for alias, canonical in aliases.items() if norm(canonical) in subject_values
    }
    return rebuilt, leaves


def create_backup(library, paths, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(set(paths)):
            if path.is_file():
                archive.write(path, path.relative_to(library).as_posix())


def rewrite_candidates(path, report, metadata_by_path, catalog_meta):
    records = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            item = json.loads(line)
            report_item = report.get(item.get("source_key"), {})
            skill_path = report_item.get("skill_path")
            metadata = metadata_by_path.get(skill_path)
            if metadata:
                item["record"] = metadata_record(metadata, catalog_meta)
            records.append(item)
    text = "".join(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n" for item in records)
    write_text_atomic(path, text)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--ocr-evidence", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    args.library = args.library.expanduser().resolve()
    if not args.apply:
        return run(args)
    with archive_lock(args.library):
        return run(args)


def run(args):
    source = args.source.expanduser().resolve()
    library = args.library
    state_dir = library / ".bulk-archive" / "landingfolio"
    manifest = (args.manifest or source / "images" / "download_manifest.csv").resolve()
    ocr_path = (args.ocr_evidence or state_dir / "ocr-evidence.jsonl").resolve()
    report_path = state_dir / "report.jsonl"
    candidates_path = state_dir / "candidate-records.jsonl"
    state_path = state_dir / "state.json"
    catalog_path = checked_child(library, "catalog.json")

    rows, groups = load_manifest(manifest)
    ocr_index = load_ocr_evidence(ocr_path, rows)
    report = load_report(report_path)
    by_path = defaultdict(list)
    for source_key, item in report.items():
        if item.get("skill_path"):
            by_path[item["skill_path"]].append(source_key)

    catalog = load_json(catalog_path)
    metadata_by_path = {}
    for metadata_path in sorted(metadata_files(library)):
        skill_path = metadata_path.parent.relative_to(library).as_posix()
        metadata_by_path[skill_path] = load_json(metadata_path)

    changes = []
    for skill_path, keys in sorted(by_path.items()):
        before = metadata_by_path.get(skill_path)
        if before is None:
            raise RuntimeError(f"missing Landingfolio metadata: {skill_path}")
        chosen = choose_source(keys, groups, ocr_index)
        after = updated_metadata(before, chosen, ocr_index)
        skill_file = checked_child(template_directory(library, skill_path), TEMPLATE_SKILL_FILENAME)
        if after != before or generated_skill_update(skill_file, after) is not None:
            changes.append({
                "skill_path": skill_path,
                "source_keys": sorted(keys),
                "evidence_source_key": chosen["source_key"],
                "before": before,
                "after": after,
            })
            metadata_by_path[skill_path] = after

    rebuilt, leaves = rebuild_catalog(catalog, metadata_by_path)
    landing_after = [metadata_by_path[path] for path in by_path]
    summary = {
        "mode": "apply" if args.apply else "dry-run",
        "source_images": len(rows),
        "source_groups": len(groups),
        "source_sites_with_ocr": len(ocr_index.get("by_host", {})),
        "landingfolio_template_paths": len(by_path),
        "changed_templates": len(changes),
        "brand_style_subjects_before": sum(invalid_ui_subject(item["before"]["subject"]) for item in changes),
        "brand_style_subjects_after": sum(invalid_ui_subject(item["subject"]) for item in landing_after),
        "non_semantic_subjects_after": sum(bool(NON_SEMANTIC_PATTERN.search(item["subject"])) for item in landing_after),
        "maximum_leaf_size": max(leaves.values(), default=0),
        "over_limit_leaf_count": sum(count > 10 for count in leaves.values()),
        "subject_count": len({item["subject"] for item in landing_after}),
        "fallback_subject_counts": dict(sorted(Counter(
            item["subject"] for item in landing_after if item["subject"] in FALLBACK_SUBJECTS
        ).items())),
        "samples": [
            {
                "skill_path": item["skill_path"],
                "source_key": item["evidence_source_key"],
                "before": item["before"]["subject"],
                "after": item["after"]["subject"],
            }
            for item in changes[:30]
        ],
    }
    oso_path = next((item["skill_path"] for item in report.values() if item["source_key"] == "oso::landing-page"), None)
    if not oso_path or metadata_by_path[oso_path]["subject"] != "Kafka Consulting Services":
        raise RuntimeError("OSO must classify as Kafka Consulting Services")
    if summary["brand_style_subjects_after"] or summary["non_semantic_subjects_after"]:
        raise RuntimeError("Landingfolio still contains forbidden Subject labels")

    if not args.apply:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return
    if not changes and rebuilt == catalog:
        summary["idempotent"] = True
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    migration_dir = library / ".taxonomy-migrations" / "landingfolio-service-subject-v1"
    backup_path = migration_dir / f"backup-{stamp}.zip"
    audit_path = migration_dir / f"audit-{stamp}.jsonl"
    backup_files = [catalog_path, candidates_path, state_path]
    for item in changes:
        item_dir = template_directory(library, item["skill_path"])
        backup_files.extend((checked_child(item_dir, "metadata.json"), checked_child(item_dir, TEMPLATE_SKILL_FILENAME)))
    create_backup(library, backup_files, backup_path)

    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=migration_dir, delete=False) as handle:
        audit_temporary = Path(handle.name)
        for item in changes:
            handle.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
    audit_temporary.replace(audit_path)

    for item in changes:
        item_dir = template_directory(library, item["skill_path"])
        write_json_atomic(checked_child(item_dir, "metadata.json"), item["after"])
        refresh_generated_skill(checked_child(item_dir, TEMPLATE_SKILL_FILENAME), item["after"])
    write_json_atomic(catalog_path, rebuilt)
    rewrite_candidates(candidates_path, report, metadata_by_path, rebuilt["_meta"])
    prior_state = load_json(state_path) if state_path.is_file() else {}
    write_json_atomic(state_path, {
        **prior_state,
        "service_subject_migration": {
            **summary,
            "backup": str(backup_path),
            "audit": str(audit_path),
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        },
    })
    summary["backup"] = str(backup_path)
    summary["audit"] = str(audit_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()

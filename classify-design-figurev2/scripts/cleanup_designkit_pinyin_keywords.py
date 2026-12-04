#!/usr/bin/env python3
"""Replace DesignKit source-pinyin tags with concise semantic English tags."""

import argparse
import json
import os
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

from archive_designkit_aixio import content_keywords
from archive_template import TEMPLATE_SKILL_FILENAME, norm, refresh_generated_skill


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json_atomic(path, payload):
    temporary = path.with_name(f".{path.name}.keyword-cleanup.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def link_or_copy(source, destination):
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)


def created_source_paths(report_path):
    result = {}
    with report_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("status") == "created":
                result[item["source_key"]] = item["skill_path"]
    return result


def desired_keywords(metadata):
    evidence = {"title": metadata.get("content", ""), "keyword_names": []}
    return content_keywords(evidence, metadata["domain"], metadata["purpose"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    library = args.library.resolve()
    state_dir = library / ".bulk-archive" / "designkit-aixio"
    report_path = state_dir / "report.jsonl"
    candidate_path = state_dir / "candidate-records.jsonl"
    source_paths = created_source_paths(report_path)

    updates = {}
    removed = Counter()
    added = Counter()
    for skill_path in sorted(set(source_paths.values())):
        metadata_path = library / skill_path / "metadata.json"
        metadata = load_json(metadata_path)
        old = metadata.get("content_keywords", [])
        new = desired_keywords(metadata)
        if old == new:
            continue
        updates[skill_path] = (metadata, old, new)
        removed.update(set(old) - set(new))
        added.update(set(new) - set(old))

    summary = {
        "mode": "apply" if args.apply else "dry-run",
        "created_templates_scanned": len(set(source_paths.values())),
        "metadata_files_changed": len(updates),
        "distinct_removed_terms": len(removed),
        "removed_keyword_occurrences": sum(removed.values()),
        "distinct_added_terms": len(added),
        "added_keyword_occurrences": sum(added.values()),
        "removed_examples": [term for term, _ in removed.most_common(30)],
        "added_examples": [term for term, _ in added.most_common(30)],
    }
    if not args.apply:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = state_dir / "keyword-backups" / stamp
    backup_dir.mkdir(parents=True)
    link_or_copy(library / "catalog.json", backup_dir / "catalog.json")
    link_or_copy(candidate_path, backup_dir / "candidate-records.jsonl")
    with (backup_dir / "old-content-keywords.jsonl").open("w", encoding="utf-8") as handle:
        for skill_path, (_, old, new) in updates.items():
            handle.write(json.dumps({"skill_path": skill_path, "old": old, "new": new}, ensure_ascii=False) + "\n")

    for index, (skill_path, (metadata, _, new)) in enumerate(updates.items(), 1):
        item_dir = library / skill_path
        metadata["content_keywords"] = new
        write_json_atomic(item_dir / "metadata.json", metadata)
        refresh_generated_skill(item_dir / TEMPLATE_SKILL_FILENAME, metadata)
        if index % 5000 == 0:
            print(json.dumps({"metadata_updated": index, "total": len(updates)}), flush=True)

    candidate_temp = candidate_path.with_name(".candidate-records.jsonl.keyword-cleanup.tmp")
    with candidate_path.open("r", encoding="utf-8") as source, candidate_temp.open("w", encoding="utf-8") as destination:
        for line in source:
            if not line.strip():
                continue
            item = json.loads(line)
            skill_path = source_paths.get(item.get("source_key"))
            update = updates.get(skill_path)
            if update:
                new = update[2]
                record = item["record"]
                record["content_keywords"] = new
                decisions = [decision for decision in record.get("vocabulary_decisions", []) if decision.get("facet") != "content_keywords"]
                decisions.extend({"facet": "content_keywords", "term": term, "action": "reuse", "canonical": term} for term in new)
                record["vocabulary_decisions"] = decisions
            destination.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
    candidate_temp.replace(candidate_path)

    catalog_path = library / "catalog.json"
    catalog = load_json(catalog_path)
    used = set()
    for metadata_path in (library / "items").rglob("metadata.json"):
        metadata = load_json(metadata_path)
        used.update(metadata.get("content_keywords", []))
    vocabulary = catalog["_meta"]["vocabulary"]
    current = vocabulary.get("content_keywords", [])
    retained = [term for term in current if term not in removed or term in used]
    vocabulary["content_keywords"] = sorted(set(retained) | used, key=norm)
    write_json_atomic(catalog_path, catalog)

    summary.update({
        "backup": str(backup_dir),
        "content_keyword_vocabulary_before": len(current),
        "content_keyword_vocabulary_after": len(vocabulary["content_keywords"]),
    })
    write_json_atomic(state_dir / "keyword-cleanup-state.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

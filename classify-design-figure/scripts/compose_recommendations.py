#!/usr/bin/env python3
"""Compose a request ranking and preferences from one inspected candidate pool."""

import argparse
import json
from pathlib import Path
import sys
import unicodedata

from library_paths import configure_utf8, template_key


RECOMMENDATION_LIMIT = 10
REQUEST_SLOTS = 6
PREFERENCE_SLOTS = RECOMMENDATION_LIMIT - REQUEST_SLOTS
REQUEST = "request"
PERSONALIZED = "request-and-preference"
PREFERENCE_FACETS = frozenset({
    "visual_style", "color_palette", "layout", "typography", "imagery",
    "information_density", "text_capacity",
})


def template_id(value, field):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{field} must be a nonempty template ID without outer whitespace")
    return value


def normalized_label(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def known_facet(value, field):
    facet = normalized_label(value, field)
    if facet not in PREFERENCE_FACETS:
        raise ValueError(f"{field} {value!r} is not a supported preference facet")
    return facet


def read_request_ranking(rows):
    if not isinstance(rows, list):
        raise ValueError("request_ranked must be a list")

    full_matches = {}
    observed_traits = {}
    preference_eligible = set()
    for index, row in enumerate(rows):
        where = f"request_ranked[{index}]"
        if not isinstance(row, dict) or not isinstance(row.get("full_match"), bool):
            raise ValueError(f"{where} must be an object with a boolean full_match")
        identifier = template_id(row.get("id"), f"{where}.id")
        if identifier in full_matches:
            raise ValueError(f"Duplicate request_ranked ID {identifier!r}")
        eligible = row.get("preference_eligible", True)
        if not isinstance(eligible, bool):
            raise ValueError(f"{where}.preference_eligible must be a boolean")
        if eligible:
            preference_eligible.add(identifier)

        raw_traits = row.get("traits", {})
        if not isinstance(raw_traits, dict):
            raise ValueError(f"{where}.traits must be an object")
        traits = {}
        for name, values in raw_traits.items():
            facet = known_facet(name, f"{where}.traits facet")
            if not isinstance(values, list):
                raise ValueError(f"{where}.traits[{name!r}] must be a list of labels")
            traits.setdefault(facet, set()).update(
                normalized_label(value, f"{where}.traits[{name!r}] label") for value in values
            )
        full_matches[identifier] = row["full_match"]
        observed_traits[identifier] = traits

    return full_matches, observed_traits, preference_eligible


def read_summary(summary):
    if not isinstance(summary, dict):
        raise ValueError("preference_summary must be an object")
    selection_count = summary.get("selection_count")
    if type(selection_count) is not int or selection_count < 0:
        raise ValueError("preference_summary.selection_count must be a nonnegative integer")
    if not isinstance(summary.get("templates"), list) or not isinstance(summary.get("traits"), dict):
        raise ValueError("preference_summary needs a templates list and a traits object")

    def read_count(entry, where):
        count = entry.get("count") if isinstance(entry, dict) else None
        if type(count) is not int or not 0 < count <= selection_count:
            raise ValueError(f"{where}.count must be a positive integer within selection_count")
        return count

    template_counts = {}
    for index, entry in enumerate(summary["templates"]):
        where = f"preference_summary.templates[{index}]"
        count = read_count(entry, where)
        identifier = template_id(entry.get("template_path"), f"{where}.template_path")
        if identifier in template_counts:
            raise ValueError(f"Duplicate preference_summary template {identifier!r}")
        template_counts[identifier] = count
    if sum(template_counts.values()) > selection_count:
        raise ValueError("preference_summary template counts exceed selection_count")

    history_traits = {}
    for name, entries in summary["traits"].items():
        where = f"preference_summary.traits[{name!r}]"
        facet = known_facet(name, "preference_summary.traits facet")
        if not isinstance(entries, list) or facet in history_traits:
            raise ValueError(f"{where} must be a unique facet with a list of counts")
        values = {}
        for index, entry in enumerate(entries):
            count = read_count(entry, f"{where}[{index}]")
            label = normalized_label(entry.get("value"), f"{where}[{index}].value")
            if label in values:
                raise ValueError(f"Duplicate preference_summary label {entry['value']!r} in {name!r}")
            values[label] = {"value": entry["value"], "count": count}
        history_traits[facet] = values

    return template_counts, history_traits


def rank_by_preference(baseline, observed_traits, summary):
    template_counts, history_traits = read_summary(summary)
    scores = {}
    evidence = {}
    for identifier in baseline:
        template_selections = template_counts.get(identifier, 0)
        matched_traits = {}
        for facet, observed_labels in observed_traits[identifier].items():
            history = history_traits.get(facet, {})
            shared_labels = sorted(observed_labels.intersection(history))
            if shared_labels:
                strongest = max(shared_labels, key=lambda label: history[label]["count"])
                matched_traits[facet] = history[strongest]

        score = template_selections + sum(trait["count"] for trait in matched_traits.values())
        if score > 0:
            scores[identifier] = score
            evidence[identifier] = {
                "template_selections": template_selections,
                "traits": matched_traits,
            }

    # Scores are collected in baseline order, so ties retain the request ranking.
    return sorted(scores, key=lambda identifier: -scores[identifier]), evidence


def action_labels(language):
    """Return known UI translations. The calling Skill localizes other languages."""
    if not language:
        return {}
    if not isinstance(language, str):
        raise ValueError("language must be a language tag")
    tags = language.strip().replace("_", "-").lower().split("-")
    key = tags[0]
    if key == "zh" and ("hant" in tags or ("hans" not in tags and {"tw", "hk", "mo"}.intersection(tags))):
        key = "zh-Hant"
    path = Path(__file__).resolve().parents[1] / "references" / "recommendation-labels.json"
    return json.loads(path.read_text(encoding="utf-8")).get(key, {})


def compose_recommendations(payload):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object with request_ranked")

    full_matches, observed_traits, preference_eligible = read_request_ranking(payload.get("request_ranked"))
    shown = payload.get("shown_ids", [])
    if not isinstance(shown, list):
        raise ValueError("shown_ids must be a list of previously displayed template IDs or paths")
    previous = {template_key(identifier): identifier for identifier in shown}
    unseen = (identifier for identifier in full_matches if template_key(identifier) not in previous)
    baseline = sorted(unseen, key=lambda identifier: not full_matches[identifier])
    preference_ranking, evidence = [], {}
    summary = payload.get("preference_summary")
    if summary is not None:
        eligible = [identifier for identifier in baseline if identifier in preference_eligible]
        preference_ranking, evidence = rank_by_preference(eligible, observed_traits, summary)

    basis = dict.fromkeys(baseline[:REQUEST_SLOTS], REQUEST)
    preference_candidates = sorted(
        (identifier for identifier in preference_ranking if identifier not in basis),
        key=lambda identifier: not full_matches[identifier],
    )
    basis.update(dict.fromkeys(preference_candidates[:PREFERENCE_SLOTS], PERSONALIZED))

    remaining_slots = RECOMMENDATION_LIMIT - len(basis)
    remaining_candidates = [identifier for identifier in baseline if identifier not in basis]
    basis.update(dict.fromkeys(remaining_candidates[:remaining_slots], REQUEST))

    recommendations = []
    for identifier in baseline:
        if identifier not in basis:
            continue
        row = {"id": identifier, "full_match": full_matches[identifier], "basis": basis[identifier]}
        if row["basis"] == PERSONALIZED and identifier in evidence:
            row["preference_evidence"] = evidence[identifier]
        recommendations.append(row)

    preference_count = sum(row["basis"] == PERSONALIZED for row in recommendations)
    for row in recommendations:
        previous[template_key(row["id"])] = row["id"]
    labels = action_labels(payload.get("language"))

    def option(offset, action):
        if not recommendations:
            return None
        item = {"number": len(recommendations) + offset, "action": action}
        if action in labels:
            item["label"] = labels[action]
        return item

    return {
        "recommendations": recommendations,
        "shown_ids": list(previous.values()),
        # The two choices follow the visible templates and do not count toward the ranking.
        "recommend_again_option": option(1, "recommend_again"),
        "original_option": option(2, "generate_original"),
        "best_recommendation": recommendations[0]["id"] if recommendations else None,
        "request_count": len(recommendations) - preference_count,
        "preference_count": preference_count,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="UTF-8 request JSON file (default: stdin)")
    args = parser.parse_args()
    try:
        payload = (json.loads(args.input.expanduser().read_text(encoding="utf-8-sig"))
                   if args.input else json.load(sys.stdin))
        result = compose_recommendations(payload)
    except (ValueError, OSError) as error:
        print(f"compose_recommendations: {error}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0


if __name__ == "__main__":
    configure_utf8(stdin=True)
    sys.exit(main())

#!/usr/bin/env python3
"""Compose a request ranking and preferences from one inspected candidate pool."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys
import unicodedata

from library_paths import configure_utf8, template_key
from preference_features import FACETS as PREFERENCE_FACETS, normalize_profile
from preference_model import neighbor_terms, normalize_context, preference_scores, redundancy, semantic_lookup


RECOMMENDATION_LIMIT = 10
REQUEST_SLOTS = 6
PREFERENCE_SLOTS = RECOMMENDATION_LIMIT - REQUEST_SLOTS
REQUEST = "request"
PERSONALIZED = "request-and-preference"


def _load_history(database, context):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "summarize-design-preferences" / "scripts"))
    from preference_memory import load_cases
    return load_cases(database, context)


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


def compose_recommendations(payload, *, database=None, terms_only=False):
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object with request_ranked")

    context = normalize_context(payload["context"]) if "context" in payload else None
    half_life = payload.get("half_life_days", 90)
    if type(half_life) not in (int, float) or not 0 < half_life <= 36500:
        raise ValueError("half_life_days must be positive and at most 36500")
    semantic = semantic_lookup(payload.get("semantic_matches", []))
    if terms_only:
        if database is None or context is None:
            raise ValueError("--neighbor-terms requires --db and context")
        return neighbor_terms(context, _load_history(database, context), semantic, half_life_days=half_life)

    if context is not None and not {"scenario", "purpose"} <= context.keys():
        raise ValueError("Include the brief's type, scenario and purpose to record a recommendation round")

    rows = payload.get("request_ranked")
    full_matches, observed_traits, preference_eligible = read_request_ranking(rows)
    profiles = {row["id"]: normalize_profile(row.get("traits", {}), row.get("features", {}))
                for row in rows} if context is not None else {}
    shown = payload.get("shown_ids", [])
    if not isinstance(shown, list):
        raise ValueError("shown_ids must be a list of previously displayed template IDs or paths")
    previous = {template_key(identifier): identifier for identifier in shown}
    seen = set(previous)
    baseline = []
    for identifier in sorted(full_matches, key=lambda name: not full_matches[name]):
        key = template_key(identifier)
        if key not in seen:
            seen.add(key)
            baseline.append(identifier)

    limit = payload.get("limit", RECOMMENDATION_LIMIT)
    if type(limit) is not int or not 1 <= limit <= RECOMMENDATION_LIMIT:
        raise ValueError("limit must be an integer from 1 to 10")
    basis = dict.fromkeys(baseline[:min(REQUEST_SLOTS, limit)], REQUEST)
    # Preserve every full-match seat. A near match cannot displace a full match.
    open_pool = baseline[len(basis):]
    eligible = [i for i in open_pool if i in preference_eligible]
    summary = payload.get("preference_summary")
    scores, evidence, budget = {}, {}, 0
    if database is not None:
        if context is None or summary is not None:
            raise ValueError("--db requires context and cannot be combined with preference_summary")
        if eligible and len(basis) < limit:
            scores, evidence, budget = preference_scores(
                context, {i: profiles[i] for i in eligible}, _load_history(database, context), semantic,
                half_life_days=half_life
            )
    elif summary is not None:
        # Older clients supply only aggregate counts, without per-event exposure data.
        preference_ranking, evidence = rank_by_preference(eligible, observed_traits, summary)
        scores = {i: len(preference_ranking) - j for j, i in enumerate(preference_ranking)}
        budget = PREFERENCE_SLOTS

    for full in (True, False):
        pool = [i for i in open_pool if full_matches[i] == full]
        seats = min(limit - len(basis), len(pool))
        for _ in range(seats):
            candidates = [i for i in pool if i in scores] if budget else []
            if candidates:
                def priority(i):
                    if database is None:
                        return scores[i]
                    overlap = redundancy(profiles[i], (profiles[j] for j in basis), semantic)
                    return scores[i] * (1 - .35 * overlap)

                pick = max(candidates, key=priority)
                basis[pick] = PERSONALIZED
                budget -= 1
            else:
                pick = pool[0]
                basis[pick] = REQUEST
            pool.remove(pick)

    # Display in current-brief order, even when a later template earns a personal seat.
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

    result = {
        "recommendations": recommendations,
        "shown_ids": list(previous.values()),
        # The two choices follow the visible templates and do not count toward the ranking.
        "recommend_again_option": option(1, "recommend_again"),
        "original_option": option(2, "generate_original"),
        "best_recommendation": recommendations[0]["id"] if recommendations else None,
        "request_count": len(recommendations) - preference_count,
        "preference_count": preference_count,
    }
    if context is not None:
        # Carry only this round's actually selectable items. Never save a choice on display.
        result["selection"] = {
            "context": context,
            "shown": [{"id": row["id"], "features": profiles[row["id"]]} for row in recommendations],
        }
    return result


def main(argv=None, *, prog=None, default_database=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--input", type=Path, help="UTF-8 request JSON file (default: stdin)")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--db", type=Path, help="Private preference file for the supplied context")
    source.add_argument("--request-only", action="store_true",
                        help="Rank by the current brief alone and skip all history reads")
    parser.add_argument("--half-life-days", type=float,
                        help="Override the time decay in this round (default: 90 days)")
    parser.add_argument("--neighbor-terms", action="store_true",
                        help="Only list local neighbor terms for optional semantic comparison")
    args = parser.parse_args(argv)
    if args.request_only and args.neighbor_terms:
        parser.error("--neighbor-terms needs private history and cannot use --request-only")
    database = None if args.request_only else (args.db or default_database)
    try:
        payload = (json.loads(args.input.expanduser().read_text(encoding="utf-8-sig"))
                   if args.input else json.load(sys.stdin))
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object with context and request_ranked")
        if args.request_only:
            payload.pop("preference_summary", None)
        if args.half_life_days is not None:
            payload["half_life_days"] = args.half_life_days
        result = compose_recommendations(payload, database=database, terms_only=args.neighbor_terms)
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"{parser.prog}: {error}", file=sys.stderr)
        return 2
    json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    print()
    return 0


if __name__ == "__main__":
    configure_utf8(stdin=True)
    sys.exit(main())

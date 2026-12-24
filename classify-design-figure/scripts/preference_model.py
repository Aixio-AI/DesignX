"""Local context-weighted recommendations from confirmed choices, with no remote calls."""
from collections import defaultdict
from datetime import datetime, timezone
import math
import unicodedata

from preference_features import compare_profiles, contrast_profile
from search_query import explicit_ratio


CONTEXT_WEIGHTS = {
    "type": .20, "scenario": .20, "purpose": .20, "domain": .15, "subject": .15,
    "aspect_ratio": .10, "audience": .05, "language": .05, "page_count": .05, "copy_length": .05,
}
VISUAL_WEIGHTS = {
    "visual_style": .20, "color_palette": .15, "layout": .20, "typography": .15,
    "imagery": .15, "information_density": .10, "text_capacity": .05,
}
NEIGHBORS = 10
PRIOR_WEIGHT = 3.0


def _text(value, limit=160):
    if isinstance(value, str):
        value = " ".join(unicodedata.normalize("NFKC", value).split())
        if 0 < len(value) <= limit and value.isprintable():
            return value
    raise ValueError(f"Expected a nonempty label of at most {limit} characters")


def normalize_context(context):
    """Only store structured design attributes. An omitted constraint carries no weight."""
    if not isinstance(context, dict) or "type" not in context:
        raise ValueError("context needs a template type")
    result = {}
    for key, value in context.items():
        if key == "forced_facets":
            if not isinstance(value, list) or any(
                not isinstance(f, str) or f not in VISUAL_WEIGHTS for f in value
            ):
                raise ValueError("forced_facets must list known visual facets")
            result[key] = sorted(set(value))
        elif key == "page_count":
            if type(value) is not int or not 1 <= value <= 100000:
                raise ValueError("page_count must be a positive integer up to 100000")
            result[key] = value
        elif key == "aspect_ratio":
            result[key] = explicit_ratio(_text(value, 32))
        elif key in CONTEXT_WEIGHTS:
            result[key] = _text(value)
        else:
            raise ValueError(f"Unknown context field {key!r}")
    return result


def _key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def semantic_lookup(matches):
    """Consume optional, field-specific judgments for this run only."""
    if not isinstance(matches, list) or len(matches) > 1024:
        raise ValueError("semantic_matches must be a list of up to 1024 comparisons")
    pairs = {}
    for row in matches:
        if not isinstance(row, dict) or set(row) != {"field", "a", "b", "score"}:
            raise ValueError("Semantic comparisons need field, a, b and score")
        field, score = row["field"], row["score"]
        if not isinstance(field, str) or field not in {**VISUAL_WEIGHTS, **CONTEXT_WEIGHTS}:
            raise ValueError("Unknown semantic comparison field")
        if type(score) not in (int, float) or not 0 <= score <= 1:
            raise ValueError("Semantic similarity must be between 0 and 1")
        a, b = sorted(_key(_text(row[name], 2048)) for name in ("a", "b"))
        if (a == b and score != 1) or pairs.setdefault((field, a, b), score) != score:
            raise ValueError("Conflicting semantic comparisons")

    def lookup(field, a, b):
        a, b = sorted((_key(a), _key(b)))
        return pairs.get((field, a, b))

    return lookup if pairs else None


def _ratio_match(a, b):
    def dimensions(value):
        if ":" in value:
            w, h = map(int, value.split(":"))
            return ("portrait" if w < h else "landscape" if w > h else "square"), w / h
        return value, None

    first, x = dimensions(a)
    second, y = dimensions(b)
    if first != second:
        return 0.0
    return min(x, y) / max(x, y) if x and y else 1.0


def context_similarity(current, past, semantic=None):
    """Normalize over the current brief. Unknown past fields contribute no evidence."""
    if _key(current["type"]) != _key(past["type"]):
        return 0.0
    total = matched = 0.0
    for field, weight in CONTEXT_WEIGHTS.items():
        if field not in current:
            continue
        total += weight
        if field not in past:
            continue
        a, b = current[field], past[field]
        if field == "aspect_ratio":
            similarity = _ratio_match(a, b)
        elif field == "page_count":
            similarity = min(a, b) / max(a, b)
        elif _key(a) == _key(b):
            similarity = 1.0
        else:
            similarity = (semantic(field, a, b) if semantic else None) or 0.0
        matched += weight * similarity
    return matched / total


def recency_weight(recorded_at, now, half_life_days=90):
    """Apply exponential decay to the original UTC confirmation, never to its retries."""
    if type(half_life_days) not in (float, int) or not 0 < half_life_days <= 36500:
        raise ValueError("half_life_days must be positive and at most 36500")
    if recorded_at is None:
        return .5  # Undated legacy history is weaker than a recent observation.
    then = datetime.fromisoformat(recorded_at)
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    elapsed_days = max(0.0, (now - then).total_seconds() / 86400)
    return 2 ** (-elapsed_days / half_life_days)


def nearest_cases(context, cases, semantic=None, *, now=None, half_life_days=90):
    """Use the best K comparative events, with a bounded contribution from other history."""
    now = now or datetime.now(timezone.utc)
    ranked, direct = [], []
    for case in cases:
        if not case["alternatives"] and case.get("position") is not None:
            continue  # A single displayed option gave no comparative evidence.
        similarity = context_similarity(context, case["context"], semantic)
        weight = similarity**2 * recency_weight(case.get("recorded_at"), now, half_life_days)
        if not weight:
            continue
        profile = case.get("displayed_profile")
        if profile is None:
            profile = case["profile"]
        forced = set(context.get("forced_facets", ())) | set(case["context"].get("forced_facets", ()))
        profile = {k: v for k, v in profile.items() if k not in forced}
        if case["alternatives"]:
            profile = {k: v for k, v in profile.items()
                       if any(k in other and other[k] != v for other in case["alternatives"])}
        if profile:
            target = ranked if case["alternatives"] else direct
            target.append((weight, dict(case, profile=profile)))

    ranked.sort(key=lambda pair: -pair[0])
    if ranked:
        cutoff = ranked[min(NEIGHBORS, len(ranked)) - 1][0]
        remaining = NEIGHBORS - sum(w > cutoff for w, _ in ranked)
        share = min(1, remaining / sum(w == cutoff for w, _ in ranked))
        # Split tied neighbors, avoiding ID or storage-order bias. Bound the tail
        # to two equivalent votes so old, weakly related cases cannot swamp the K.
        tail_mass = math.fsum(w for w, _ in ranked[NEIGHBORS:])
        tail_factor = 2 / (8 + tail_mass)
        for weight, case in ranked:
            near = 1.0 if weight > cutoff else share if weight == cutoff else 0.0
            yield weight * (near + (1 - near) * tail_factor), case

    # With no exposure information, even many direct choices count for < half a vote.
    prior_factor = .5 / (1 + math.fsum(w for w, _ in direct))
    for weight, case in sorted(direct, key=lambda pair: -pair[0]):
        yield weight * prior_factor, case


def neighbor_terms(context, cases, semantic=None, *, half_life_days=90):
    """Optional vocabulary for a local semantic review. Omit IDs, positions and raw briefs."""
    from itertools import islice

    terms = {}
    for _, case in islice(nearest_cases(context, cases, semantic, half_life_days=half_life_days), NEIGHBORS):
        for field, value in case["context"].items():
            if field in CONTEXT_WEIGHTS and isinstance(value, str):
                terms.setdefault(field, set()).add(value)
        for profile in [case["profile"], *case["alternatives"]]:
            for facet, detail in profile.items():
                if facet in case["context"].get("forced_facets", ()) or facet in context.get("forced_facets", ()):
                    continue
                terms.setdefault(facet, set()).update(detail.get("tags", []))
                if "description" in detail:
                    terms[facet].add(detail["description"])
    return {field: sorted(labels) for field, labels in terms.items() if labels}


def _observations(candidate, case, semantic):
    """Use relative evidence on comparable alternatives only, with weak legacy support."""
    chosen = case["profile"]
    alternatives = case["alternatives"]
    if not alternatives:
        for facet, similarity in compare_profiles(candidate, chosen, semantic).items():
            yield facet, similarity, 1.0
        return

    differences = {}
    for other in alternatives:
        for facet, delta in contrast_profile(candidate, chosen, other, semantic).items():
            differences.setdefault(facet, []).append(delta)
    for facet, values in differences.items():
        # Missing fields in the rest of the slate lower support, never count as a mismatch.
        yield facet, math.fsum(values) / len(values), len(values) / len(alternatives)


def preference_scores(context, profiles, cases, semantic=None, *, now=None, half_life_days=90):
    """Compute regularized per-facet preference evidence without rewarding missing data."""
    neighbors = list(nearest_cases(context, cases, semantic, now=now, half_life_days=half_life_days))
    evidence, scores = {}, {}
    if not neighbors or not profiles:
        return scores, evidence, 0

    # A shared denominator only includes facets that actually distinguish choices.
    informative = set()
    for identifier, candidate in profiles.items():
        totals, support, counts = defaultdict(float), defaultdict(float), defaultdict(int)
        for weight, case in neighbors:
            for facet, delta, coverage in _observations(candidate, case, semantic):
                if abs(delta) < 1e-12:
                    continue
                totals[facet] += weight * coverage * delta
                support[facet] += weight * coverage
                counts[facet] += 1
                informative.add(facet)
        details = {}
        for facet in sorted(totals):
            if totals[facet] <= 0:
                continue
            # Centered Beta(1.5,1.5) smoothing on fractional evidence (1 + delta)/2.
            # A positive net advantage earns a bonus, not a probability of choosing.
            strength = totals[facet] / (PRIOR_WEIGHT + support[facet])
            details[facet] = {"cases": counts[facet], "support": round(support[facet], 4),
                              "net": round(totals[facet], 4), "strength": strength}
        if details:
            evidence[identifier] = {"facets": details}

    denominator = math.fsum(VISUAL_WEIGHTS[f] for f in informative)
    max_support = 0.0
    for identifier, info in evidence.items():
        details = info["facets"]
        score = math.fsum(VISUAL_WEIGHTS[f] * d["strength"] for f, d in details.items()) / denominator
        if score >= .04:
            scores[identifier] = score
            info["score"] = round(score, 4)
            max_support = max(max_support, *(d["support"] for d in details.values()))
            for detail in details.values():
                detail["strength"] = round(detail["strength"], 4)
    # A single confirmed choice can affect one open slot. Marginal support alone
    # does not unlock another slot when the count crosses an integer by a fraction.
    budget = min(4, max(1, math.floor(max_support + .5))) if scores else 0
    return scores, {i: evidence[i] for i in scores}, budget


def redundancy(candidate, selected, semantic=None):
    """Estimate visual overlap with the fixed choices and any previous personal picks."""
    overlap = 0.0
    for other in selected:
        matches = compare_profiles(candidate, other, semantic)
        # One shared label alone provides little evidence of a duplicate design.
        similarity = sum(VISUAL_WEIGHTS[f] * matches[f] for f in sorted(matches))
        overlap = max(overlap, similarity)
    return overlap

"""Normalize observed visual traits and compare only shared evidence.

For example, a cover title at (0.3, 0.2) and a body title at the same point
are separate observations under layout.points["cover.title"] and ["body.title"].
The caller supplies any semantic label or description scores.
"""

import math
import re
import sys
import unicodedata


FACETS = frozenset({
    "visual_style", "color_palette", "layout", "typography", "imagery",
    "information_density", "text_capacity",
})
_MEASUREMENTS = {"ratios", "sizes", "points", "boxes", "colors"}
_FIELDS = _MEASUREMENTS | {"tags", "description", "order"}
_MAX_LABELS = 32
_MAX_KEYS = 64


def _key(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _text(value, field, *, description=False):
    limit = 2048 if description else 160
    if isinstance(value, str) and len(value) <= limit:
        if description:
            value = value.strip()
        else:
            value = _key(value)
        if value and len(value) <= limit and all(c.isprintable() or c in "\r\n\t" for c in value):
            return value
    raise ValueError(f"{field} must contain 1 to {limit} printable characters")


def _labels(values, field):
    if not isinstance(values, list) or len(values) > _MAX_LABELS:
        raise ValueError(f"{field} must be a list of up to {_MAX_LABELS} labels")
    return [_text(value, f"{field}[{i}]") for i, value in enumerate(values)]


def _number(value, field, *, unit=True):
    maximum = 1 if unit else sys.float_info.max
    if type(value) not in (int, float) or not 0 <= value <= maximum:
        requirement = "between 0 and 1" if unit else "nonnegative"
        raise ValueError(f"{field} must be a finite number {requirement}")
    return value


def _measurement(kind, value, field):
    if kind in {"ratios", "sizes"}:
        return _number(value, field, unit=kind == "ratios")
    if kind == "colors":
        if not isinstance(value, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
            raise ValueError(f"{field} must be a #RRGGBB color")
        return value.upper()
    length = 2 if kind == "points" else 4
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{field} must be a list of {length} normalized coordinates")
    coords = [_number(component, field) for component in value]
    if kind == "boxes":
        x, y, width, height = coords
        if not width or not height or x + width > 1 or y + height > 1:
            raise ValueError(f"{field} must have positive area inside the normalized canvas")
    return coords


def _facets(raw, field):
    if not isinstance(raw, dict) or len(raw) > len(FACETS):
        raise ValueError(f"{field} must be an object keyed by preference facet")
    result = {}
    for name, value in raw.items():
        facet = _text(name, f"{field} facet")
        if facet not in FACETS or facet in result:
            raise ValueError(f"Unknown or duplicate {field} facet {facet!r}")
        result[facet] = value
    return result


def normalize_profile(traits, features):
    """Merge legacy facet labels and optional structured observations into a JSON object."""
    traits = _facets(traits, "traits")
    features = _facets(features, "features")
    profile = {}
    for facet in sorted(traits.keys() | features.keys()):
        raw = features.get(facet, {})
        if not isinstance(raw, dict) or not raw.keys() <= _FIELDS:
            raise ValueError(f"features.{facet} must be an object with supported feature fields")
        detail = {}
        tags = set(_labels(traits.get(facet, []), f"traits.{facet}"))
        tags.update(_labels(raw.get("tags", []), f"{facet}.tags"))
        if len(tags) > _MAX_LABELS:
            raise ValueError(f"{facet} supports at most {_MAX_LABELS} distinct tags")
        if tags:
            detail["tags"] = sorted(tags)
        if "description" in raw:
            detail["description"] = _text(raw["description"], f"{facet}.description", description=True)
        if "order" in raw:
            order = _labels(raw["order"], f"{facet}.order")
            if len(order) != len(set(order)):
                raise ValueError(f"{facet}.order must name each role once")
            if order:
                detail["order"] = order
        for kind in sorted(raw.keys() & _MEASUREMENTS):
            mapping = raw[kind]
            field = f"{facet}.{kind}"
            if not isinstance(mapping, dict) or len(mapping) > _MAX_KEYS:
                raise ValueError(f"{field} must be an object with at most {_MAX_KEYS} entries")
            measurements = {}
            for name, value in mapping.items():
                key = _text(name, f"{field} key")
                if key in measurements:
                    raise ValueError(f"Duplicate key {key!r} in {field}")
                measurements[key] = _measurement(kind, value, f"{field}.{key}")
            if measurements:
                detail[kind] = measurements
        if detail:
            profile[facet] = detail
    return profile


def _semantic(semantic, facet, a, b):
    score = semantic(facet, a, b) if semantic is not None else None
    return None if score is None else _number(score, f"{facet} semantic similarity")


def _tag_overlap(a, b, facet, semantic):
    """Reserve exact matches, then pair strongest unused synonyms first."""
    left, right = set(a), set(b)
    intersection = len(left & right)
    if semantic is not None and intersection < min(len(a), len(b)):
        candidates = []
        unmatched = right - left
        for x in left - right:
            for y in unmatched:
                score = _semantic(semantic, facet, x, y)
                if score:
                    candidates.append((score, min(x, y), max(x, y)))
        # Break ties the same way regardless of the order of the two profiles.
        for score, x, y in sorted(candidates, reverse=True):
            if y in left:
                x, y = y, x
            if x in left and y in right:
                left.remove(x)
                right.remove(y)
                intersection += score
    return intersection


def _box_iou(a, b):
    x, y, w, h = a
    u, v, s, t = b
    width = min(x + w, u + s) - max(x, u)
    height = min(y + h, v + t) - max(y, v)
    if width <= 0 or height <= 0:
        return 0.0
    overlap = min(width * height, w * h, s * t)
    return overlap / (w * h + s * t - overlap) if overlap else 0.0


def _rgb(value):
    return bytes.fromhex(value[1:])


def _similarity(field, a, b, facet, semantic, contrasting):
    if a == b:
        return 1.0
    if field == "tags":
        overlap = _tag_overlap(a, b, facet, semantic)
        # Use soft Jaccard for a pair. During contrast, fix the denominator so
        # an extra tag on the alternative cannot make a shared trait look preferred.
        return overlap / (len(a) if contrasting else len(a) + len(b) - overlap)
    if field == "description":
        if _key(a) == _key(b):
            return 1.0
        # None means unassessed. A supplied zero means a known disagreement.
        return _semantic(semantic, facet, a, b)
    if field == "ratios":
        return 1 - abs(a - b)
    if field == "sizes":
        return min(a, b) / max(a, b)
    if field == "points":
        return 1 - math.dist(a, b) / math.sqrt(2)
    if field == "boxes":
        return _box_iou(a, b)
    if field == "colors":
        return 1 - math.dist(_rgb(a), _rgb(b)) / math.sqrt(3 * 255**2)
    # Compare the relative order of shared named roles.
    positions = {name: i for i, name in enumerate(b)}
    sequence = [positions[name] for name in a]
    agreements = sum(x < y for i, x in enumerate(sequence) for y in sequence[i + 1:])
    return agreements / math.comb(len(sequence), 2)


def _rows(field, values):
    """Align named measurements and ordering roles across two or three profiles."""
    if field in _MEASUREMENTS:
        for key in values[0]:
            if key in values[1] and (len(values) == 2 or key in values[2]):
                yield [mapping[key] for mapping in values]
    elif field == "order":
        roles = set(values[0]).intersection(*values[1:])
        if len(roles) >= 2:
            yield [[role for role in order if role in roles] for order in values]
    else:
        yield values


def _compare(candidate, chosen, alternative, semantic):
    """Give each shared field group one vote, regardless of its number of measurements."""
    result = {}
    for facet, source in candidate.items():
        target = chosen.get(facet, {})
        control = alternative.get(facet, {}) if alternative is not None else None
        groups = []
        for field, observed in source.items():
            if field not in target or (control is not None and field not in control):
                continue
            values = [observed, target[field]]
            if control is not None:
                values.append(control[field])
            scores = []
            for row in _rows(field, values):
                score = _similarity(field, row[0], row[1], facet, semantic, control is not None)
                if score is None:
                    continue
                if control is not None:
                    baseline = _similarity(field, row[0], row[2], facet, semantic, True)
                    if baseline is None:
                        continue
                    score -= baseline
                scores.append(score)
            if scores:
                groups.append(math.fsum(scores) / len(scores))
        if groups:
            result[facet] = math.fsum(groups) / len(groups)
    return result


def compare_profiles(left, right, semantic=None):
    """Return similarity in [0, 1] for each facet with comparable evidence."""
    return _compare(left, right, None, semantic)


def contrast_profile(candidate, chosen, alternative, semantic=None):
    """Return candidate similarity to the choice minus similarity to an alternative.

    Compare only fields and measurement keys shared by all three profiles.
    """
    return _compare(candidate, chosen, alternative, semantic)

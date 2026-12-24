#!/usr/bin/env python3
"""Search a Type→Scenario→Purpose→Domain→Subject→Visual Style→Color Palette tree."""

import argparse
import hashlib
import heapq
import json
import re
import sqlite3
import sys
import unicodedata
from functools import partial
from pathlib import Path

from archive_template import HIERARCHY, find_or_add, iter_skill_paths
from catalog_index import INDEX_FIELDS, INDEX_LABEL_LISTS, INDEX_ROW_LIMIT, INDEX_SCHEMA
from image_geometry import ORIENTATION_ZH
from library_paths import (checked_child, configure_utf8, has_render_files, metadata_files,
                           sqlite_read_uri, template_directory, template_key)
from search_query import TYPE_HINTS, expanded_terms, explicit_ratio, split_query

RECOMMENDATION_TARGET = 10


def norm(value):
    value = unicodedata.normalize("NFKC", str(value)).casefold().replace("_", " ").strip()
    if value.isascii():
        return re.sub(r"[^\w]+", " ", value).strip()
    # Python's \w splits words at vowel signs and other combining marks in
    # scripts such as Devanagari and Thai. Keep those marks with their base.
    result = []
    for char in value:
        if char.isalnum():
            result.append(char)
        elif result and result[-1] != " ":
            result.append(char if unicodedata.category(char).startswith("M") else " ")
    return "".join(result).rstrip()


def tokens(value):
    if isinstance(value, str):
        return set(norm(value).split())
    if isinstance(value, list):
        result = set()
        for item in value:
            result |= tokens(item)
        return result
    if isinstance(value, dict):
        result = set()
        for item in value.values():
            result |= tokens(item)
        return result
    return set()


def query_phrases(query, text, variants, meta, *, adaptive=False):
    """Prepare independent token sets once. Only the primary query sets filters."""
    if not variants:
        expanded = expanded_terms(text, meta)
        if adaptive and expanded != text:
            # An offline translation is an alternative spelling. A template
            # need not repeat both the Chinese and English words for full credit.
            original = frozenset(tokens(text))
            translated = frozenset(tokens(expanded[len(text):]) | {w for w in original if w.isascii()})
            return {words: query for words in (original, translated) if words}
        words = tokens(expanded)
        return {frozenset(words): query} if words else {}

    # The agent supplies the meaning. Keep the original spelling searchable even
    # when a catalog alias maps it to a different label or another language.
    aliases = {}
    for group in meta.get("aliases", {}).values():
        if isinstance(group, dict):
            for key, target in group.items():
                if isinstance(target, str):
                    aliases.setdefault(norm(key), []).append(target)
    phrases = {}
    for label in [query, *variants]:
        topic = text if label == query else split_query(label, explicit=True)[0]
        for form in [topic, *aliases.get(norm(topic), [])]:
            words = frozenset(tokens(form))
            if words:
                phrases.setdefault(words, label)
    return phrases


def score_phrases(phrases, fields, *, report_query):
    """Use one phrase's evidence per template, never sum synonyms or languages."""
    if not phrases:
        return {"score": 0, "matched": {}} if not report_query else None
    best = None
    best_rank = (0, 0)
    for words, label in phrases.items():
        score = 0
        matched = {}
        found = set()
        for name, values, weight in fields:
            overlap = words & values
            if overlap:
                score += weight * len(overlap)
                matched[name] = sorted(overlap)
                found.update(overlap)
        # A common word repeated across fields (e.g. "festival") should not
        # outrank a document that covers both "coffee" and "festival".
        rank = (len(found) / len(words), score)
        if rank > best_rank:
            best_rank = rank
            best = {"score": score, "matched": matched}
            if report_query:
                best.update(matched_query=label, query_coverage=rank[0])
    return best


def ratio_distance(target, ratios):
    """Compare reference frames symmetrically, without rotating or stretching."""
    if not re.fullmatch(r"[1-9]\d{0,8}:[1-9]\d{0,8}", target):
        return None
    width, height = map(int, target.split(":"))
    closest = None
    for ratio in ratios:
        if not re.fullmatch(r"[1-9]\d{0,8}:[1-9]\d{0,8}", ratio):
            continue
        w, h = map(int, ratio.split(":"))
        if (width - height) * (w - h) <= 0:
            continue
        a, b = w * height, h * width
        distance = max(a, b) / min(a, b)
        # 4:5 can borrow a 3:4 or 9:16 layout, but not a very narrow banner.
        if distance <= 1.5 and (closest is None or distance < closest):
            closest = distance
    return closest


def topic_match(hit):
    """Require a majority of the phrase in the subject or content tags.

    An incidental word in prose should not turn "soda bread" into a complete
    match for "lemon soda". A domain label alone is also insufficient.
    """
    if not hit or hit["query_coverage"] != 1:
        return False
    fields = hit["matched"]
    topical = set(fields.get("subject", ())).union(fields.get("content_keywords", ()))
    return 2 * len(topical) > len(set().union(*fields.values()))


def candidate_evidence(phrases, broader, facets, *, variants, adaptive, relaxed, distance):
    """Score the primary topic and ordered alternatives against one set of fields."""
    fields = [(name, tokens(value), weight) for name, (value, weight) in facets.items()] if phrases else []
    primary = score_phrases(phrases, fields, report_query=bool(variants or (adaptive and phrases)))
    if not adaptive:
        return primary

    # Try another frame for the same topic before switching to a broader topic.
    evidence = primary
    topic = 0
    if phrases and not topic_match(primary):
        for i, group in enumerate(broader, 1):
            hit = score_phrases(group, fields, report_query=True)
            if topic_match(hit):
                evidence = hit
                topic = i
                relaxed.append("query")
                break
        else:
            if not primary:
                return None
            if "subject" in primary["matched"] and 0.5 <= primary["query_coverage"] < 1:
                topic = len(broader) + 1
            elif relaxed or primary["matched"].keys() == {"domain"}:
                return None
            else:
                # Original unexpanded searches can also target a style or a layout.
                topic = len(broader) + 2
    if relaxed:
        evidence["relaxed_filters"] = relaxed
    frame = 0 if not distance else (1 if distance <= 1.2 else 2)
    tags_only = "subject" not in evidence["matched"]
    evidence["_stage"] = (topic, bool(relaxed), tags_only, frame, len(relaxed))
    evidence["_distance"] = distance
    return evidence


def canonical(meta, facet, value):
    if value is None:
        return None
    for candidate in meta.get("vocabulary", {}).get(facet, []):
        if norm(candidate) == norm(value):
            return candidate
    for alias, target in meta.get("aliases", {}).get(facet, {}).items():
        if norm(alias) == norm(value):
            return target
    if facet == "type":
        return TYPE_HINTS.get(value.strip(), value)
    return value


def canonical_many(meta, facet, values):
    return [canonical(meta, facet, value) for value in (values or [])]


def matches_any(actual, requested):
    if not requested:
        return True
    if not isinstance(actual, list):
        return False
    actual_norm = {norm(value) for value in actual if isinstance(value, str)}
    return any(norm(value) in actual_norm for value in requested)


def root_types(catalog, requested):
    for label, children in catalog.items():
        if label == "_meta":
            continue
        if requested is None or norm(label) == norm(requested):
            if isinstance(children, list):
                yield label, children


def named_children(array, requested):
    if not isinstance(array, list):
        return
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            continue
        label, children = next(iter(item.items()))
        if requested is None or norm(label) == norm(requested):
            if isinstance(children, list):
                yield label, children


def subject_children(array, requested):
    if not isinstance(array, list):
        return
    requested_norm = norm(requested) if requested is not None else None
    requested_text = unicodedata.normalize("NFKC", str(requested)).casefold().strip() if requested is not None else None
    for item in array:
        if not isinstance(item, dict) or len(item) != 1:
            continue
        label, children = next(iter(item.items()))
        label_norm = norm(label)
        label_text = unicodedata.normalize("NFKC", str(label)).casefold().strip()
        is_refined_child = requested_text is not None and label_text.startswith(requested_text + " —")
        if requested_norm is None or label_norm == requested_norm or is_refined_child:
            if isinstance(children, list):
                yield label, children


def subject_matches(label, requested, subject_path):
    """Match an exact Subject, a conventional child, or a declared family."""
    if requested is None:
        return True
    requested_text = unicodedata.normalize("NFKC", str(requested)).casefold().strip()
    label_text = unicodedata.normalize("NFKC", str(label)).casefold().strip()
    if norm(label) == norm(requested) or label_text.startswith(requested_text + " —"):
        return True
    return isinstance(subject_path, list) and any(
        isinstance(parent, str) and norm(parent) == norm(requested)
        for parent in subject_path
    )


def open_search_index(catalog_path, catalog_sha256, *, catalog=None, warnings=None):
    connection = None
    problem = "The search index is unreadable or uses an unsupported schema."
    try:
        path = checked_child(catalog_path.parent, "search-index.sqlite3")
        if not path.is_file():
            return None
        connection = sqlite3.connect(sqlite_read_uri(path, immutable=True), uri=True)
        connection.execute("PRAGMA trusted_schema = OFF")
        connection.execute("PRAGMA cache_size = -1024")
        if hasattr(connection, "setlimit"):
            connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, INDEX_ROW_LIMIT)
        header = dict(connection.execute(
            "SELECT key, value FROM header WHERE key IN ('schema_version', 'catalog_sha256')"
        ))
        if header.get("schema_version") == INDEX_SCHEMA:
            if header.get("catalog_sha256") != catalog_sha256:
                problem = "The search index is stale (catalog hash mismatch)."
                raise ValueError(problem)
            connection.execute("SELECT path, document FROM templates LIMIT 0")
            if catalog is not None:
                expected = {path for key, tree in catalog.items() if key != "_meta"
                            for path in iter_skill_paths(tree)}
                for (path,) in connection.execute("SELECT path FROM templates"):
                    if path not in expected:
                        problem = "The search index contains unexpected or duplicate paths."
                        raise ValueError(problem)
                    expected.remove(path)
                if expected:
                    problem = f"The search index is missing {len(expected)} catalog paths."
                    raise ValueError(problem)
            return connection
    except (OSError, sqlite3.Error, ValueError):
        pass
    if connection is not None:
        connection.close()
    if warnings is not None:
        warnings.append(problem + " Using catalog labels and local metadata only. Results may be incomplete. "
                        "Reconcile catalog.json and search-index.sqlite3 before relying on full-library results.")
    return None


def indexed_metadata(index, skill_path):
    if index is None:
        return None
    try:
        row = index.execute(
            "SELECT document FROM templates WHERE path = ? AND length(CAST(document AS BLOB)) <= ?",
            (skill_path, INDEX_ROW_LIMIT),
        ).fetchone()
        if row is None or not isinstance(row[0], str):
            return None
        metadata = json.loads(row[0])
    except (sqlite3.Error, ValueError, RecursionError):
        return None
    return metadata if valid_search_metadata(metadata) else None


def valid_search_metadata(metadata):
    if not isinstance(metadata, dict) or not metadata.keys() & INDEX_FIELDS:
        return False
    for field in INDEX_LABEL_LISTS:
        labels = metadata.get(field, [])
        if not isinstance(labels, list) or any(not isinstance(label, str) for label in labels):
            return False
    geometry = metadata.get("image_geometry", [])
    return isinstance(geometry, list) and all(
        isinstance(image, dict) and isinstance(image.get("orientation"), str)
        for image in geometry
    )


def read_metadata(library, skill_path, index, *, warnings=None):
    try:
        folder = template_directory(library, skill_path)
        path = checked_child(folder, "metadata.json")
        checked_child(folder, "SKILL.en.md")
        checked_child(folder, "assets")
    except (OSError, ValueError):
        return None
    indexed = indexed_metadata(index, skill_path)
    if indexed is not None:
        return indexed
    if path.is_file():
        try:
            metadata = json.loads(path.read_text(encoding="utf-8-sig"))
            if valid_search_metadata(metadata):
                return metadata
        except (OSError, ValueError, RecursionError):
            pass
    if warnings is not None and not warnings:
        warnings.append("Search results may be incomplete. Some catalog entries have no usable index row "
                        "or local metadata. Only their catalog labels are searchable. "
                        "Check that search-index.sqlite3 matches catalog.json.")
    return {}


def read_available_metadata(library, skill_path):
    try:
        folder = template_directory(library, skill_path)
        record = checked_child(folder, "metadata.json")
        skill = checked_child(folder, "SKILL.en.md")
        if not all(path.is_file() for path in (record, skill)):
            return None
        metadata = json.loads(record.read_text(encoding="utf-8-sig"))
        if (not valid_search_metadata(metadata) or metadata.get("id") != folder.name
                or not skill.stat().st_size or not has_render_files(folder, metadata)):
            return None
        refs = metadata.get("reference_assets")
        asset_root = checked_child(folder, "assets")
        if not isinstance(refs, list) or not refs:
            return None
        for name in refs:
            if not checked_child(asset_root, name).is_file():
                return None
        return metadata
    except (OSError, ValueError, RuntimeError):
        return None


def local_template_catalog(library):
    # Use catalog vocabulary when available. Local folders determine membership.
    try:
        meta = json.loads(checked_child(library, "catalog.json").read_text(encoding="utf-8-sig"))["_meta"]
    except (OSError, ValueError, KeyError, TypeError):
        meta = {}
    catalog = {"_meta": meta if isinstance(meta, dict) else {}}
    documents = {}
    for metadata_file in metadata_files(library, skip_invalid=True):
        skill_path = metadata_file.parent.relative_to(library).as_posix()
        metadata = read_available_metadata(library, skill_path)
        if metadata is None:
            continue
        labels = [metadata.get(key) for key in HIERARCHY]
        if not all(isinstance(label, str) and label.strip() for label in labels):
            continue
        styles = metadata.get("visual_styles")
        palettes = metadata.get("color_palettes")
        if not styles or not palettes:
            continue
        labels += [styles[0], palettes[0]]
        children = catalog.setdefault(labels[0], [])
        for label in labels[1:]:
            children = find_or_add(children, label)
        children.append(skill_path)
        documents[skill_path] = metadata
    return catalog, documents


def iter_matches(args, catalog, get_metadata):
    meta = catalog.get("_meta", {})
    filters = {
        "type": args.type if args.type in catalog else canonical(meta, "type", args.type),
        "scenario": canonical(meta, "scenario", args.scenario),
        "purpose": canonical(meta, "purpose", args.purpose),
        "domain": canonical(meta, "domain", args.domain),
        "subject": canonical(meta, "subject", args.subject),
        "visual_style": canonical_many(meta, "visual_style", args.visual_style),
        "color_palette": canonical_many(meta, "color_palette", args.color_palette),
    }
    ratio_filters = [explicit_ratio(v) for v in args.aspect_ratio]
    text, query_ratios = split_query(args.query, ratio_filters)
    if not text.isascii():
        # Recognize a Chinese format word in an unsegmented brief such as 咖啡节海报.
        for label in sorted(TYPE_HINTS, key=len, reverse=True):
            if label not in text:
                continue
            kind = label if label in catalog else canonical(meta, "type", label)
            if kind in catalog and (not filters["type"] or norm(kind) == norm(filters["type"])):
                filters["type"] = kind
                text = text.replace(label, " ")
                break
        orientations = [key for key, label in ORIENTATION_ZH.items() if label in text]
        if len(orientations) == 1:
            text = text.replace(ORIENTATION_ZH[orientations[0]], " ")
            if not ratio_filters and not query_ratios:
                ratio_filters = orientations
    allow_expansion = getattr(args, "adaptive", False)
    phrases = query_phrases(args.query, text, args.variant, meta, adaptive=allow_expansion)
    broader = [query_phrases(label, split_query(label, explicit=True)[0], [], meta, adaptive=True)
               for label in getattr(args, "broader", [])]
    targets = ratio_filters or query_ratios
    adaptive = (allow_expansion and bool(phrases or filters["subject"])
                and bool(broader or targets or filters["scenario"] or filters["purpose"]
                         or filters["visual_style"] or filters["color_palette"]))
    # Retain Type, Domain and Subject constraints on every pass. Broaden
    # contextual labels only when there is a topic to anchor the results.
    scenario_filter = None if adaptive else filters["scenario"]
    purpose_filter = None if adaptive else filters["purpose"]
    for type_name, scenarios in root_types(catalog, filters["type"]):
        for scenario, purposes in named_children(scenarios, scenario_filter):
            for purpose, domains in named_children(purposes, purpose_filter):
                context = [key for key, value in (("scenario", scenario), ("purpose", purpose))
                           if filters[key] and norm(value) != norm(filters[key])]
                for domain, visual_style_nodes in named_children(domains, filters["domain"]):
                    # A semantically refined child need not repeat the parent
                    # label. Read its metadata before evaluating Subject.
                    for subject, visual_style_nodes in subject_children(visual_style_nodes, None):
                      for primary_visual_style, color_palette_nodes in named_children(visual_style_nodes, None):
                        for primary_color_palette, skill_paths in named_children(color_palette_nodes, None):
                            for skill_path in skill_paths:
                                if not isinstance(skill_path, str):
                                    continue
                                metadata = get_metadata(skill_path)
                                if metadata is None:
                                    continue
                                if not subject_matches(subject, filters["subject"], metadata.get("subject_path", [])):
                                    continue
                                visual_styles = metadata.get("visual_styles", [primary_visual_style])
                                color_palettes = metadata.get("color_palettes", [primary_color_palette])
                                relaxed = context.copy()
                                if not matches_any(visual_styles, filters["visual_style"]):
                                    relaxed.append("visual_style")
                                if not matches_any(color_palettes, filters["color_palette"]):
                                    relaxed.append("color_palette")
                                if relaxed and not adaptive:
                                    continue
                                ratio_values = set(metadata.get("aspect_ratios", [])) | set(metadata.get("aspect_ratio_keywords", []))
                                distance = 0
                                if ((ratio_filters and not any(v in ratio_values for v in ratio_filters))
                                        or not all(v in ratio_values for v in query_ratios)):
                                    if not adaptive or len(targets) != 1:
                                        continue
                                    distance = ratio_distance(targets[0], metadata.get("aspect_ratios", []))
                                    if distance is None:
                                        continue
                                    relaxed.append("aspect_ratio")
                                facets = {
                                    "purpose": (purpose, 5),
                                    "structure": (metadata.get("structure"), 4),
                                    "aspect_ratio_keywords": (metadata.get("aspect_ratio_keywords", []) + [ORIENTATION_ZH.get(g["orientation"], "") for g in metadata.get("image_geometry", [])], 4),
                                    "content_keywords": (metadata.get("content_keywords"), 4),
                                    "domain": (domain, 3),
                                    "subject": (subject, 5),
                                    "visual_styles": (visual_styles, 3),
                                    "color_palettes": (color_palettes, 3),
                                    "style": (metadata.get("style"), 2),
                                    "content": (metadata.get("content"), 1),
                                }
                                evidence = candidate_evidence(phrases, broader, facets, variants=args.variant,
                                                              adaptive=adaptive, relaxed=relaxed, distance=distance)
                                if evidence is None:
                                    continue
                                if distance:
                                    evidence["requested_aspect_ratio"] = targets[0]
                                pages = metadata.get("image_geometry") or metadata.get("reference_assets")
                                yield {
                                    "type": type_name,
                                    "scenario": scenario,
                                    "purpose": purpose,
                                    "domain": domain,
                                    "subject": subject,
                                    "visual_style": primary_visual_style,
                                    "color_palette": primary_color_palette,
                                    "visual_styles": visual_styles,
                                    "color_palettes": color_palettes,
                                    "skill_path": skill_path,
                                    "pages": len(pages) if isinstance(pages, list) and pages else None,
                                    "aspect_ratios": metadata.get("aspect_ratios", []),
                                    **evidence,
                                }


def ranked_matches(matches, limit, excluded):
    """Keep the best match for each ID even in older catalogs with multiple paths."""
    if limit <= 0:
        return []

    def rank(row):
        return (row.get("_stage", ()), -row.get("query_coverage", 0), row.get("_distance", 0),
                -row["score"], row["skill_path"])

    best = {}
    for row in matches:
        item = template_key(row["skill_path"])
        if item in excluded or (item in best and rank(best[item]) <= rank(row)):
            continue
        best[item] = row
        # Keep memory bounded on broad queries. A later, better path can re-enter.
        if len(best) >= 2 * limit:
            top = heapq.nsmallest(limit, best.values(), key=rank)
            best = {template_key(match["skill_path"]): match for match in top}
    ranked = heapq.nsmallest(limit, best.values(), key=rank)
    # Count only distinct unseen templates. Return the whole qualifying stage
    # for preview review, never worse stages just to reach the search limit.
    target = min(limit, RECOMMENDATION_TARGET)
    if len(ranked) >= target and "_stage" in ranked[target - 1]:
        last_stage = ranked[target - 1]["_stage"]
        ranked = [row for row in ranked if row["_stage"] <= last_stage]
    for row in ranked:
        row.pop("_stage", None)
        row.pop("_distance", None)
    return ranked


def parse_ratio(value):
    try:
        return explicit_ratio(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid aspect ratio {value!r}. Use positive width:height, portrait, landscape, square "
            "or mixed_aspect_ratios.") from None


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--catalog", help="Search this catalog and its matching index")
    source.add_argument("--library", help="Search complete local templates under this library's items directory")
    parser.add_argument("--local-only", action="store_true", help="With --catalog, include only complete local templates")
    parser.add_argument("--no-previews", action="store_true", help="Rank matches without caching page previews")
    parser.add_argument("--query", default="", help="Primary topic, usually in English")
    parser.add_argument("--variant", action="append", default=[], metavar="PHRASE",
                        help="Original topic or close equivalent. Repeat up to five times. Filters are shared.")
    parser.add_argument("--adaptive", action="store_true",
                        help="If short of 10 distinct candidates, allow related labels and nearby reference ratios.")
    parser.add_argument("--broader", action="append", default=[], metavar="PHRASE",
                        help="Ordered fallback topic for --adaptive. Repeat up to three times.")
    parser.add_argument("--type")
    parser.add_argument("--scenario")
    parser.add_argument("--purpose")
    parser.add_argument("--domain")
    parser.add_argument("--subject")
    parser.add_argument("--visual-style", action="append", default=[])
    parser.add_argument("--color-palette", action="append", default=[])
    parser.add_argument("--aspect-ratio", type=parse_ratio, action="append", default=[],
                        help="Positive width:height or orientation. Repeat for OR. Overrides ratios in the query.")
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--exclude", action="append", default=[], metavar="ID",
                        help="Skip a displayed template ID or catalog path before ranking. Repeat as needed.")
    parser.add_argument("--exclude-stdin", action="store_true", help="Read an additional JSON list of exclusions from stdin")
    args = parser.parse_args()
    if args.variant and not args.query.strip():
        parser.error("--variant requires a primary --query")
    if len(args.variant) > 5 or any(not v.strip() or len(v) > 1024 for v in args.variant):
        parser.error("Supply up to 5 nonblank --variant phrases of at most 1024 characters each.")
    if args.broader and (not args.adaptive or not args.query.strip() or len(args.broader) > 3
                         or any(not v.strip() or len(v) > 1024 for v in args.broader)):
        parser.error("Use --adaptive and --query with up to 3 nonblank --broader topics of at most 1024 characters each.")
    if args.exclude_stdin:
        ids = json.load(sys.stdin)
        if not isinstance(ids, list):
            parser.error("Expected a JSON list of template IDs")
        args.exclude.extend(ids)
    excluded = {template_key(identifier) for identifier in args.exclude}

    index = None
    warnings = []
    if args.library:
        library = Path(args.library).expanduser().resolve()
        catalog, documents = local_template_catalog(library)
        get_metadata = documents.get
    else:
        catalog_path = Path(args.catalog).expanduser().resolve()
        catalog_bytes = catalog_path.read_bytes()
        catalog = json.loads(catalog_bytes.decode("utf-8-sig"))
        if catalog.get("_meta", {}).get("schema_version") != "5.0":
            raise SystemExit("ERROR: catalog must use seven-facet schema_version 5.0")
        library = catalog_path.parent
        if args.local_only:
            get_metadata = partial(read_available_metadata, library)
        else:
            index = open_search_index(catalog_path, hashlib.sha256(catalog_bytes).hexdigest(),
                                      catalog=catalog, warnings=warnings)
            get_metadata = partial(read_metadata, library, index=index, warnings=warnings)
    try:
        results = ranked_matches(iter_matches(args, catalog, get_metadata), args.limit, excluded)
    finally:
        if index is not None:
            index.close()
    if results and not args.no_previews:
        from search_previews import attach_previews
        attach_previews(library, catalog["_meta"], results, local_only=bool(args.library or args.local_only))
    response = {"results": results}
    if args.adaptive:
        added = sum(bool(row.get("relaxed_filters")) for row in results)
        if added:
            response["expansion"] = {"target": min(args.limit, RECOMMENDATION_TARGET), "relaxed_count": added}
    if warnings:
        response["warnings"] = warnings
        for warning in warnings:
            print("WARNING:", warning, file=sys.stderr)
    print(json.dumps(response, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    configure_utf8()
    main()

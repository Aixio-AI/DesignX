---
name: classify-design-figure
description: Search the selected DesignX catalog across relevant branches at every level and rank templates by fit. Recommend 10 distinct templates by default, followed by fresh or original options. Add, import, or archive images, multipage sets and prepared templates locally with dx add. Route removal by ID to the remove-template Skill.
---

# Classify, Archive, and Select Design Templates

For every reply, use the user's requested reply language or their current [conversation language](../skills/designx/SKILL.md#conversation-language). Localize recommendation labels, reasons and selection questions. Keep template names, IDs, paths and stored taxonomy values intact.

When the user asks to **add a template**, save a design for reuse or import a reference into their library, follow [Prepare input](#prepare-input) and [Archive and maintain](#archive-and-maintain). The agent prepares the files and runs `dx add`. The user can supply just the reference and their intent. Skip recommendations and image generation for an archive-only request. For several independent designs, use [Add multiple templates](#add-multiple-templates).

For a request to remove a template by ID, follow [Remove a local template](remove-template/SKILL.md) directly. Skip the search, recommendation and generation steps.

If the user explicitly declines templates, search the catalog and [generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief). If the user only declines subject reference images, keep the template choice and describe the [named subjects](../imagegen/SKILL.md#named-subjects) in words.

## Host capabilities

Follow [the host capability rules](../skills/designx/SKILL.md#host-capabilities) with any model or framework. In a process API, set the working directory to this Skill folder, use the checkout's Python 3.11+ interpreter and pass each argument separately. In command examples, replace quoted names such as `"CATALOG"` with actual paths or values. Keep native paths for local files and use forward slashes inside Dataset paths. The search and ranking scripts use Python's standard library. Install Pillow for image inspection and archiving.

- With a read-only bridge, use `designx_search` and `designx_template` for the local files it exposes. Describe the actual search scope and ask for a confirmed choice using ordinary text if the host has no choice widget.
- With only text or metadata, rank the supplied candidates provisionally. Identify which layout details remain unverified. Use a host with vision to inspect references before claiming visual review or archiving a visually verified template. When web access is unavailable, use supplied sources and distinguish unverified claims.
- If the host lacks private storage, skip preference reads and writes and use the current brief. If rendering remains unavailable after [provider selection](../imagegen/SKILL.md#choose-the-image-provider) and any permitted fallback, provide a usable generation prompt. Never report an unperformed search, inspection, write or render as complete.

## Dataset platform

Follow the [platform selection rules](../skills/designx/SKILL.md#choose-the-dataset-platform) for retrieval, archiving and publication. Use the same command tree for the whole request. For ModelScope use [MS clone](../DX-ms-command/commands/clone/SKILL.md), [MS synchronization](../DX-ms-command/SyncLocalFromOfficial/SKILL.md), [MS file formats](../DX-ms-command/designx-dataset-release/references/file-formats.md) and the [MS asset protocol](../DX-ms-command/designx-dataset-release/references/protocol.md#template-access). In the examples below substitute `DX-ms-command` for `DX-hf-command` and `.designx-cache/modelscope/<full-commit>/` for `.designx-cache/<full-commit>/` when working with ModelScope. Resolve the selected workspace's catalog and per-template origin before staging any files. Keep the platform and its full commit together.

## Search scope and local reuse

**Always search the complete selected catalog and rank candidates by fit, regardless of download status. Local-first applies only to retrieving files.** A suitable downloaded template does not end the search. Reuse verified local files for each candidate. Fetch only the missing files needed to assess or use that candidate.

For recommendations, [follow the relevant catalog branches](#search-across-catalog-branches) before limiting template results. Keep the branch choices and unused alternatives for this brief only.

## Recommendation choices

**Default to 10 distinct templates in every recommendation round, including “show more”.** Honor a smaller count requested by the user. Otherwise, if 10 suitable templates are available, show all 10. Do not stop at 3 or 4 favorites or shorten the list for brevity.

**Check the count before sending.** Count distinct, previously unseen templates for this brief. Exclude the two actions. If the list is short, [broaden the search and review more candidates](#recommend-ranked-templates) before presenting it. If fewer suitable templates remain, state how many you reviewed and what limited the selection. Never pad the list with duplicates or poor matches.

**Show every preview page under its own numbered recommendation.** Keep the final recommendations in ranked order, show each template's actual pages separately in their original order, and place its reason directly below the last page. Mark one best recommendation as a proposal.

**Always append both actions after the N displayed templates**, in the numbered list and the choice widget itself, including subsequent rounds. Use the [localized labels](references/recommendation-labels.json) for the user's conversation language. Translate the examples below when a matching translation is unavailable.

| Number | English example | Composer field | Action |
| --- | --- | --- | --- |
| N + 1 | None of these templates fit. Show more templates | `recommend_again_option` | [Show a fresh batch](#recommend-again) without generating. |
| N + 2 | None of these templates fit. Create an original | `original_option` | [Generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief) without another selection prompt. |

Resolve the current round's number, label or equivalent user wording before looking up a template. With 10 templates, option 11 shows more templates and option 12 creates an original. Neither counts toward ranking, preview numbering, the 60/40 split or preference history. Negative feedback alone selects neither action.

Pass the conversation's language tag as `language` in the composer input. Use each returned `label` in the numbered list and matching button. If a translation is missing, write it in the user's language. Keep action codes internal.

**Keep the first six recommendations independent of personal history.** Lock up to 6 options based solely on the current brief before reading preference history. Fill up to 4 remaining slots with distinct options that fit the brief and confirmed history, and explain the evidence for each. Use the current-brief ranking for any remaining slots and report the actual split.

An explicit selection identifies one template, such as “use option 3,” “use your top recommendation” after the list is displayed, or a specific Template Skill ID or path supplied by the user. A request to generate, an instruction to use DesignX, or a request to recommend the best template does not select one. Require a selection only to use a template or record a choice. When the user has already explicitly named the exact template to use, continue with that template without a new recommendation round.

### Show previews in chat

1. Match each ID or catalog path in the final `recommendations` to its own ordered `previews`. Compare the preview count and page sequence with the pinned catalog or verified template metadata. If a page is missing or only a cover is available, [retrieve the complete template](#retrieve) and recover its ordered previews. If recovery fails, use the next suitable fully previewable candidate and disclose the shortfall. Keep any metadata-only suggestions out of the selectable list and label them provisional.
2. **Keep each template and its reason together.** Show the option number, name, and ID, then embed every actual preview as its own image with a page label such as `Page 2 of 9`, then give the reason directly below the last image. Apply this to every option in every round. Preserve the source page order, including the cover, all interior pages, and the closing page where present. A multi-page template is incomplete if even one page is omitted. Do not use a representative page, collage, comparison sheet, or a link in place of the page sequence.
3. Use the client's inline image feature or Markdown with accessible image paths. If inline images are unavailable, attach the pages individually to their own entry when possible. If a message limit requires splitting the round, continue in consecutive messages with stable numbers and page order. If the client cannot show or attach all pages for an option, explain the limitation and omit the incomplete option from the selection.
4. Before sending the choice widget or starting generation, verify that every selectable option has its complete page sequence and that its preview images, reason, and option number match the same template. Append the two action choices after the last reason and wait for an explicit choice.

Example layout for two recommendations. Replace the sample paths with real image paths and localize the text.

```markdown
**1. Riverside Market · tpl-001**

![Riverside Market](/path/to/riverside/001.webp)

The open sky leaves room for the long festival headline.

**2. Coffee Club · tpl-002**

![Coffee Club — Page 1 of 3](/path/to/coffee/001.webp)

![Coffee Club — Page 2 of 3](/path/to/coffee/002.webp)

![Coffee Club — Page 3 of 3](/path/to/coffee/003.webp)

The cover introduces the event, the second page holds the programme, and the closing page gives visitors a clear call to action.
```

## Recommend again

Keep a cumulative `shown_ids` list for the current brief only. Include every template actually displayed in every prior round, including personalized picks. The composer returns the updated list. If fewer templates were displayed, retain only previously shown IDs and those actually presented. Start fresh for a new brief.

1. Keep the original requirements and incorporate any new feedback. Reassess which branches fit. Explore [unused relevant branches](#when-candidates-run-short) first, then check previously searched branches for unseen templates. Exclude cumulative `shown_ids` from every search **before the result limit**. Pass `shown_ids` to `designx_search`, repeat `--exclude ID` for `dx search` or `search_catalog.py`, or pipe the JSON array to `search_catalog.py --exclude-stdin`. IDs and catalog paths are equivalent.
2. Build a new comparison batch from unseen candidates. Prefer clearly different compositions and styles within the brief. Inspect previews to avoid near-duplicate variants. Pass the cumulative `shown_ids` into `dx recommend` before allocating preference slots. Never shuffle old options back in or log the action as a selection.
3. Apply the [same count check](#recommendation-choices) to the new round. Show only fresh matches. Renumber from 1, [pair each preview with its own reason](#show-previews-in-chat) and append both [choices](#recommendation-choices). If no suitable unseen templates remain, say so and offer to adjust the brief or create an original. Do not repeat the old batch, loop automatically, generate or spend credits.

## Catalog structure

Use the seven-level catalog schema:

`Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette → Skill paths`

Keep Domain broad and stable; put the concrete product, object, holiday, research topic, or other retrieval detail in Subject. Keep every final Color Palette leaf at 10 paths or fewer.

## Paths

**Keep DesignX data in the checkout that owns this Skill.** Locate the original `classify-design-figure/SKILL.md` in the selected checkout and derive `DESIGNX_ROOT` from the parent of its `classify-design-figure/` directory, on the host where the checkout resides. Use the paths below for the checkout's cache, default archive, and preference reads and writes. Use an explicitly designated author library as the destination for a local addition. A different DesignX checkout establishes a different root. A copied Skill, alternate source catalog, or inherited environment variable leaves the root and those destinations fixed.

- Default library records: `$DESIGNX_ROOT/catalog.json`, `$DESIGNX_ROOT/search-index.sqlite3`, and `$DESIGNX_ROOT/operations.json`. Reuse these records when present. Initialize missing records at the checkout root through [Retrieve](#retrieve).
- Template Skills: resolve default catalog paths under `$DESIGNX_ROOT/items/`. Stage missing ZIPs in `$DESIGNX_ROOT/.designx-cache/<full-commit>/bundles/`. Earlier revision caches can supply verified files for reuse.
- Archive and maintenance library: default to `DESIGNX_ROOT`. For a local addition, set `library` to the explicitly designated author library or this default. Its root owns the catalog, local templates, and any active index and operation log. A new author library can start from the [source and catalog rules](../DX-hf-command/designx-dataset-release/references/protocol.md#source-and-catalog).
- Use `rewrite-reverse-image-prompt/SKILL.md` to create a new template's `SKILL.en.md`.
- Preference Skill: `summarize-design-preferences/`. Refer to its absolute path as `PREFERENCE_SKILL_DIR`.
- Preference database: default to `$DESIGNX_ROOT/.designx-state/preferences.sqlite3`. Honor a private per-user `DESIGNX_PREFERENCE_DB` or explicit `--db` override for both recommendation and recording. Keep this file out of Git commits and dataset releases.
- Image generation workflow: [imagegen/SKILL.md](../imagegen/SKILL.md).

Another environment may temporarily stage DesignX files for transfer. Install and verify the library records at the checkout root before starting retrieval. Use the checkout on its own host whenever available.

Resolve these references from this Skill directory:

- Schema and examples: [references/archive-schema.md](references/archive-schema.md)
- Taxonomy rules: [references/taxonomy.md](references/taxonomy.md)

Each Template Skill contains the English `SKILL.en.md`, `metadata.json`, and a single `assets/` directory for preserved reference images. Resolve entries in `metadata.json`'s `reference_assets` relative to `assets/` in their listed order. A folder-based template is one Template Skill and keeps every source image. Python plot templates additionally contain `scripts/reference_plot.py` and `references/example_data.json`.

Never store absolute paths in the catalog. Store each Template Skill path exactly once.

## Read first

Read [references/taxonomy.md](references/taxonomy.md) before classifying. Read [references/archive-schema.md](references/archive-schema.md) before writing candidate JSON or changing the catalog.

Use complete human-readable English labels, normally Title Case. Reuse an accurate existing sibling first, but create a durable label when reuse would lose meaning. Never use pinyin in hierarchy labels or detailed keywords. Use English `snake_case` only for detailed metadata tags.

## Mandatory classification

Choose nodes in exactly this order:

1. `Type`: visual form, such as `Poster`, `Illustration`, `Presentation`, `Banner`, `Web UI`, or `Mobile UI`.
2. `Scenario`: explicit use context, such as `E-commerce & Retail Marketing` or `Education & Campus Communication`.
3. `Purpose`: concrete communication job, such as `Product Promotion & Sales` or `School Opening Promotion`.
4. `Domain`: stable broad field, such as `Consumer Electronics` or `Education & Campus`.
5. `Subject`: concrete object or detailed topic, such as `Smartphone`, `Laptop Computer`, `Apple iPhone`, or `Back-to-School Season`.
6. `Visual Style`: primary overall design language plus at most one secondary metadata label.
7. `Color Palette`: primary dominant palette plus at most two secondary metadata labels.
8. Final array: relative Template Skill paths.

For `Web UI` and `Mobile UI`, Subject must describe the actual product, service, workflow, or business function visible in the interface. Keep company, client, site, and brand names only as provenance in `content`; never use them to manufacture a unique Subject. Prefer `Kafka Consulting Services`, `Email Marketing Software`, `Design Collaboration Platform`, or `Online Accounting Software`. Reject labels such as `Business Service — OSO`, `SaaS Product — Acme`, and `Website — Brand Name`.

When source tags are broad (`business`, `saas`, `product`, `website`, or `inspiration`), inspect the visible hero copy, navigation, feature headings, title, URL semantics, and other preserved screens before choosing Subject. If a UI leaf exceeds 10, refine it by real capability, audience, workflow, delivery model, or service specialization—not by brand name, sequence number, style, color, or layout.

Canonical examples:

`Poster → E-commerce & Retail Marketing → Product Promotion & Sales → Consumer Electronics → Apple iPhone → Modern → Blue`

`Poster → Education & Campus Communication → School Opening Promotion → Education & Campus → Back-to-School Season → Playful → Blue`

Do not use `Poster → Personal → Holiday Greeting → Back to School`. `Personal` is ambiguous, the Purpose is wrong, and `Back to School` is a Subject rather than a Domain.

For `Data Visualization`, use the chart family as Scenario, `Data Analysis & Reporting` as the usual Purpose, the discipline as Domain, and the specific research topic as Subject.

## Leaf capacity

Before inserting a path, count paths in the target Color Palette leaf.

- If the result would contain at most 10 paths, archive normally.
- If it would exceed 10, inspect every member and refine Subject for the entire oversized group using meaningful qualifiers such as `Apple iPhone — Product Comparison` or `Back-to-School Season — Student Guide`.
- Store the broader Subject in metadata `subject_path`; retrieval for the broader Subject must include all refined children.
- Never append `Reference Set NN`, sequence numbers, hashes, or other mechanical shards. If a group still exceeds 10, inspect source titles, keyword lists, audiences, occasions, depicted objects, campaign mechanics, and visual composition until every refined label describes a real, human-understandable distinction.

The archiver rejects insertion into a leaf that already has 10 paths.

## Tree representation

Represent every non-leaf child through an array containing single-key objects:

```json
{
  "Poster": [
    {"E-commerce & Retail Marketing": [
      {"Product Promotion & Sales": [
        {"Consumer Electronics": [
          {"Apple iPhone": [
            {"Modern": [
              {"Blue": ["items/poster/tpl-..."]}
            ]}
          ]}
        ]}
      ]}
    ]}
  ]
}
```

Do not replace arrays with nested objects or add wrapper keys. `_meta` is the only reserved root key.

## Add multiple templates

Keep templates in the supplied order. A coherent folder or multipage set remains **one template** unless the user asks to split it. Pass that folder as a single `--asset`. For independent templates, prepare one job per template.

1. Give each template its own staging folder. When using subagents, assign preparation only. Each follows [Prepare input](#prepare-input), classifies the reference and prepares the candidate and English Skill. The parent handles the only library write. Keep shared vocabulary decisions consistent in batch order. Create a new label on its first new template and reuse it on subsequent ones.
2. Prepare a JSON array in `jobs.json`. Each `record` is a candidate JSON path or object. Relative paths resolve from the folder containing `jobs.json`. Use `code` and `example_data` for [Python plots](#python-plot-archival-mode).

   ```json
   [
     {"asset":"poster.png","record":"poster.json","english_skill":"poster/SKILL.en.md"},
     {"asset":"brochure/pages","record":"brochure.json","english_skill":"brochure/SKILL.en.md"}
   ]
   ```

3. After checking the destination as in [Archive and maintain](#archive-and-maintain), run `python ../dx add --directory "LIBRARY" --batch "jobs.json"` once from this Skill directory. Inspect `created`, `duplicates`, `round` and each entry in `results`. Report the outcome in input order. A rejected job stops the batch before installation. Correct it and retry the manifest. A duplicate-only retry creates no new round.

## Prepare input

1. Inspect the highest-resolution source and every page or screen in a multi-image template.
2. Determine the template boundary before classification. Treat one coherent folder as one template unless the user explicitly asks to split it.
3. Preserve selected source images unchanged.
4. Use reliable source titles and keyword lists as semantic evidence, but inspect pixels whenever they are available. Treat phrases such as “mobile poster” and “desktop interface” as format descriptions. Check the depicted subject independently.
5. Match the ordered image-content digest with archived templates. Return the existing Template Skill when each page has identical bytes in the same order, regardless of filenames.
6. For UI references, distinguish provenance from taxonomy: a company name may appear in `content`, but Subject must summarize what the interface offers or enables.

## Create `SKILL.en.md` for a new image template

1. Open [rewrite-reverse-image-prompt](../rewrite-reverse-image-prompt/SKILL.md) in reusable template mode. Inspect every retained reference in archive order. For an existing template, use the order in metadata.json.
2. Save one self-contained English SKILL.en.md with YAML name and description, production boundaries, subject and fact handling, visual system, a detailed layout per image, content replacement and capacity adjustments, and generation actions. Keep the template usable for new briefs. Produce the fully expanded prompts only when applying the skill to a specific brief.
3. Verify that each retained image can be recreated from its own layout and the shared written rules without requiring the source image. Preserve the user's locked copy and facts when the template is later used.

## Archive and maintain

Run these commands from this Skill directory with `library` set to the archive destination above. For a prepared template, reuse its verified `SKILL.en.md` and ordered reference assets, and check its classification against the destination vocabulary. If its ID already appears in the catalog but its metadata is remote, compare the full ordered-image digest at its pinned source. Reuse an identical entry and resolve a shortened ID collision before writing.

1. Check the destination library. For the default workspace, initialize missing records with [`dx clone`](../DX-hf-command/commands/clone/SKILL.md) and retain the pinned source and author history.
2. Prepare [candidate JSON](references/archive-schema.md) with `vocabulary_decisions` for all seven hierarchy labels and detailed tags. Reuse the verified English Skill for a prepared template, or [create `SKILL.en.md`](#create-skillenmd-for-a-new-image-template) for a new reference.
3. From this Skill directory, run the checkout's local archiver for a single image or a folder of related pages.

   `python ../dx add --directory "LIBRARY" --asset "INPUT" --record "candidate.json" --english-skill "SKILL.en.md"`

   For [Python plots](#python-plot-archival-mode), supply `--code "plot.py" --example-data "data.json"`. For several independent templates, follow [Add multiple templates](#add-multiple-templates) instead of invoking the command repeatedly.
4. Check `status` and `skill_path`. A new template also returns `id`. For a duplicate, use the ID at the end of the existing path. Verify the template's readable `SKILL.en.md`, `metadata.json` (schema `1.2`), ordered references under `assets/`, single path in the catalog (schema `5.0`) and maximum 10 paths per leaf. Report whether the template was created or reused.
5. `dx add` stages the templates, `catalog.json`, `search-index.sqlite3` and `operations.json` under the library lock. Each new template gets one `event_id`. A batch shares a `round` and UTC timestamp. Duplicates reuse the existing path without an event. The legacy `scripts/archive_template.py --library "LIBRARY"` entry point uses the same writer. **Do not append operations separately after either command.** If interrupted, reconcile all three records and any unregistered template directories before retrying. Never replace the full index with only the downloaded templates. [Index and operation formats](../DX-hf-command/designx-dataset-release/references/file-formats.md)
6. Adding templates changes the local library only. Publishing or submitting requires a separate user request.

Templates with English assessment summaries can be evaluated and recommended for review. Their metadata sets `generation_ready` to `false` until full English design instructions are available.

For a full legacy-library migration, first preview and then apply:

`python scripts/reclassify_subjects.py --library "DESIGNX_ROOT"`

`python scripts/reclassify_subjects.py --library "DESIGNX_ROOT" --apply`

The migration creates a ZIP backup and JSONL before/after audit under `.taxonomy-migrations/subject-v5/` in the library root, refreshes generated Template Skills, and rebuilds the catalog. It preserves authored design instructions.

For a Landingfolio import or repair, use one OCR sample per source site and propagate that service evidence to the site's Landing, Pricing, Login, Signup, About, and error-page variants. Supply UTF-8 JSON Lines containing `path` and `text` from an available OCR tool. The optional [Python OCR helper](scripts/extract_ocr.py) uses local Tesseract with installed language data and Pillow on Windows, macOS and Linux. [Apple Vision](scripts/extract_ocr.swift) is an optional macOS alternative. Review any rows containing `error` before applying the migration.

`python scripts/extract_ocr.py --lang chi_sim+eng --top-fraction 0.5 --output "ocr-evidence.jsonl" "FIRST_IMAGE" "SECOND_IMAGE"`

Preview the migration using `python scripts/reclassify_landingfolio.py --source "LANDINGFOLIO_CATALOG" --library "DESIGNX_ROOT" --ocr-evidence "ocr-evidence.jsonl"`. Add `--apply` to the same arguments for an approved migration.

This migration must report zero vendor-pattern Subjects, zero non-semantic Subjects, and zero leaves over 10. It writes a text-only ZIP backup and a JSONL before/after audit under `.taxonomy-migrations/landingfolio-service-subject-v1/` in the library root, updates affected metadata and Template Skills, rewrites Landingfolio candidate records, prunes obsolete Subject vocabulary, and rebuilds the catalog. Re-run the preview after apply; `changed_templates` must be `0`.

Use `python scripts/rebuild_catalog_facets.py --library "DESIGNX_ROOT"` to preview a catalog rebuild from metadata, then add `--apply`. Use `scripts/refine_domain.py` only when a broad Domain itself is wrong; refine detailed distinctions primarily through Subject.

## Multilingual template search

**The agent interprets the brief before calling the search tool.** Use the same process for every language and for mixed-language requests.

1. Read the full brief in context. Keep the reply language, artwork language and required copy separate. Retain the original brief for generation, including exact spelling, punctuation, numbers, brand names and model identifiers.
2. Express the specific subject or event in a short English `query` that fits the catalog. Use the user's original subject as a `variant` when it differs. Add close English equivalents when useful, up to five variants in total. Preserve names in their original script and use an established English name when known. Avoid guessing translations of brands. Keep unrelated categories and generic words out of the variants.
3. Pass the requested catalog Type and aspect ratio as separate filters. Keep slogans, prices, dates, event times and instructions about the reply or artwork language out of every search phrase. For a Japanese request for a 9:16 lemon soda poster with a French headline, use `lemon soda`, the Japanese product name and `lemon sparkling water`. Discuss results in Japanese and keep the French headline exactly as supplied. See [CLI and tool examples](../skills/designx/references/clients.md#multilingual-search).
4. Supply up to three **broader topics** in order, distinct from equivalent translations. For `lemon soda` try `sparkling beverage` then `beverage`. For `coffee festival` try `coffee` then `coffee shop`. Never use generic words such as `festival` alone to fill a list with unrelated events. Use the original brief and feedback in every round. If the user requires an exact template match, omit broader topics and use strict search.

The existing agent supplies these phrases without a separate translation API. Standalone scripts match the terms supplied. Single queries retain common Chinese keyword hints and catalog aliases. If an older client accepts only one query, search the English topic and the original subject separately with the same filters and merge by template ID.

## Search across catalog branches

**For every recommendation round, follow all relevant branches of the [seven-level catalog](#catalog-structure).** Python enumerates existing labels and paths. The agent judges meaning against the [multilingual brief](#multilingual-template-search) and current feedback. Apply this procedure to retrieval only. Leave the vocabulary and archive rules unchanged.

1. Start at the selected catalog root. At each level, collect the direct children of **all** active parents. Group identical labels once for selection and retain every actual parent path behind each label. Review large vocabularies in batches, combining judgments before sampling. Never preselect by popularity, template count, catalog order or the first page of keyword hits. A label used by one template can be the best match.
2. **Skip any unconstrained level.** Carry every child forward without sampling or guessing a filter. For “coffee poster”, keep `Poster`, search for coffee across scenarios, purposes and domains, and allow every style and palette.
3. For a specified level, separate direct matches (including synonyms and translations) from other relevant labels that still satisfy the request. Hold weak associations for possible expansion. Drop unrelated labels. Keep all relevant labels when there are 10 or fewer. Otherwise take the strongest tier first and fill remaining places from the next tier. **Only when a tied tier overflows, sample uniformly without replacement within that tier.** With 14 direct matches, draw 10 of those 14. With 4 direct and 12 other relevant matches, keep all 4 and draw 6 of the 12.
4. The limit is **10 distinct labels per constrained level across all parents per pass**. Each selected label advances along every valid path where it occurs. Rebuild the next pool from those children only. Never form combinations of labels from unrelated paths. Save unselected relevant labels by tier with their parent paths for retries. An empty tier never justifies adding unrelated labels.
5. At Color Palette, collect all surviving Template Skill paths. Join [indexed evidence](#retrieve) by template ID. Keep semantic matches even when the keywords differ. Verify hard requirements and [rank one shared pool](#recommend-ranked-templates). The label limit is independent of the template search limit, recommendation count and archive leaf capacity.

For direct catalog access, use this Python pattern from the Skill directory. Load the selected `catalog.json` as `catalog` and start with `active = [((), catalog)]`. At each level call `options = children(active)`. Supply the agent's `[direct, relevant]` lists of exact catalog labels, or `None` for an unrestricted level. Save `options` and `reserve` together so a retry can resume at that level.

```python
import sys
from random import sample
sys.path.insert(0, "scripts")
from search_catalog import named_children, root_types

def children(active):
    options = {}
    for prefix, node in active:
        enumerate_children = named_children if prefix else root_types
        for label, child in enumerate_children(node, None):
            options.setdefault(label, []).append((prefix + (label,), child))
    return options

def advance(options, tiers=None):
    if tiers is None:
        return [branch for group in options.values() for branch in group], []
    selected, reserve, seen = [], [], set()
    for tier in tiers:
        pool = sorted((set(tier) & options.keys()) - seen)
        seen.update(pool)
        room = 10 - len(selected)
        picks = pool if len(pool) <= room else sample(pool, room)
        selected.extend(picks)
        reserve.append(sorted(set(pool) - set(picks)))
    return [branch for label in selected for branch in options[label]], reserve
```

Run `active, reserve = advance(options, tiers)` once per level. After seven levels, each entry in `active` pairs the complete label path with its list of template paths. When a bridge exposes only search results, issue separate searches for the relevant terms and supported filters, merge by ID and disclose the available scope. Do not claim to have enumerated hidden labels.

### When candidates run short

1. If a branch ends early, continue with the other active paths. If too few suitable unseen templates remain after review, keep the good matches and exclude shown and rejected IDs before each new limit.
2. Resume at the nearest level with unused relevant labels using `active, saved_reserve = advance(saved_options, saved_reserve)`. Replace the old reserve with the remainder after each draw. Re-evaluate descendants under these new parents and work back toward the root as needed. Check equivalent terms and any remaining unseen matches.
3. For strict template requests, stop here. Otherwise consider weaker but compatible labels, related topics and [adaptive search](#retrieve) for optional filters and nearby reference proportions. Preserve all hard constraints and the selected library scope. Stop as soon as enough templates fit or the eligible pool is exhausted.

## Retrieve

**Search the selected `catalog.json` with its matching SQLite index.** The catalog covers templates whose files are already downloaded and templates available from their recorded source. Set `CATALOG` to the user-supplied path or default to `$DESIGNX_ROOT/catalog.json`. Use `--catalog` without `--local-only` for ordinary recommendations. Reserve searches limited to downloaded files for an explicit offline or local-files-only request, or as a disclosed fallback when the required catalog cannot be obtained.

First [derive the search terms](#multilingual-template-search) and [select branches](#search-across-catalog-branches). Use `dx search` or `designx_search` for topic and variant searches. For specific catalog branches, use `search_catalog.py`. The example follows one existing branch without requiring a literal keyword hit.

```text
python scripts/search_catalog.py --catalog "CATALOG" --type "Poster" --scenario "Academic Research Communication" --purpose "Statistical Methods Education" --limit 40 --no-previews
```

Pass only the applicable filters. For multiple Types, Scenarios, Purposes, Domains or Subjects, search the corresponding real branches separately or traverse them together in Python. Repeat `--visual-style` or `--color-palette` for OR matching. Check secondary styles, palettes and refined children linked by `subject_path` in the index. Apply the same semantic selection rules to these matches. A partial keyword hit alone cannot establish subject fit. Keep relaxed results separate until [more candidates are needed](#when-candidates-run-short).

Search by topic. Keep the exact headline, venue, price, dates and times in the generation brief. For a 4:5 coffee festival poster with “18/09, 10:00” on it, use `dx search "coffee festival" --type Poster --aspect-ratio 4:5 --broader coffee --broader "coffee shop"`. Explicit aspect ratios override numbers in the query. Use an orientation such as `portrait` when the user allows multiple proportions.

Adaptive search is the default for `dx search` and `designx_search`. With `search_catalog.py`, add `--adaptive` for expansion and omit it for exact filters. If fewer than `min(10, limit)` distinct unseen candidates qualify in one call, adaptive search considers softer style, palette, scenario and purpose filters, nearby reference proportions in the same orientation, then the ordered fallback topics. It keeps the template Type, explicit Domain and Subject, library scope and exclusions. Each fallback lists `relaxed_filters`. Check its `matched_query` and source `aspect_ratios`. A 3:4 reference for 4:5 output needs a new layout at 4:5. Preserve the required subject, copy, brand, dimensions and other deliverable constraints. When the user restricts the **templates themselves**, use `dx search --strict` or `strict=true` without fallback topics.

Check the returned `warnings` before interpreting the results. If only catalog labels and local metadata are available, disclose the limited coverage. Reconcile the matching index before claiming that no template exists. Keep user-designated local searches in their requested scope.

For multiple phrases, repeat `--variant` with `search_catalog.py` or `dx search`. Use `--broader` for related fallback topics. With `designx_search`, pass `query`, `variants`, `broader_queries`, `template_type`, `aspect_ratio` and `shown_ids` as applicable. Inspect `query_coverage` (fraction of the best phrase's distinct terms found), weighted `score` and `matched`. Full keyword coverage alone cannot establish visual fit.

After ranking, `search_catalog.py` and `dx search` cache one WebP per reference image for each returned template. Use the ordered local paths in `previews` and compare their count with `pages`. The selected library's `.designx-cache/` holds numbered previews under `<full-commit>/previews/<template-id>/` for a root Hugging Face Dataset, with an extra `modelscope/` prefix for ModelScope. Local originals use `local/previews/<template-id>/`. For older multi-image releases with a single cover, search can download the pinned ZIP, verify it and generate the full set. Report any `preview_error` and `missing_preview_pages`. Keep available pages in their original order. Use `--no-previews` for ranking alone. The `--library` and `--local-only` modes only use local images.

If the default catalog is missing, use [`dx clone`](../DX-hf-command/commands/clone/SKILL.md) to obtain verified library records. If the default catalog has no usable candidate, search the selected Dataset's current catalog at a pinned revision in the revision cache. Keep an explicitly supplied catalog in scope. Use [`dx sync-local`](../DX-hf-command/SyncLocalFromOfficial/SKILL.md) for requested official updates.

**Resolve files after identifying candidates.** Previews and full templates use the same order for each ID. Check local files and verified caches, then the configured personal Dev Dataset if present, then the official Dataset. An official catalog override identifies the official location for that ID. It still allows a local or Dev match first. Use each source's own pinned browse row and [Dataset paths](../DX-hf-command/designx-dataset-release/references/protocol.md#template-access). Keep all pages together from one source. Fetch a shortlisted remote candidate even when another candidate is already available locally.

For template-guided generation, explicit template retrieval or full-resolution review, run `python ../dx retrieve "ID_OR_SKILL_PATH" --directory "LIBRARY"` from this Skill folder. Use the selected catalog's parent for `LIBRARY`. Add `--local-only` for an offline request. Open `SKILL.en.md`, `metadata.json` and the ordered assets in the returned `directory`. The command verifies the ZIP and template identity before installing a missing template under `items/`. When an incomplete local folder exists, it preserves that folder and uses a separate copy in `.designx-cache/`. A [confirmed choice](#update-memory-after-the-user-chooses) can be recorded before retrieving these files. Keep the three working library records at the checkout root.

## Recommend ranked templates

Resolve a confirmed option against the numbered list for the current brief. If it could refer to multiple lists or templates, ask which template the user means. For an exact Template Skill path or ID supplied as the desired choice, use the catalog indicated by the path, the request, or the previous recommendation. For a standalone ID without a catalog in context, use the default catalog. [Record the confirmed choice](#update-memory-after-the-user-chooses) when its identity is clear. If generation is requested, [retrieve and inspect the full template](#template-guided-image-generation) before generating.

1. Identify the communication goal, audience, required content and assets, format, aspect ratio, and page count. Use the best-fitting canonical Type, Scenario and Purpose for preference summaries only. Keep all relevant paths open during retrieval. [Research the brief](#research-the-brief) during recommendation when factual or visual source material affects template fit.
2. Follow the [branch selection rules](#search-across-catalog-branches) and [search the full catalog](#retrieve) with an initial result limit of 40. Merge by template ID and compare up to 25 distinct candidates per batch against the same brief. Avoid comparing raw scores across different queries. If too few qualify for the requested count (10 by default), [resume unused branches and broaden as needed](#when-candidates-run-short). Mark adapted references as near matches (`full_match=false`) and describe what must change. Report any remaining shortfall.
3. Review each candidate's metadata and ordered previews privately. Inspect every page of a multi-image template under the same candidate ID. Compare composition, headline area and space for the actual copy across candidates. Retrieve the full template when previews are incomplete, finer details affect ranking or generation needs the selected references. Resolve each `reference_assets` entry relative to the template's `assets/` folder. For image generation, require a readable `SKILL.en.md` and exclude templates whose metadata sets `generation_ready` to `false` or `rendering_method` to `python`. Save the full reading of the selected `SKILL.en.md` for generation.

   - **Layout.** Check the grid, alignment, reading order, focal points, and placement of text and images. Match those roles to the content the user needs to communicate.
   - **Information density.** Check the amount and grouping of information, whitespace, and how easily the design can be scanned at the intended size.
   - **Text capacity.** Check whether there is readable space for the actual headline, body copy, labels, data, and any required text. Account for the language, line breaks, and the space needed for fixed copy.
   - **Typography.** Compare the hierarchy of titles, body text, and labels, along with type treatment, size, weight, spacing, and contrast in the reference. Name an exact font family only when confirmed by the template or source material.
   - **Imagery.** Check the role, scale, crop, and placement of photos, illustrations, icons, or charts. Make sure the user's material can fit those slots and play the intended role.
   - **Style and color.** Check whether the visual language and palette fit the audience, purpose, and brand requirements.
   - **Aesthetic quality.** Assess the composition as a whole. Look for balanced proportions, deliberate focal points, a coherent rhythm, and consistent treatment of spacing, color, type, and images. Judge whether the reference's visual appeal can carry over to the user's content.
   - **Functional fit.** Assess whether the intended audience can find the key information, understand relationships, and take the intended action. Check the relevant tasks in the actual medium, such as recognizing event details on a poster, comparing values on a slide, or locating the primary control in an interface.

4. Rank all reviewed candidates together using their previews, metadata and the current brief. Apply the preference split only once to this combined ranking. Put templates that satisfy the requirements first and rank by category and subject fit, functional fit, aesthetic quality, and adaptation effort. Identify full matches and lock up to 6 distinct recommendations before reading any preference summary.
5. Pass all suitable reviewed candidates in `request_ranked` to the [preference workflow](#apply-preferences-to-the-shared-pool). The composer can only fill slots from that list. Use up to 4 preference-based picks and fill any remaining slots by fit to the brief. With no preference history, select the entire round by fit. If the user requests fewer than 10, keep only that many top results and renumber the actions. [Check the count](#recommendation-choices) before displaying the results in ranked order. **[Embed all of each template's previews in page order directly above its reason](#show-previews-in-chat)** and explain the recommendation basis in that entry. For a near match, identify its gap and required adaptation. Mark the first entry as the **best recommendation** and explain its aesthetic quality and functional fit.
6. Append [both extra choices](#recommendation-choices) and wait for the user's response. Only an explicit template selection triggers the preference Skill. If generation was requested with that template, follow [Template-guided image generation](#template-guided-image-generation).

For a multi-page deliverable, judge coverage across the planned pages when choosing one template. Choose each output page's layout from the selected template's `SKILL.en.md`.

### Apply preferences to the shared pool

Follow [personalized ranking](references/personalized-ranking.md) for the input format, feature comparisons and scoring rules. Lock the first six by current-brief fit before consulting history. Never drop a complete match to add a near match.

Before writing recommendation files, run `python ../dx preferences init-state` from this Skill directory. It creates the checkout's `.designx-state/` if missing. Write only under the returned `state_dir`. If unavailable, pass JSON on stdin and capture stdout without creating files.

1. Prepare `context` from the brief, including type, scenario, purpose and any known domain, subject, ratio, audience, page count, copy length and artwork language. Put hard visual requirements in `forced_facets`. Do not infer preference from a required color or layout.
2. Pass `request_ranked` in reviewed order with `id`, `full_match`, observed `traits` and detailed `features`. Capture style, palette, layout, typography, imagery, information density and text capacity from the actual previews. For layout and type, record alignment, role positions, whitespace, scale, spacing and reading order where observable. Use per-page roles, descriptions and normalized measurements. Include `shown_ids` and any smaller `limit` requested. Keep `preference_eligible` false for impractical adaptations.
3. From this Skill directory run the local recommendation command below. It uses the same private history as `dx preferences`. Supply `--db "PREFERENCE_DB"` to both commands when using a designated database. For a request-only round or an unavailable private store, use `--request-only`. Optional `--neighbor-terms` supports a separate private review of similar descriptions before supplying `semantic_matches`. Keep the judgments out of history.

```text
python ../dx recommend --input "RANKING_JSON"
```

The composer compares each candidate against past selections and the actual alternatives displayed alongside them. It favors recent choices in similar contexts, with a default 90-day half-life configurable with `--half-life-days` or `half_life_days`. The nearest ten cases get the most weight. Older and less similar examples supply bounded support. One choice can affect at most one slot. Repeated evidence can affect up to four, with a discount for duplicate layouts. Fill remaining places by the current brief. Report `request_count` and `preference_count` and use `preference_evidence` to explain personal picks. If history cannot be read, disclose that and rerun with `--request-only`.

### Update memory after the user chooses

Keep the composer's `selection` object, original template paths, catalog, platform, revision and stable turn ID privately with the presented round. Check `selection.shown` against the actual display order. Exclude all unshown candidates and both actions. Discard an unchosen round without storing it as a preference.

On explicit confirmation, pass that round's `selection` to [Record a confirmed choice](../summarize-design-preferences/SKILL.md#record-a-confirmed-choice) using `dx preferences record` with `--selection -`, the original catalog root, private database and a stable event ID. A direct choice outside a recommendation list has no comparison group. Save the selection immediately using the local template or verified index. Disclose any failure and reuse the event ID on retries. Generation still requires the complete selected template and its `SKILL.en.md`.

## Research the brief

**Distinguish a visual description from factual research.** For a familiar named subject whose appearance is all the brief needs, use its [name and distinctive features](../imagegen/SKILL.md#named-subjects) directly. When the design presents facts about a real company, brand, product, institution, person or place, research both written information and relevant images. Research any topic explicitly requested by the user or selected template. Respect the user's source and browsing limits throughout.

Do the research during recommendation when it affects template fit. For a preselected template or authorized original design, resolve outstanding details before drafting the generation prompt.

- **Check the intended appearance.** If a building, object, person or fictional character is unfamiliar or has several versions, search by name with a useful qualifier such as city, model number, date or story arc. Prefer the architect's gallery, manufacturer's catalog, dated portraits or official character art as appropriate. Inspect the image on its source page and extract distinguishing features for the prompt. A search result title alone cannot establish appearance. When browsing is unavailable, use reliable details from the brief or supplied materials and flag any material uncertainty.
- **Search by purpose.** Use focused searches for official information, relevant applications or independent coverage, and visual identity when it matters. For a company poster, search for its company profile and product or technology pages, then look for coverage from a trade association, exhibition organizer, research institution, or reputable industry publication. Use the subject's local and English names when useful.
- **Open and cross-check the evidence.** For factual research on a real subject, open and read at least three relevant pages from at least two separately operated publishers when suitable sources are available. For a company, start with its official profile and an official product, technology, or brand page, then read a credible third-party source that adds context or corroborates a material point. Count pages actually read. Treat syndicated copies of the same material as one source for corroboration. Prefer current primary sources for names, product details, and brand assets. Resolve conflicting claims before using them, and omit specifics that cannot be verified.
- **Search specifically for visual assets.** Use image search, official media libraries, or image galleries on the subject's own site. For a company introduction, look for the official logo and, as the brief calls for them, product photos, facility photos, or application imagery. Look for a logo variant that suits the intended background. Open the source page and inspect the actual asset. Verify the identity, version, and relevant product or location details. Prefer the official media kit or original publisher, and retain the source URL and applicable attribution or usage terms.
- **Keep the evidence with the brief.** Record the direct URL and what it supports for each fact or visual reference that affects the design. In the recommendation or delivery, link the sources actually used for material facts or design choices. If access or source limits prevent cross-checking, state what you verified and which material details remain uncertain.
- **Incorporate verified visuals when they serve the brief.** An image inspected online can inform a written description. Pass the file to the renderer only within the user's sharing scope and the selected workflow's input rules. State each supplied image's role and features to preserve. On a company introduction poster, plan space for the official logo unless the brief calls for its omission. Use the original asset for an exact placement when authorized and supported. If a required asset cannot be verified or used, describe the limitation and identify any illustrative substitute.
- **Compare the result with the sources.** Check recognizable features against the verified images before delivery. Correct material mismatches or disclose what remains approximate.

## Template-guided image generation

Apply this section only to an explicitly selected template.

Template instructions govern composition and styling. Follow the current workflow for validation even when a legacy template tells you to skip review. For a menu or price list, check the item, size, currency and price for every row. If one price is supplied for several items, confirm whether it applies to all of them before producing a final priced design. Omit unsupported facts and accessories.

Resolve the selected template directory using [Retrieve](#retrieve). Read its `metadata.json` and complete `SKILL.en.md`. If `SKILL.en.md` is unreadable or `generation_ready` is `false`, report that the template lacks full English design instructions and stop the image-generation workflow. For Python plot templates, use the archived plotting procedure when the user asks for a reproducible plot. For image templates, use `SKILL.en.md` as the sole source for the template's design instructions. Build each prompt from those instructions and the current brief, including relevant findings from [Research the brief](#research-the-brief). Reuse the sources verified during recommendation and fill any gaps introduced by the selected template or changes to the brief.

Before rendering, apply [Named subjects](../imagegen/SKILL.md#named-subjects) to each relevant page. Fit the requested subject, logo and other applicable source assets into the chosen layout. Use archived template reference images only for retrieval, evaluation, and previews. Keep them out of generation prompts and image inputs, including images already shown in the conversation. When the user requests an edit to an existing image, identify that image as the edit target. Specify the role of each additional subject reference or source asset in the prompt.

1. Follow the [imagegen provider selection and workflow](../imagegen/SKILL.md#choose-the-image-provider). Pass reference inputs according to the selected provider’s capabilities.
2. Inspect each visual at its intended viewing size against the template and brief. Check aspect ratio, hierarchy, text legibility, and imagery. Compare logos and other identity-sensitive details with verified sources. Correct material issues with the selected provider.
3. For PPTX or PDF, generate every visual page and package the generated pages as-is.
4. If exact plotted values or editable chart geometry are required, stop after template retrieval and explain what the selected image workflow can deliver.

## Python plot archival mode

Python plot templates may preserve an existing reproducible plot for tasks that require deterministic rendering.

1. Add `rendering_method: "python"` and a valid `python_plot` object.
2. Preserve the reference script and example data. Archive the English plotting instructions in `SKILL.en.md`. The archiver writes plotting instructions from the metadata when no English Skill is supplied.
3. Require future users' actual values, deterministic rendering, runnable code, raster plus vector output, and visual verification.
4. Never invent missing observations.

## Completion checks

- Order is Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette → paths.
- Domain is broad; Subject is concrete and searchable.
- Scenario and Purpose use complete understandable phrases.
- No pinyin remains in hierarchy labels or detailed keywords.
- Every metadata file uses schema `1.2`; catalog uses `5.0`.
- Every Skill path appears once. Every referenced asset and template `SKILL.en.md` exists.
- Every leaf contains 1–10 paths.
- No hierarchy label contains `Reference Set`, a sequence-number bucket, or another non-semantic partition.
- No Web UI or Mobile UI Subject uses a company, client, site, or brand name in place of a service, product, workflow, or functional category.
- Broad Subject search returns detailed Subject children.

## Image geometry and Banner disambiguation

Keep the seven-level catalog hierarchy unchanged. Independently store `aspect_ratios`,
`aspect_ratio_keywords`, and ordered `image_geometry` in each template metadata record.
`image_geometry` has one entry per `reference_assets` image, with `asset`, displayed
`width`, `height`, exact reduced `aspect_ratio` (width:height), and `orientation`.
Measure every image after accounting for EXIF orientation without changing its bytes.
Use `aspect_ratio_16_9`-style keywords, `portrait` / `landscape` / `square`, and
`mixed_aspect_ratios` when exact ratios differ. Do not infer an entire group's ratio
from its cover or replace its different page sizes with an average. These geometry
keywords are separate from semantic `content_keywords` and do not create tree levels.
The archiver measures these fields automatically. Search accepts `--aspect-ratio "2:5"`
and ratio expressions in `--query`; 2:5 means width:height, not height:width.

Type must describe the actual artifact, not its proportions. A tall recruitment,
recognition, birthday, or event announcement poster remains `Poster`; it is not a
`Banner` because its source tags include roll-up stand. Use `Banner` for an
actual strip advertisement, web banner, or promotional carousel placement supported
by content/context. A wide canvas alone does not establish Banner either.

## Template directory identifiers

New archives use `items/<type-slug>/tpl-<asset-sha256-first20>/`. Order the reference images as recorded in `reference_assets` and compute SHA-256 from each file's bytes. Encode `{"images":[...],"schema":"designx-assets-v1"}` as UTF-8 JSON with sorted object keys and compact separators, preserving the image array order, and hash the encoded bytes with SHA-256. Store the full asset digest in `metadata.json` and use its first 20 lowercase hexadecimal characters for the directory ID. Image filenames and taxonomy labels are independent of the asset digest. Use each full image SHA-256 for individual image comparisons.

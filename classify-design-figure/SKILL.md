---
name: classify-design-figure
description: Search the complete selected DesignX catalog and rank templates by fit. Recommend up to 10 templates plus choices to see a fresh batch or generate an original design. Classify and archive references or prepared templates. Route requests to remove a template by ID to the remove-template Skill.
---

# Classify, Archive, and Select Design Templates

For every reply, use the user's requested reply language or their current [conversation language](../skills/designx/SKILL.md#conversation-language). Localize recommendation labels, reasons and selection questions. Keep template names, IDs, paths and stored taxonomy values intact.

For a request to remove a template by ID, follow [Remove a local template](remove-template/SKILL.md) directly. Skip the search, recommendation and generation steps.

If the user explicitly asks to create without references, skip the catalog and [generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief).

## Host capabilities

Follow [the host capability rules](../skills/designx/SKILL.md#host-capabilities) with any model or framework. In a process API, set the working directory to this Skill folder, use the checkout's Python 3.11+ interpreter and pass each argument separately. In command examples, replace quoted names such as `"CATALOG"` with actual paths or values. Keep native paths for local files and use forward slashes inside Dataset paths. The search and ranking scripts use Python's standard library. Install Pillow for image inspection and archiving.

- With a read-only bridge, use `designx_search` and `designx_template` for the local files it exposes. Describe the actual search scope and ask for a confirmed choice using ordinary text if the host has no choice widget.
- With only text or metadata, rank the supplied candidates provisionally. Identify which layout details remain unverified. Use a host with vision to inspect references before claiming visual review or archiving a visually verified template. When web access is unavailable, use supplied sources and distinguish unverified claims.
- If the host lacks private storage, skip preference reads and writes and use the current brief. If rendering remains unavailable after [provider selection](../imagegen/SKILL.md#choose-the-image-provider) and any permitted fallback, provide a usable generation prompt. Never report an unperformed search, inspection, write or render as complete.

## Dataset platform

Follow the [platform selection rules](../skills/designx/SKILL.md#choose-the-dataset-platform) for retrieval, archiving and publication. Use the same command tree for the whole request. For ModelScope use [MS clone](../DX-ms-command/commands/clone/SKILL.md), [MS synchronization](../DX-ms-command/SyncLocalFromOfficial/SKILL.md), [MS file formats](../DX-ms-command/designx-dataset-release/references/file-formats.md) and the [MS asset protocol](../DX-ms-command/designx-dataset-release/references/protocol.md#template-access). In the examples below substitute `DX-ms-command` for `DX-hf-command` and `.designx-cache/modelscope/<full-commit>/` for `.designx-cache/<full-commit>/` when working with ModelScope. Resolve the selected workspace's catalog and per-template origin before staging any files. Keep the platform and its full commit together.

## Search scope and local reuse

**Always search the complete selected catalog and rank candidates by fit, regardless of download status. Local-first applies only to retrieving files.** A suitable downloaded template does not end the search. Reuse verified local files for each candidate. Fetch only the missing files needed to assess or use that candidate.

## Recommendation choices

**Show all final recommendations together in one numbered comparison image in chat.** Include exactly the templates the user can select in this round, up to 10. Below the image, list the matching numbers, names, IDs and brief reasons. Mark one best recommendation as a proposal.

**Always append both actions after the N displayed templates**, in the numbered list and the choice widget itself, including subsequent rounds. Use the [localized labels](references/recommendation-labels.json) for the user's conversation language. Translate the examples below when a matching translation is unavailable.

| Number | English example | Composer field | Action |
| --- | --- | --- | --- |
| N + 1 | None of these templates fit. Show more templates | `recommend_again_option` | [Show a fresh batch](#recommend-again) without generating. |
| N + 2 | None of these templates fit. Create an original | `original_option` | [Generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief) without another selection prompt. |

Resolve the current round's number, label or equivalent user wording before looking up a template. With 10 templates, option 11 shows more templates and option 12 creates an original. Neither counts toward ranking, preview numbering, the 60/40 split or preference history. Negative feedback alone selects neither action.

Pass the conversation's language tag as `language` in the composer input. Use each returned `label` in the numbered list and matching button. If a translation is missing, write it in the user's language. Keep action codes internal.

**Use a 60/40 split when 10 recommendations are available.** Lock up to 6 options based solely on the current brief before reading preference history. Fill up to 4 remaining slots with distinct options that fit the brief and confirmed history, and explain the evidence for each. Use the current-brief ranking for any remaining slots and report the actual split.

An explicit selection identifies one template, such as “use option 3,” “use your top recommendation” after the list is displayed, or a specific Template Skill ID or path supplied by the user. A request to generate, an instruction to use DesignX, or a request to recommend the best template does not select one. Require a selection only to use a template or record a choice. When the user has already explicitly named the exact template to use, continue with that template without a new recommendation round.

### Show previews in chat

1. **Finish ranking first.** Use the final `recommendations` array from `compose_recommendations.py` or the equivalent final list. Match each ID or catalog path to its ordered `previews`. If only rankings are available, [retrieve the images](#retrieve) on a trusted host. Keep the preliminary review sheet private.
2. **Build one comparison image for this round.** Arrange the selected previews in a single grid in final order, left to right and top to bottom. Give each template one cell with a clear number from 1 to N. Preserve the full image and its aspect ratio. For a multi-page template, use its cover or a representative page. Offer other pages separately on request. Exclude rejected candidates, earlier rounds and the two action choices.
3. **Display the grid inline in the same chat reply**, above the numbered reasons and before asking the user to choose. Use the client's image feature or Markdown with the actual accessible file path. Verify that the grid, list and choice widget agree. For example, four finalists appear together in one 2 × 2 image labeled 1–4. Options 5 and 6 appear only in the list and picker.
4. If the client cannot embed the grid, attach it or use a single grouped gallery. If any image remains unavailable after retrieval, identify the affected option and explain the limitation. Mark metadata-only suggestions as provisional.

## Recommend again

Keep a cumulative `shown_ids` list for the current brief only. Include every template actually displayed in every prior round, including personalized picks. The composer returns the updated list. If fewer templates were displayed, retain only previously shown IDs and those actually presented. Start fresh for a new brief.

1. Keep the original requirements and incorporate any new feedback. Search the full catalog again, excluding all `shown_ids` **before the result limit**. Pass `shown_ids` to `designx_search`, repeat `--exclude ID` for `dx search` or `search_catalog.py`, or pipe the JSON array to `search_catalog.py --exclude-stdin`. IDs and catalog paths are equivalent.
2. Build a new comparison batch from unseen candidates. Prefer clearly different compositions and styles within the brief. Inspect previews to avoid near-duplicate variants. Pass the cumulative `shown_ids` into `compose_recommendations.py` before allocating preference slots. Never shuffle old options back in or log the action as a selection.
3. Show only fresh matches, even if fewer than 10 remain. Renumber from 1, [show them together in a new comparison image](#show-previews-in-chat) and append both [choices](#recommendation-choices). If no suitable unseen templates remain, say so and offer to adjust the brief or create an original. Do not repeat the old batch, loop automatically, generate or spend credits.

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
- Preference database: set `PREFERENCE_DB="$DESIGNX_ROOT/.designx-state/preferences.sqlite3"` for each preference read and write in this workflow. Keep this file private and out of Git commits and dataset releases.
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

When the user asks to add multiple templates in one request, queue the templates in the supplied order. Use the template boundaries in [Prepare input](#prepare-input). A coherent folder or multipage set goes to one subagent unless the user asks to split it.

1. Start a fresh subagent with a clean context for the first template. Give it only that template's source paths and evidence, the absolute path to this Skill, `DESIGNX_ROOT`, the selected library, and a separate staging directory. The parent agent manages the queue and gathers results.
2. Have each subagent follow [Prepare input](#prepare-input) and the single-template steps under [Archive and maintain](#archive-and-maintain). It checks for duplicates, classifies new templates, prepares the English Skill, archives the template, and verifies the result. Use [Python plot archival mode](#python-plot-archival-mode) when applicable. The subagent returns the archive status and Skill path, or the failure and any library changes. The parent completes the shared index and operation log steps once for the applied batch.
3. Wait for the subagent to finish and its outcome to be verified before starting a fresh subagent for the next template. Keep at most one template subagent active and assign each subagent only one template. After an item-specific failure, confirm the library is consistent before continuing. Pause the queue if the library state is uncertain or subagent execution is unavailable, and report which templates are still pending.
4. Report each template's outcome in queue order, with its Skill path or the reason it failed.

## Prepare input

1. Inspect the highest-resolution source and every page or screen in a multi-image template.
2. Determine the template boundary before classification. Treat one coherent folder as one template unless the user explicitly asks to split it.
3. Preserve selected source images unchanged.
4. Use reliable source titles and keyword lists as semantic evidence, but inspect pixels whenever they are available. Treat phrases such as “mobile poster” and “desktop interface” as format descriptions. Check the depicted subject independently.
5. Match the ordered image-content digest with archived templates. Return the existing Template Skill when each page has identical bytes in the same order, regardless of filenames.
6. For UI references, distinguish provenance from taxonomy: a company name may appear in `content`, but Subject must summarize what the interface offers or enables.

## Create `SKILL.en.md` for a new image template

1. **Open and follow the local [`rewrite-reverse-image-prompt` Skill](../rewrite-reverse-image-prompt/SKILL.md) before authoring `SKILL.en.md`.** Pass the selected reference images as its inputs and use its inspection and rewrite workflow. This step is required for every new image template.
2. Process every image in archive order, which is the sorted order of paths relative to the source folder. Use the rewrite results to write one self-contained prompt per image or page. Specify the canvas, composition, hierarchy, typography, palette, and imagery. Follow the requested language for text depicted in the image.
3. Save the results as one staged `SKILL.en.md` with English design instructions and `name` and `description` in the frontmatter. Treat sample wording, identities, and data as examples that future briefs can replace. Verify that each prompt is usable from its text alone.

## Archive and maintain

Run these commands from this Skill directory with `library` set to the archive destination above. For a prepared template, reuse its verified `SKILL.en.md` and ordered reference assets, and check its classification against the destination vocabulary. If its ID already appears in the catalog but its metadata is remote, compare the full ordered-image digest at its pinned source. Reuse an identical entry and resolve a shortened ID collision before writing.

1. For the default library, check the three root records before archiving. Initialize any missing records with [`dx clone`](../DX-hf-command/commands/clone/SKILL.md). Then create candidate JSON matching [references/archive-schema.md](references/archive-schema.md).
2. Provide `vocabulary_decisions` for all seven hierarchy labels and detailed tags.
3. Use the verified English Skill from a prepared template, or [create `SKILL.en.md` for a new image template](#create-skillenmd-for-a-new-image-template). Pass it to the archiver with the images.

   `python scripts/archive_template.py --asset "INPUT" --record "candidate.json" --english-skill "SKILL.en.md" --library "LIBRARY"`

4. Verify that the template contains a readable `SKILL.en.md` next to `metadata.json` and that every `reference_assets` entry resolves under the sole `assets/` directory. Verify metadata schema `1.2`, catalog schema `5.0`, a single catalog entry for the path, and at most 10 template paths at its leaf.
5. After the single template or batch is archived, hold the library’s `.archive.lock` while reconciling the following records with the current catalog. Update any active `search-index.sqlite3`. Retain the inherited rows, add search documents from the new metadata, and update `header.catalog_sha256` to the hash of the final catalog bytes in the same SQLite transaction. Verify that the indexed paths match the catalog leaves. [Index format](../DX-hf-command/designx-dataset-release/references/file-formats.md)
6. In a tracked author library, record the applied batch in `operations.json`. Use entries of the form `{"op":"add","item_id":"<template-id>","path":"<skill_path>"}` for newly created templates. Reuse a duplicate’s existing entry. On an interrupted run, reconcile the catalog, index and log with the previously applied additions before appending. Preserve existing author history. For a new tracked log, set its `base` to the pinned source catalog and initialize an empty `operations` array. When creating a workspace from the public DesignX source, initialize it with that source’s pinned catalog and index. [Operation format](../DX-hf-command/designx-dataset-release/references/protocol.md#record-format)

   ```text
   python ../DX-hf-command/designx-dataset-release/scripts/operations.py --input "LIBRARY/operations.json" --entries "ENTRIES_FILE" --output "STAGED_LOG"
   ```

   Pass all additions applied together in one JSON array so they share a round and UTC operation time. The helper gives each new addition a stable UUID `event_id`. Keep it for retries. The first personal push records `published_at` separately. Use `--at` for a known effective time. Verify the staged log and replace the local log against the same source state. Report created or reused template IDs and their local paths.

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

## Retrieve

**Search the selected `catalog.json` with its matching SQLite index.** The catalog covers templates whose files are already downloaded and templates available from their recorded source. Set `CATALOG` to the user-supplied path or default to `$DESIGNX_ROOT/catalog.json`. Use `--catalog` without `--local-only` for ordinary recommendations. Reserve searches limited to downloaded files for an explicit offline or local-files-only request, or as a disclosed fallback when the required catalog cannot be obtained.

```text
python scripts/search_catalog.py --catalog "CATALOG" --type "Poster" --scenario "E-commerce & Retail Marketing" --purpose "Product Promotion & Sales" --domain "Consumer Electronics" --subject "Apple iPhone" --visual-style "Modern" --color-palette "Blue" --query "feature comparison" --limit 20
```

Use relevant Type and Scenario filters, then broaden to related labels if the first pass misses plausible candidates. Repeat `--visual-style` or `--color-palette` for OR matching. A broad Subject filter also matches refined Subject children recorded under that family.

After ranking, `search_catalog.py` and `dx search` cache one WebP per reference image for each returned template. Use the ordered local paths in `previews` and compare their count with `pages`. The selected library's `.designx-cache/` holds numbered previews under `<full-commit>/previews/<template-id>/` for a root Hugging Face Dataset, with an extra `modelscope/` prefix for ModelScope. Local originals use `local/previews/<template-id>/`. For older multi-image releases with a single cover, search can download the pinned ZIP, verify it and generate the full set. Report any `preview_error` and `missing_preview_pages`. Keep available pages in their original order. Use `--no-previews` for ranking alone. The `--library` and `--local-only` modes only use local images.

If the default catalog is missing, use [`dx clone`](../DX-hf-command/commands/clone/SKILL.md) to obtain verified library records. If the default catalog has no usable candidate, search the selected Dataset's current catalog at a pinned revision in the revision cache. Keep an explicitly supplied catalog in scope. Use [`dx sync-local`](../DX-hf-command/SyncLocalFromOfficial/SKILL.md) for requested official updates.

**Resolve files after identifying candidates.** For each candidate, look first in the selected library's `items/` tree, then for verified extracted folders and ZIPs in the checkout's `.designx-cache/`. Confirm that `SKILL.en.md`, `metadata.json`, and all ordered `reference_assets` are readable and belong to the requested template. If files needed for review or generation are missing, fetch them from the item's pinned source, honoring any catalog overrides in the [Dataset protocol](../DX-hf-command/designx-dataset-release/references/protocol.md#template-access). Fetch a shortlisted remote candidate even when another candidate is already available locally. For an exact ID or path, resolve that item directly and apply the same file checks and retrieval order.

Stage downloaded ZIPs under `$DESIGNX_ROOT/.designx-cache/<full-commit>/bundles/` and check that each file belongs under the expected `items/<type>/<template-id>/` path. Install verified templates for the default library into the checkout's `items/` tree. For an explicit alternate catalog, reuse assets relative to it or resolve verified assets by their pinned source. Use the directory containing the resolved `items/` tree for preference recording. Remove temporary download ZIPs after validation and installation. Keep the three working library records at the checkout root.

## Recommend ranked templates

Resolve a confirmed option against the numbered list for the current brief. If it could refer to multiple lists or templates, ask which template the user means. For an exact Template Skill path or ID supplied as the desired choice, use the catalog indicated by the path, the request, or the previous recommendation. For a standalone ID without a catalog in context, use the default catalog. Inspect the chosen references and record the confirmed choice as described below.

1. Identify the communication goal, audience, required content and assets, format, aspect ratio, and page count. Map the brief to the catalog's canonical Type, Scenario, and Purpose so later choices can be summarized by context. [Research the brief](#research-the-brief) during recommendation when factual or visual source material affects template fit.
2. Build one comparison batch of up to 17 distinct candidates from the [full catalog search](#retrieve). Start with `python scripts/search_catalog.py --catalog "CATALOG" --limit 20`, increasing the limit or broadening labels when more candidates merit review. Shortlist by fit across the catalog, then reuse or fetch each candidate's files for visual review. If a shortlisted candidate's files are unavailable, check the next suitable match and report any retrieval gaps that affect the recommendations.
3. Review each candidate's metadata and make a labeled contact sheet from the ordered previews. Include every page of a multi-image template under one recommendation number, labeling each page in order. Split long sets across sheets. Compare composition, headline area, and space for the actual copy across the sheet. Retrieve the full template when previews are incomplete, finer details affect ranking or the user selects it. Resolve each `reference_assets` entry relative to the template's `assets/` folder. For image generation, require a readable `SKILL.en.md` and exclude templates whose metadata sets `generation_ready` to `false` or `rendering_method` to `python`. Save the full reading of the selected `SKILL.en.md` for generation.

   - **Layout.** Check the grid, alignment, reading order, focal points, and placement of text and images. Match those roles to the content the user needs to communicate.
   - **Information density.** Check the amount and grouping of information, whitespace, and how easily the design can be scanned at the intended size.
   - **Text capacity.** Check whether there is readable space for the actual headline, body copy, labels, data, and any required text. Account for the language, line breaks, and the space needed for fixed copy.
   - **Typography.** Compare the hierarchy of titles, body text, and labels, along with type treatment, size, weight, spacing, and contrast in the reference. Name an exact font family only when confirmed by the template or source material.
   - **Imagery.** Check the role, scale, crop, and placement of photos, illustrations, icons, or charts. Make sure the user's material can fit those slots and play the intended role.
   - **Style and color.** Check whether the visual language and palette fit the audience, purpose, and brand requirements.
   - **Aesthetic quality.** Assess the composition as a whole. Look for balanced proportions, deliberate focal points, a coherent rhythm, and consistent treatment of spacing, color, type, and images. Judge whether the reference's visual appeal can carry over to the user's content.
   - **Functional fit.** Assess whether the intended audience can find the key information, understand relationships, and take the intended action. Check the relevant tasks in the actual medium, such as recognizing event details on a poster, comparing values on a slide, or locating the primary control in an interface.

4. Rank the comparison batch from the contact sheet and metadata using only the current brief. Put templates that satisfy the requirements first and rank by category and subject fit, functional fit, aesthetic quality, and adaptation effort. Identify full matches and lock up to 6 distinct recommendations before reading any preference summary.
5. Choose up to 4 additional recommendations from the same comparison batch using the preference workflow below. Fill gaps with the next best verified matches for the brief. Once the final list is fixed, **[show all recommended templates together in one comparison image](#show-previews-in-chat)** in ranked order. Below it, give each entry's number, name, path or ID, reason, and recommendation basis. For a near match, identify its gap and required adaptation. Mark the first entry as the **best recommendation** and explain its aesthetic quality and functional fit. If review yields fewer than 10 suitable options, show those options.
6. Append [both extra choices](#recommendation-choices) and wait for the user's response. Only an explicit template selection triggers the preference Skill. If generation was requested with that template, follow [Template-guided image generation](#template-guided-image-generation).

For a multi-page deliverable, judge coverage across the planned pages when choosing one template. Choose each output page's layout from the selected template's `SKILL.en.md`.

### Apply preferences to the shared pool

After finalizing the current-brief ranking, read the summary once for the brief's Type, Scenario, and Purpose. Skip the read when the user asks for request-only recommendations.

```text
python "../summarize-design-preferences/scripts/preference_memory.py" --db "PREFERENCE_DB" read --type "BRIEF_TYPE" --scenario "BRIEF_SCENARIO" --purpose "BRIEF_PURPOSE"
```

Reuse the observed features from visual review. For each candidate, pass `visual_style` from `metadata.visual_styles`, `color_palette` from `metadata.color_palettes`, and `layout` from `metadata.structure.forms` when available. Add verified visual features under the same keys used by the preference Skill. Use equivalent known labels where the source actually supports them.

Pass one UTF-8 JSON object on stdin to `python scripts/compose_recommendations.py` or supply a file with `--input "RANKING_JSON"`. Set `request_ranked` to the independent ranking with the six locked choices first. Each row has `id` (the catalog path), `full_match` (a boolean), and optional `traits` (a mapping from facet names to lists of labels). Set `preference_eligible` to `false` for a candidate whose adaptation would be impractical or materially heavier than other options at the same fit level. Set `preference_summary` to the output from the read command.

The composer preserves the first 6 current-brief choices and uses the next 4 slots for distinct, eligible candidates with positive evidence from confirmed history. Rank the history-based candidates by fit tier first and then by preference score. The score uses the strongest matching historical label in each facet plus the count for the exact template. An adaptable near match may fill a history-based slot when there are too few full matches with positive history. Keep full matches ahead of near matches in the displayed list. Fill unused preference slots from the current-brief ranking. Omit `preference_summary` when the user requests current-brief-only recommendations or no summary is available. Use `request_count`, `preference_count`, and each entry's `basis` and `preference_evidence` to report the actual split and reasons.

### Update memory after the user chooses

Keep the library path, catalog path and Dataset platform and revision when used, the numbered result-to-path mapping, brief context, and verified visual traits with the recommendation turn. Use the current request turn ID or generate one UUID for the list so later replies such as “use option 3” refer to a stable selection event. When the user makes a confirmed choice, load `SKILL.md` in `PREFERENCE_SKILL_DIR` and run its record command on the library host. Pass `--db "PREFERENCE_DB"` and use `--library` for the folder whose `items/` tree contains the resolved template. For the default library this is the checkout root. Pass the library-relative template path and saved observations before proceeding with any requested generation. A best recommendation is the agent's proposal until the user confirms it.

## Research the brief

**Research both written information and relevant images for a real company, brand, product, institution, person, or place.** Do this during recommendation, even when the user asks only for a design. If the user has already selected a template, research before drafting the generation prompt. Also research topics explicitly requested by the user or the selected template, within the user's source and browsing limits.

- **Search by purpose.** Use focused searches for official information, relevant applications or independent coverage, and visual identity when it matters. For a company poster, search for its company profile and product or technology pages, then look for coverage from a trade association, exhibition organizer, research institution, or reputable industry publication. Use the subject's local and English names when useful.
- **Open and cross-check the evidence.** For a real subject, open and read at least three relevant pages from at least two separately operated publishers when suitable sources are available. For a company, start with its official profile and an official product, technology, or brand page, then read a credible third-party source that adds context or corroborates a material point. Count pages actually read. Treat syndicated copies of the same material as one source for corroboration. Prefer current primary sources for names, product details, and brand assets. Resolve conflicting claims before using them, and omit specifics that cannot be verified.
- **Search specifically for visual assets.** Use image search, official media libraries, or image galleries on the subject's own site. For a company introduction, look for the official logo and, as the brief calls for them, product photos, facility photos, or application imagery. Look for a logo variant that suits the intended background. Open the source page and inspect the actual asset. Verify the identity, version, and relevant product or location details. Prefer the official media kit or original publisher, and retain the source URL and applicable attribution or usage terms.
- **Keep the evidence with the brief.** Record the direct URL and what it supports for each fact or visual reference that affects the design. In the recommendation or delivery, link the sources actually used for material facts or design choices. If access or source limits prevent cross-checking, state what you verified and which material details remain uncertain.
- **Incorporate verified visuals when they serve the brief.** Plan for each useful asset in the layout. On a company introduction poster, place the official logo where it can clearly identify the company, unless the brief calls for its omission. Use the original asset for an exact placement when the workflow supports it. Use relevant product or scene images in the design or as subject references, and state each image's role in the generation prompt. If a suitable asset cannot be verified or used, describe the relevant limitation and identify any illustrative substitute.
- **Compare the result with the sources.** Check recognizable features against the verified images before delivery. Correct material mismatches or disclose what remains approximate.

## Template-guided image generation

Apply this section only to an explicitly selected template.

Resolve the selected template directory using [Retrieve](#retrieve). Read its `metadata.json` and complete `SKILL.en.md`. If `SKILL.en.md` is unreadable or `generation_ready` is `false`, report that the template lacks full English design instructions and stop the image-generation workflow. For Python plot templates, use the archived plotting procedure when the user asks for a reproducible plot. For image templates, use `SKILL.en.md` as the sole source for the template's design instructions. Build each prompt from those instructions and the current brief, including relevant findings from [Research the brief](#research-the-brief). Reuse the sources verified during recommendation and fill any gaps introduced by the selected template or changes to the brief.

Before rendering, verify that the chosen layout has space for the logo and other applicable source assets identified in [brief research](#research-the-brief). Use archived template reference images only for retrieval, evaluation, and previews. Keep them out of generation prompts and image inputs, including images already shown in the conversation. When the user requests an edit to an existing image, identify that image as the edit target. Specify the role of each additional subject reference or source asset in the prompt.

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

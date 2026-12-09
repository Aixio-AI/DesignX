---
name: classify-design-figure
description: Search the DesignX catalog and present 10 ranked templates with one best recommendation. Select 6 solely by the current brief and 4 using confirmed history when enough suitable matches exist. Wait for the user to explicitly select a template before generating or recording a choice. Handle local DesignX additions (including dx add) by classifying and archiving references or prepared templates. Process multi-template additions sequentially with a fresh subagent per template.
---

# Classify, Archive, and Select Design Templates

## Required template selection

**Present 10 ranked recommendations in the conversation, then wait for the user to select a template.** Apply this workflow to each new retrieval request, including a request to generate a design immediately using the library. Provide stable numbers, names and IDs, previews when available, and a brief reason for each recommendation. Mark one best recommendation as a proposal. Finish the recommendation turn by inviting the user to choose.

**Use a 60/40 split within the 10 recommendations.** Select 6 based solely on the current brief and lock them before reading preference history. Select 4 distinct options that fit the same brief and also match the user's confirmed selection history. Explain the evidence for each of the 4. If history is unavailable, the user opts out, or fewer than 4 eligible matches remain, fill the open slots from the current-brief ranking and report the actual split.

An explicit selection identifies one template, such as “use option 3,” “use your top recommendation” after the list is displayed, or a specific Template Skill ID or path supplied by the user. A request to generate, an instruction to use DesignX, or a request to recommend the best template does not select one. Wait for the explicit selection before calling an image-generation tool, producing a final design, or recording a template choice. When the user has already explicitly named the exact template to use, continue with that template without a new recommendation round.

## Catalog structure

Use the seven-level catalog schema:

`Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette → Skill paths`

Keep Domain broad and stable; put the concrete product, object, holiday, research topic, or other retrieval detail in Subject. Keep every final Color Palette leaf at 10 paths or fewer.

## Paths

**Keep DesignX data in the checkout that owns this Skill.** Locate the original `classify-design-figure/SKILL.md` in the selected checkout and derive `DESIGNX_ROOT` from the parent of its `classify-design-figure/` directory, on the host where the checkout resides. Use the paths below for the checkout's cache, default archive, and preference reads and writes. Use an explicitly designated author library as the destination for a local addition. A different DesignX checkout establishes a different root. A copied Skill, alternate source catalog, or inherited environment variable leaves the root and those destinations fixed.

- Default retrieval: use the local `catalog.json` and a matching sibling `search-index.sqlite3` when available. Follow [Retrieve](#retrieve) for Hugging Face fallback.
- Hugging Face retrieval cache: `$DESIGNX_ROOT/.designx-cache/<full-commit>/`. Keep the downloaded `catalog.json`, `search-index.sqlite3`, and verified extracted `items/` here. Use `bundles/` to stage ZIPs temporarily.
- Template Skills: resolve existing template paths against their source catalog. Put any downloaded template assets in the checkout's retrieval cache.
- Archive and maintenance library: default to `DESIGNX_ROOT`. For a local addition, set `library` to the explicitly designated author library or this default. Its root owns the catalog, local templates, and any active index and operation log. A new author library can start from the [source and catalog rules](../DX-command/designx-dataset-release/references/protocol.md#source-and-catalog).
- Use `rewrite-reverse-image-prompt/SKILL.md` to create a new template's `SKILL.en.md`.
- Preference Skill: `summarize-design-preferences/`. Refer to its absolute path as `PREFERENCE_SKILL_DIR`.
- Preference database: set `PREFERENCE_DB="$DESIGNX_ROOT/.designx-state/preferences.sqlite3"` for each preference read and write in this workflow. Keep this file private and out of Git commits and dataset releases.
- Image generation CLI: `imagegen/scripts/image_gen.py`. Refer to its absolute path as `IMAGEGEN_CLI`.

Another environment may temporarily stage DesignX catalog and template downloads for transfer. Install and verify them in the checkout before using them. If the checkout or a required destination is inaccessible, report the affected step and path. A staging folder never becomes the template cache or preference store.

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
4. Use reliable source titles and keyword lists as semantic evidence, but inspect pixels whenever they are available. Treat phrases such as “手机海报” and “电脑界面” as format descriptions, not proof that the Subject is a phone or computer.
5. Match the ordered image-content digest with archived templates. Return the existing Template Skill when each page has identical bytes in the same order, regardless of filenames.
6. For UI references, distinguish provenance from taxonomy: a company name may appear in `content`, but Subject must summarize what the interface offers or enables.

## Create `SKILL.en.md` for a new image template

1. **Open and follow the local [`rewrite-reverse-image-prompt` Skill](../rewrite-reverse-image-prompt/SKILL.md) before authoring `SKILL.en.md`.** Pass the selected reference images as its inputs and use its inspection and rewrite workflow. This step is required for every new image template.
2. Process every image in archive order, which is the sorted order of paths relative to the source folder. Use the rewrite results to write one self-contained prompt per image or page. Specify the canvas, composition, hierarchy, typography, palette, and imagery. Follow the requested language for text depicted in the image.
3. Save the results as one staged `SKILL.en.md` with English design instructions and `name` and `description` in the frontmatter. Treat sample wording, identities, and data as examples that future briefs can replace. Verify that each prompt is usable from its text alone.

## Archive and maintain

Run these commands from this Skill directory with `library` set to the archive destination above. For a prepared template, reuse its verified `SKILL.en.md` and ordered reference assets, and check its classification against the destination vocabulary. If its ID already appears in the catalog but its metadata is remote, compare the full ordered-image digest at its pinned source. Reuse an identical entry and resolve a shortened ID collision before writing.

1. Create candidate JSON matching [references/archive-schema.md](references/archive-schema.md).
2. Provide `vocabulary_decisions` for all seven hierarchy labels and detailed tags.
3. Use the verified English Skill from a prepared template, or [create `SKILL.en.md` for a new image template](#create-skillenmd-for-a-new-image-template). Pass it to the archiver with the images.

   `python3 scripts/archive_template.py --asset <input-file-or-folder> --record <candidate.json> --english-skill <path-to-SKILL.en.md> --library "$library"`

4. Verify that the template contains a readable `SKILL.en.md` next to `metadata.json` and that every `reference_assets` entry resolves under the sole `assets/` directory. Verify metadata schema `1.2`, catalog schema `5.0`, a single catalog entry for the path, and at most 10 template paths at its leaf.
5. After the single template or batch is archived, hold the library’s `.archive.lock` while reconciling the following records with the current catalog. Update any active `search-index.sqlite3`. Retain the inherited rows, add search documents from the new metadata, and update `header.catalog_sha256` to the hash of the final catalog bytes in the same SQLite transaction. Verify that the indexed paths match the catalog leaves. [Index format](../DX-command/designx-dataset-release/references/file-formats.md)
6. In a tracked author library, record the applied batch in `operations.json`. Use entries of the form `{"op":"add","item_id":"<template-id>","path":"<skill_path>"}` for newly created templates. Reuse a duplicate’s existing entry. On an interrupted run, reconcile the catalog, index and log with the previously applied additions before appending. Preserve existing author history. For a new tracked log, set its `base` to the pinned source catalog and initialize an empty `operations` array. When creating a workspace from the public DesignX source, initialize it with that source’s pinned catalog and index. [Operation format](../DX-command/designx-dataset-release/references/protocol.md#record-format)

   ```bash
   python3 ../DX-command/designx-dataset-release/scripts/operations.py \
     --input "$library/operations.json" --entries "$entries_file" --output "$staged_log"
   ```

   Pass all additions applied together in one JSON array so they share a round and UTC operation time. The helper gives each new addition a stable UUID `event_id`. Keep it for retries. The first personal push records `published_at` separately. Use `--at` for a known effective time. Verify the staged log and replace the local log against the same source state. Report created or reused template IDs and their local paths.

Templates with English assessment summaries can be evaluated and recommended for review. Their metadata sets `generation_ready` to `false` until full English design instructions are available.

For a full legacy-library migration, first preview and then apply:

`python3 scripts/reclassify_subjects.py --library "$DESIGNX_ROOT"`

`python3 scripts/reclassify_subjects.py --library "$DESIGNX_ROOT" --apply`

The migration creates a ZIP backup and JSONL before/after audit under `.taxonomy-migrations/subject-v5/` in the library root, refreshes generated Template Skills, and rebuilds the catalog. It preserves authored design instructions.

For a Landingfolio import or repair, use one OCR sample per source site and propagate that service evidence to the site's Landing, Pricing, Login, Signup, About, and error-page variants. Preview and then apply:

`python3 scripts/reclassify_landingfolio.py --source <landingfolio_catalog> --library "$DESIGNX_ROOT"`

`python3 scripts/reclassify_landingfolio.py --source <landingfolio_catalog> --library "$DESIGNX_ROOT" --apply`

This migration must report zero vendor-pattern Subjects, zero non-semantic Subjects, and zero leaves over 10. It writes a text-only ZIP backup and a JSONL before/after audit under `.taxonomy-migrations/landingfolio-service-subject-v1/` in the library root, updates affected metadata and Template Skills, rewrites Landingfolio candidate records, prunes obsolete Subject vocabulary, and rebuilds the catalog. Re-run the preview after apply; `changed_templates` must be `0`.

Use `scripts/rebuild_catalog_facets.py --library "$DESIGNX_ROOT"` to preview a catalog rebuild from metadata, then add `--apply`. Use `scripts/refine_domain.py` only when a broad Domain itself is wrong; refine detailed distinctions primarily through Subject.

## Retrieve

Choose the catalog once per recommendation list. Honor an explicitly requested catalog as a source while keeping downloads and preference state at the paths above. Otherwise, prefer `DESIGNX_ROOT/catalog.json` and its matching sibling `search-index.sqlite3`. A local catalog with accessible template metadata also supports retrieval without the SQLite index.

**Check the checkout's cache before contacting Hugging Face.** If the library catalog is unavailable, look under `$DESIGNX_ROOT/.designx-cache/` on the library host for a revision with a readable `catalog.json` and a matching `search-index.sqlite3`. Use the full commit recorded with the current recommendation list or supplied for the task when present. Otherwise, select a usable cached revision and take the full commit from its directory name. Search a usable cached pair directly, without querying the latest revision or downloading the pair again. Resolve a revision online only when the required revision cannot be identified locally, no usable cached revision is available for a new search, or the user requests a refresh. For a remotely named library, use its existing connection to inspect the cache on that host.

For a cache miss in the [DesignX Hugging Face Dataset](https://huggingface.co/datasets/xiabs/DesignX), use the `hf` CLI and `HfApi` from `huggingface_hub`. Query `main` only when a new, unpinned revision is needed:

```bash
HF_REVISION="$(python3 -c 'from huggingface_hub import HfApi; print(HfApi().dataset_info("xiabs/DesignX", revision="main").sha)')"
```

Set `RETRIEVAL_ROOT="$DESIGNX_ROOT/.designx-cache/$HF_REVISION"` using the selected full commit. Keep the files adjacent and preserve their original bytes so the index can validate the catalog SHA-256. Pass only the missing or invalid filenames to `hf download xiabs/DesignX <files> --repo-type dataset --revision "$HF_REVISION" --local-dir "$RETRIEVAL_ROOT"`. For a catalog and index that disagree, repair and verify the pair against that commit. Before downloading a missing file, reuse an available verified copy from the same commit by transferring it into the checkout. If a network download is necessary and the library host cannot reach Hugging Face, stage the missing files in a connected environment, transfer them into `RETRIEVAL_ROOT`, and verify them there before use. Temporary files in the calling workspace are only for transfer.

Set `CATALOG` to the selected catalog's absolute path and `CATALOG_ROOT` to its parent directory. For Hugging Face fallback, use `$RETRIEVAL_ROOT/catalog.json`. Pass the same `CATALOG` to every retrieval call for the list.

```bash
python3 scripts/search_catalog.py --catalog "$CATALOG" \
  --type "Poster" --scenario "E-commerce & Retail Marketing" \
  --purpose "Product Promotion & Sales" --domain "Consumer Electronics" \
  --subject "Apple iPhone" --visual-style "Modern" --color-palette "Blue" \
  --query "feature comparison" --limit 20
```

Use relevant Type and Scenario as early filters on a large catalog. The search script uses a sibling `search-index.sqlite3` when it matches the selected catalog. Repeat `--visual-style` or `--color-palette` for OR matching. Omit filters to search descendants. A broad Subject filter also matches refined Subject children recorded under that family.

For candidates in the comparison batch and any explicitly selected template, first reuse complete extracted folders, including `SKILL.en.md`, `metadata.json`, and the ordered reference assets. For each incomplete or missing folder, use a valid ZIP already in `RETRIEVAL_ROOT/bundles/` when available. Gather the remaining ZIP paths (`bundles/<template-id>.zip`) into the `BUNDLE_FILES` shell array. Run the batch download when the array contains at least one path. For a result from a local catalog, check cached revision catalogs for the same template ID and relative path before resolving a revision online.

```bash
if ((${#BUNDLE_FILES[@]} > 0)); then
  hf download xiabs/DesignX "${BUNDLE_FILES[@]}" --repo-type dataset \
    --revision "$HF_REVISION" --local-dir "$RETRIEVAL_ROOT"
fi
```

Check that the ZIP entries belong under the returned `items/<type>/<template-id>/` path. With the downloaded catalog, unpack into `RETRIEVAL_ROOT` so the extracted path resolves relative to `catalog.json`. With a different local catalog, keep a copy of that catalog and unpack the template in `RETRIEVAL_ROOT/local-catalogs/<local-catalog-sha256>/` so each cache has the matching catalog and template paths. Verify the extracted files, including a readable `SKILL.en.md`, valid `metadata.json`, and every ordered `reference_assets` entry. Once verified, delete the corresponding ZIP and its temporary transfer copies. When a complete extracted template already matches a leftover ZIP, delete that ZIP without extracting it again. Reuse the verified extracted folder for preview, preference recording, and generation.

## Recommend 10 ranked templates

Resolve a confirmed option against the numbered list for the current brief. If it could refer to multiple lists or templates, ask which template the user means. For an exact Template Skill path or ID supplied as the desired choice, use the catalog indicated by the path, the request, or the previous recommendation. For a standalone ID without a catalog in context, use the default catalog. Inspect the chosen references and record the confirmed choice as described below.

1. Identify the communication goal, audience, required content and assets, format, aspect ratio, and page count. Map the brief to the catalog's canonical Type, Scenario, and Purpose so later choices can be summarized by context. [Research the brief](#research-the-brief) during recommendation when factual or visual source material affects template fit.
2. Build one comparison batch of 17 distinct candidates using the catalog and index. Start with `search_catalog.py --limit 20` and select the most relevant results based on the current brief. If there are fewer than 17 plausible candidates, broaden the search once with related labels or a larger limit. Use the available candidates if the broadened search still yields fewer than 17.
3. Retrieve the comparison batch together using [Retrieve](#retrieve). Reuse extracted folders in the checkout and download the missing ZIPs in one batch for extraction into the checkout's retrieval cache. Read each candidate's `metadata.json` and make a labeled contact sheet from the extracted reference images. For multi-page templates, include representative pages that show the layouts the brief needs. Compare composition, headline area, and space for the actual copy across the sheet. Open individual reference images when details affect the ranking. Resolve each `reference_assets` entry relative to the template's `assets/` folder. For image generation, require a readable `SKILL.en.md` and exclude templates whose metadata sets `generation_ready` to `false` or `rendering_method` to `python`. Use these criteria and save the full reading of the selected `SKILL.en.md` for generation.

   - **Layout.** Check the grid, alignment, reading order, focal points, and placement of text and images. Match those roles to the content the user needs to communicate.
   - **Information density.** Check the amount and grouping of information, whitespace, and how easily the design can be scanned at the intended size.
   - **Text capacity.** Check whether there is readable space for the actual headline, body copy, labels, data, and any required text. Account for the language, line breaks, and the space needed for fixed copy.
   - **Typography.** Compare the hierarchy of titles, body text, and labels, along with type treatment, size, weight, spacing, and contrast in the reference. Name an exact font family only when confirmed by the template or source material.
   - **Imagery.** Check the role, scale, crop, and placement of photos, illustrations, icons, or charts. Make sure the user's material can fit those slots and play the intended role.
   - **Style and color.** Check whether the visual language and palette fit the audience, purpose, and brand requirements.
   - **Aesthetic quality.** Assess the composition as a whole. Look for balanced proportions, deliberate focal points, a coherent rhythm, and consistent treatment of spacing, color, type, and images. Judge whether the reference's visual appeal can carry over to the user's content.
   - **Functional fit.** Assess whether the intended audience can find the key information, understand relationships, and take the intended action. Check the relevant tasks in the actual medium, such as recognizing event details on a poster, comparing values on a slide, or locating the primary control in an interface.

4. Rank the comparison batch from the contact sheet and metadata using only the current brief. Put templates that satisfy the requirements first and rank by category and subject fit, functional fit, aesthetic quality, and adaptation effort. Identify which templates are full matches and lock the first 6 distinct recommendations before reading any preference summary.
5. Choose the remaining 4 recommendations from the same comparison batch using the preference workflow below. Fill gaps with the next best verified matches for the brief. Present the 10 recommendations in ranked order and label the recommendation previews with the corresponding numbers. For each entry, give its name, path or ID, and a reason grounded in the reference. Label its basis as current brief only or current brief plus confirmed preferences. For a near match, identify its gap and required adaptation. Mark the first entry as the **best recommendation** and explain its aesthetic quality and functional fit. If the comparison batch yields fewer than 10 eligible templates after screening, show the verified options and explain the shortfall.
6. End the recommendation turn and wait for the user to choose. After an explicit choice, invoke the preference Skill to update the store. If generation was requested, adapt the chosen template to the brief and follow [GPT-image-only generation](#gpt-image-only-generation).

For a multi-page deliverable, judge coverage across the planned pages when choosing one template. Choose each output page's layout from the selected template's `SKILL.en.md`.

### Apply preferences to the shared pool

After finalizing the current-brief ranking, read the summary once for the brief's Type, Scenario, and Purpose. Skip the read when the user asks for request-only recommendations.

```bash
python3 "$PREFERENCE_SKILL_DIR/scripts/preference_memory.py" --db "$PREFERENCE_DB" read \
  --type "$BRIEF_TYPE" --scenario "$BRIEF_SCENARIO" --purpose "$BRIEF_PURPOSE"
```

Reuse the observed features from visual review. For each candidate, pass `visual_style` from `metadata.visual_styles`, `color_palette` from `metadata.color_palettes`, and `layout` from `metadata.structure.forms` when available. Add verified visual features under the same keys used by the preference Skill. Use equivalent known labels where the source actually supports them.

Pass one JSON object on stdin to `python3 scripts/compose_recommendations.py`. Set `request_ranked` to the independent ranking with the six locked choices first. Each row has `id` (the catalog path), `full_match` (a boolean), and optional `traits` (a mapping from facet names to lists of labels). Set `preference_eligible` to `false` for a candidate whose adaptation would be impractical or materially heavier than other options at the same fit level. Set `preference_summary` to the output from the read command.

The composer preserves the first 6 current-brief choices and uses the next 4 slots for distinct, eligible candidates with positive evidence from confirmed history. Rank the history-based candidates by fit tier first and then by preference score. The score uses the strongest matching historical label in each facet plus the count for the exact template. An adaptable near match may fill a history-based slot when there are too few full matches with positive history. Keep full matches ahead of near matches in the displayed list. Fill unused preference slots from the current-brief ranking. Omit `preference_summary` when the user requests current-brief-only recommendations or no summary is available. Use `request_count`, `preference_count`, and each entry's `basis` and `preference_evidence` to report the actual split and reasons.

### Update memory after the user chooses

Keep the catalog path, its parent directory, the Hugging Face revision when used, the numbered result-to-path mapping, brief context, and verified visual traits with the recommendation turn. Use the current request turn ID or generate one UUID for the list so later replies such as “use option 3” refer to a stable selection event. When the user makes a confirmed choice, load `SKILL.md` in `PREFERENCE_SKILL_DIR` and run its record command on the library host. Pass `--db "$PREFERENCE_DB"` and use `--library` for the folder containing the selected catalog and resolved template. Pass the catalog-relative template path and saved observations before proceeding with any requested generation. A best recommendation is the agent's proposal until the user confirms it.

## Research the brief

When the brief or retrieved Template Skill calls for online research, search for current, relevant facts and use image search when visual sources would help achieve the user's goal. Look for assets such as official logos, press photos, product images, or location photos. Inspect the image on its source page and verify that it depicts the right subject and version. Prefer the organization’s own brand or press materials, the original publisher, or another authoritative source. Keep the source link and follow any applicable usage and attribution terms when incorporating an asset.

Use the images to verify and describe visual details in the prompt. When the actual image would materially improve fidelity or is meant to appear in the result, supply it as a subject reference or source asset. For example, use an official brand mark to guide the rendering of the logo in a company introduction, and check the result against the source.

## GPT-image-only generation

Start generation only after the user explicitly selects the template to use.

Resolve the selected template directory using [Retrieve](#retrieve). Read its `metadata.json` and complete `SKILL.en.md`. If `SKILL.en.md` is unreadable or `generation_ready` is `false`, report that the template lacks full English design instructions and stop the image-generation workflow. For Python plot templates, use the archived plotting procedure when the user asks for a reproducible plot. For image templates, use `SKILL.en.md` as the sole source for the template's design instructions. Build each prompt from those instructions and the current brief, including relevant findings from [Research the brief](#research-the-brief).

Use archived template reference images only for retrieval, evaluation, and previews. Keep them out of generation prompts and image inputs, including images already shown in the conversation. When the user requests an edit to an existing image, identify that image as the edit target. Specify the role of each additional subject reference or source asset in the prompt.

1. Check whether `OPENAI_API_KEY` is non-empty without exposing it.
2. If present, use `IMAGEGEN_CLI` with `gpt-image-2`. Use `generate` for text-only generation and `edit` with `--image` for each image input. See the [bundled CLI reference](../imagegen/references/cli.md).
3. Otherwise use Codex built-in GPT-image. Pass only the prompt for text-only generation. When supplying images, pass the selected files or conversation images using the tool's supported reference inputs.
4. Inspect every generated visual at its intended viewing size against the selected template's design instructions and the user's brief. Check aspect ratio, layout and hierarchy, required text and its legibility, and the fidelity of key imagery. Correct any problems with GPT Image and recheck before delivery.
5. Produce the final visual with GPT Image. Check any incorporated logos and other identity-sensitive details against their source images.
6. For PPTX or PDF, generate every visual page with GPT-image and only package the unchanged pages.
7. If exact plotted values or editable chart geometry are required, stop after template retrieval and explain the incompatibility.

## Python plot archival mode

Python plot templates may preserve an existing reproducible plot even though final template-guided visual generation is GPT-image-only.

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
`Banner` because its source tags include roll-up stand / 易拉宝. Use `Banner` for an
actual strip advertisement, web banner, or promotional carousel placement supported
by content/context. A wide canvas alone does not establish Banner either.

## Template directory identifiers

New archives use `items/<type-slug>/tpl-<asset-sha256-first20>/`. Order the reference images as recorded in `reference_assets` and compute SHA-256 from each file's bytes. Encode `{"images":[...],"schema":"designx-assets-v1"}` as UTF-8 JSON with sorted object keys and compact separators, preserving the image array order, and hash the encoded bytes with SHA-256. Store the full asset digest in `metadata.json` and use its first 20 lowercase hexadecimal characters for the directory ID. Image filenames and taxonomy labels are independent of the asset digest. Use each full image SHA-256 for individual image comparisons.

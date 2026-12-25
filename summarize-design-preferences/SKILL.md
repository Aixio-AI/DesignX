---
name: summarize-design-preferences
description: Record confirmed DesignX choices with the alternatives actually shown, summarize visual preferences and use context and recency to personalize reviewed template recommendations.
---

# Summarize Design Preferences

For every reply, use the user's requested reply language or their current [conversation language](../skills/designx/SKILL.md#conversation-language). Explain preference patterns in that language while preserving the catalog keys and recorded values.

Use the current brief's canonical Type, Scenario and Purpose from the catalog used by retrieval. Keep that context even when the user chose a template from a neighboring category. For a direct choice without a brief, use the selected template's catalog context. A preference read needs only the private database. Recording a choice can use a local template or the selected library's existing `catalog.json` and `search-index.sqlite3`. Skip cloning, synchronization and asset downloads for preference work alone.

Use the same private database for ranking, recording and reading. On a trusted local host the default is `.designx-state/preferences.sqlite3` under the DesignX checkout. A host can set `DESIGNX_PREFERENCE_DB` to the user's private file or pass `--db "PREFERENCE_DB"` to each command. A change to `--library` changes the template source only.

If the request also changes the author library and writes its `operations.json`, use the `designx-dataset-release` Skill for that change. Number applied batches consecutively from 1 within each log. Every entry in a batch shares that integer `round` and records a UTC `timestamp`. A retry preserves the batch's round. [ModelScope operation format](../DX-ms-command/designx-dataset-release/references/file-formats.md#operationsjson) · [Hugging Face operation format](../DX-hf-command/designx-dataset-release/references/file-formats.md#operationsjson)

## Host capabilities

Follow [the host capability rules](../skills/designx/SKILL.md#host-capabilities) with any model or framework. Use the checkout's Python interpreter from this Skill folder. Pass each argument separately, substituting the actual value for each uppercase placeholder. The command emits UTF-8 JSON. Record preferences only on a host with authorized private storage. If a read-only bridge, unavailable storage or a failed permission check prevents this, continue with current-brief recommendations and disclose any unsaved choice. Keep credentials and the database out of hosted model requests.

Before saving a recommendation input, round or selection file, run `python ../dx preferences init-state` from this Skill directory with the same database settings. It creates the private directory if missing (default `.designx-state/`). Use the returned `state_dir` for these files. If initialization fails, use stdin and stdout without writing files.

## Apply preferences to a new request

After the agent has reviewed candidates against the brief and locked the first six, use [the ranking input format](../classify-design-figure/references/personalized-ranking.md#example-input). Run this command from this Skill directory. It only reads local preferences.

```text
python ../dx recommend --input "RANKING_JSON"
```

Compare layout, typography, palette and the other verified features across distinct template IDs. The ten strongest context matches carry the most weight. Other history has limited influence. Recent decisions count more, with a default 90-day half-life. Override it per request with `--half-life-days DAYS`. Shared or required features give no preference bonus. Use up to four personal picks within the same fit tier. For a request-only ranking, add `--request-only`. Keep the returned `selection` privately with this round until the user chooses.

## Record a confirmed choice

1. Resolve the user's explicit choice against the current numbered list or the exact template the user specified. Keep the original catalog-relative `skill_path` and library root. Clarify ambiguous choices before recording. As soon as the choice is clear, record it independently of downloading or generating a design.
2. The script prefers the local `metadata.json` and `SKILL.en.md`. If either is missing, it reads style, palette and layout tags from the matching index after checking the catalog, index and exact selected path. A conflicting local ID, invalid index or missing entry cannot supply a new indexed choice. If recording fails, tell the user the choice was not saved. Never substitute a similar template. Add extra traits only when verified in the preview or source images, or explicitly identified by the user. Reuse equivalent labels from the summary and omit uncertain visual details.
3. Record the choice once. Use the trusted user message ID when the harness provides one. Otherwise, reuse the recommendation list's stable ID together with the chosen template ID. For a direct choice with neither ID available, create a UUID once for this selection and keep it with the tool result for retries. If an ID contains characters outside letters, numbers, and `._:/-`, use its SHA-256 hex digest as the event ID.
4. For a confirmed recommendation, pass the [composer's `selection` object](../classify-design-figure/references/personalized-ranking.md#compose-and-confirm) as UTF-8 JSON on stdin to the command below. Use only the chosen round. Verify `context` is from the original brief and `shown` lists only templates actually displayed, in order, including the chosen path exactly once. Keep both actions out. Use `--selection "FILE"` for a private file instead. A displayed option alone never triggers a write.

```text
python ../dx preferences --library "CATALOG_ROOT" record --event-id "SELECTION_EVENT_ID" --template-path "SELECTED_TEMPLATE_PATH" --selection -
```

For a direct choice with no displayed alternatives, use the command below with confirmed observations only. For richer context use `--selection` with just `context` and no `shown`. Never fabricate alternatives.

```text
python ../dx preferences --library "CATALOG_ROOT" record --event-id "SELECTION_EVENT_ID" --type "BRIEF_TYPE" --scenario "BRIEF_SCENARIO" --purpose "BRIEF_PURPOSE" --template-path "SELECTED_TEMPLATE_PATH" --trait "layout=side_by_side_comparison" --trait "imagery=large product photo"
```

Repeat `--trait` as needed for `visual_style`, `color_palette`, `layout`, `typography`, `imagery`, `information_density`, or `text_capacity`. The traits in the command are examples. Replace them with observations for the actual selection.

Set `CATALOG_ROOT` to the parent of the selected `catalog.json`, normally the checkout root. For an already resolved local template, use the root containing its `items/` tree. Pass the exact `items/<type>/<template-id>` path as `SELECTED_TEMPLATE_PATH`. Keep `PREFERENCE_DB` fixed for the user even when the source is a different catalog or a cached copy.

An explicit acceptance of a suggested template counts as a choice. Suggestions, previews, rejected candidates, and automatic generation choices do not count. Retries of the same event ID do not increase the count.

The same private transaction saves the choice, its original UTC time, verified features and the actual displayed comparison set. It refreshes lifetime summaries for exact Type, Scenario and Purpose, the same Type and Scenario, and the same Type. Exclude the brief's `forced_facets` from learned preferences. Use only observations available on both sides of a comparison. Extra tags verified after selection cannot create a difference between two identical previews. A retry preserves the original timestamp. Retrieve the full template separately for generation.

## Read the summary for a new brief

When the user asks about preferences, distinguish lifetime counts from the time-weighted evidence used in ranking.

```text
python ../dx preferences read --type "BRIEF_TYPE" --scenario "BRIEF_SCENARIO" --purpose "BRIEF_PURPOSE"
```

Read the exact summary first, then the same scenario within the type, then the same type. The output includes lifetime `selection_count`, valid observations per facet in `facet_counts`, template counts and trait counts. Use this command for summaries and older clients. For [personalized ranking](../classify-design-figure/references/personalized-ranking.md#scoring-and-time), the composer reads the private cases directly. It discounts older choices with a configurable 90-day half-life. The original history remains intact. Earlier databases need no manual migration.

Keep the personal state directory out of shared copies, releases and uploads. In multi-user deployments pass the authenticated user's private state path as `--db`. Keep structured design observations, IDs, positions, selection times and summaries on the local host. Never include user prompts, private copy or image files in the preference record. With no history, return an empty summary.

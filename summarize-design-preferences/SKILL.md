---
name: summarize-design-preferences
description: Record confirmed DesignX template choices and summarize recurring visual preferences by design scenario. Use when a user selects a DesignX template or classify-design-figure needs preference evidence for a new brief.
---

# Summarize Design Preferences

For every reply, use the user's requested reply language or their current [conversation language](../skills/designx/SKILL.md#conversation-language). Explain preference patterns in that language while preserving the catalog keys and recorded values.

Use the current brief's canonical Type, Scenario, and Purpose from the catalog used by retrieval. For the default library, use the checkout root's `catalog.json` alongside its `search-index.sqlite3` and `operations.json`. Use the existing records, or follow the calling retrieval workflow to initialize missing records at the root. When a template from a neighboring catalog category is selected, use the brief's context to record that choice. For a direct template choice with no applicable brief, use the template's own catalog context.

Set `PREFERENCE_DB` to the absolute path of `.designx-state/preferences.sqlite3` under the DesignX library root, or reuse that path from the calling Skill.

If the request also changes the author library and writes its `operations.json`, use the `designx-dataset-release` Skill for that change. Number applied batches consecutively from 1 within each log. Every entry in a batch shares that integer `round` and records a UTC `timestamp`. A retry preserves the batch's round. [ModelScope operation format](../DX-ms-command/designx-dataset-release/references/file-formats.md#operationsjson) · [Hugging Face operation format](../DX-hf-command/designx-dataset-release/references/file-formats.md#operationsjson)

## Host capabilities

Follow [the host capability rules](../skills/designx/SKILL.md#host-capabilities) with any model or framework. Use the checkout's Python interpreter from this Skill folder. Pass each argument separately, substituting the actual value for each uppercase placeholder. The command emits UTF-8 JSON. Record preferences only on a host with authorized private storage. If a read-only bridge, unavailable storage or a failed permission check prevents this, continue with current-brief recommendations and disclose any unsaved choice. Keep credentials and the database out of hosted model requests.

## Record a confirmed choice

1. Resolve the user's explicit choice to the exact catalog-relative template path and the library directory containing the resolved `items/` tree. For numbered replies, use the corresponding recommendation list. For the default catalog the library directory is the checkout root. For a direct choice, locate the exact template in the library identified by the user or path. If the choice is ambiguous, clarify it before recording.
2. Reuse the selected template's metadata and visual observations from retrieval. For a DesignX template provided directly by the user, read `metadata.json` and inspect its `reference_assets` under that template's `assets/` directory in the listed order. The script reads the template's catalog style, palette, and layout tags. Add only features you can verify in the reference or that the user explicitly identifies in their selection. Use stable, concrete labels such as `side_by_side_comparison`, `large product photo`, and `large sans-serif headline`. Reuse an equivalent preference label already in the summary. Leave uncertain features out.
3. Record the choice once. Use the trusted user message ID when the harness provides one. Otherwise, reuse the recommendation list's stable ID together with the chosen template ID. For a direct choice with neither ID available, create a UUID once for this selection and keep it with the tool result for retries. If an ID contains characters outside letters, numbers, and `._:/-`, use its SHA-256 hex digest as the event ID.

```text
python scripts/preference_memory.py --db "PREFERENCE_DB" --library "CATALOG_ROOT" record --event-id "SELECTION_EVENT_ID" --type "BRIEF_TYPE" --scenario "BRIEF_SCENARIO" --purpose "BRIEF_PURPOSE" --template-path "SELECTED_TEMPLATE_PATH" --trait "layout=side_by_side_comparison" --trait "imagery=large product photo"
```

Repeat `--trait` as needed for `visual_style`, `color_palette`, `layout`, `typography`, `imagery`, `information_density`, or `text_capacity`. The traits in the command are examples. Replace them with observations for the actual selection.

Set `CATALOG_ROOT` to the directory containing the chosen template's `items/` tree. Use the catalog-relative path as `SELECTED_TEMPLATE_PATH`.

An explicit acceptance of a suggested template counts as a choice. Suggestions, previews, rejected candidates, and automatic generation choices do not count. Retries of the same event ID do not increase the count.

## Read the summary for a new brief

```text
python scripts/preference_memory.py --db "PREFERENCE_DB" read --type "BRIEF_TYPE" --scenario "BRIEF_SCENARIO" --purpose "BRIEF_PURPOSE"
```

The script counts distinct selection events for the exact Type, Scenario, and Purpose. If that scope has no selections, it uses the same Type and Scenario. It returns the scope used, number of confirmed selections, and counts per selected template and per observed visual trait. Repeated references to one trait count once within a selection. A single choice is one observation, and recurring selections provide stronger evidence.

Keep the personal state directory out of shared or uploaded copies of the library. For a deployment serving multiple people, pass the authenticated user's private state path as `--db`. Store only the context, chosen template, and verified traits. A read with no history returns an empty summary.

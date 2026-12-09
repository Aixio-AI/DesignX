---
name: designx
description: Use the DesignX template library to find design references, archive templates, generate from a chosen template, and submit or review updates. Route DesignX dx commands to the dataset command Skill. Also use for DesignX preference summaries.
---

# DesignX

## Locate the checkout

Use the first applicable location:

1. The DesignX checkout path the user gives, on the host they specify. When it is inaccessible, report that path and the blocked operation.
2. The current project or a parent directory containing both `classify-design-figure/SKILL.md` and `DX-command/designx-dataset-release/scripts/fetch_catalog.py`.
3. The installed library at `${XDG_DATA_HOME:-$HOME/.local/share}/designx/checkout` on macOS or Linux. Use the same two files to verify the checkout.

If the checkout is missing, the setup command in an authenticated GitHub CLI session is:

```bash
designx_data="${XDG_DATA_HOME:-$HOME/.local/share}/designx"
mkdir -p "$designx_data"
gh repo clone JIA-Lab-research/DesignX "$designx_data/checkout"
```

Use the checkout for workflow scripts, template archives, caches, and preference state. The installed copy of this Skill is the entry point. Read the workflow file from the selected checkout, and resolve its relative paths on that same host.

Use the selected checkout's `.venv/bin/python` and `.venv/bin/hf` when available. The workflows use Python 3.11 or later, Pillow for image handling, and Hugging Face tooling for Hub operations.

## Choose the workflow

When a workflow writes an author’s local or personal Dataset `operations.json`, number applied batches consecutively from 1 within that log. Every entry in a batch shares that integer `round` and records a UTC `timestamp`. A retry preserves the batch's round. Use the workflow's operation helper and the checkout's `DX-command/designx-dataset-release/references/file-formats.md`.

- **Run a `dx` library command** — open `DX-command/commands/SKILL.md` and follow the relevant entry in its command reference. That reference routes author contributions and maintainer review to their independent Skills.
- **Find or archive a template** — use `classify-design-figure/SKILL.md`, including for `dx add` in chat. Show the requested number of suitable recommendations and wait for the user's choice before generating. When archiving a reference, that workflow calls `rewrite-reverse-image-prompt/SKILL.md` for the template prompt.
- **Write or repair a template prompt** — use `rewrite-reverse-image-prompt/SKILL.md`.
- **Generate or edit a DesignX image** — follow the selected template's instructions and the generation section of `classify-design-figure/SKILL.md`. For a standalone image task explicitly using DesignX, open `imagegen/SKILL.md` from the checkout. Where the built-in GPT Image tool is unavailable, use the bundled CLI when requested or confirmed and `OPENAI_API_KEY` is configured. If rendering is unavailable, provide the adapted template prompt and name the missing capability.
- **Record a confirmed choice or summarize preferences** — use `summarize-design-preferences/SKILL.md`.
- **Sync official updates into the workspace** — use `DX-command/SyncLocalFromOfficial/SKILL.md` to update the local catalog and search index and sync the contributor’s existing personal Dataset when available.
- **Sync official updates into a personal fork** — use `DX-command/commands/sync-upstream/SKILL.md` to update the personal Dataset’s catalog and search index from official `main` while keeping the personal operation log.
- **Publish or submit author changes** — use `DX-command/commands/pull/SKILL.md` to merge the existing personal Dataset’s records locally, `DX-command/commands/push/SKILL.md` for complete personal template packages through `dx push`, or `DX-command/commands/submit/SKILL.md` for an official Discussion. Check the requested workspace for valid `catalog.json`, `search-index.sqlite3`, and `operations.json` first. When present, publish that workspace directly with `dx push`, including first-time creation of the personal Dataset. For a combined request such as “给我合并到主线上 <DesignX checkout path>”, follow `DX-command/SyncForkFromLocal/SKILL.md` through submission for review.
- **Initialize or maintain an author library** — use `DX-command/designx-dataset-release/SKILL.md` for requested library maintenance or initialization of a workspace without the required records.
- **Review a submitted change as a maintainer** — use `DX-command/review-designx-submission/SKILL.md` when that workflow is present in the selected checkout. Ask for a checkout containing it if the file is missing. For a maintainer’s request to merge a Discussion, follow `DX-command/commands/merge/SKILL.md`. Store verified official update records and review decisions in the private review Dataset selected by that workflow.

---
name: designx
description: Search the DesignX template library for new design briefs, recommend visual references, and generate after the user chooses a template. Also use for archiving templates, summarizing preferences, routing dx commands, submitting library updates, and reviewing and merging submissions.
---

# DesignX

## Retrieve a template before generating

For any new design requested with DesignX, follow the selected checkout's [catalog search and template retrieval](../../classify-design-figure/SKILL.md#retrieve). **Search the complete selected catalog and rank by fit regardless of download status.** Reuse verified local files for each candidate and fetch missing files on demand from its recorded source. Review the reference images and present ranked recommendations before the user selects a template for generation.

If the user already names an exact template ID or path, retrieve that template directly. Once the template is known, read its complete `SKILL.en.md` and use its design instructions to adapt the brief before invoking image generation. If retrieval yields no usable template, report the result and stop before generation.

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

Keep working library records at the selected checkout root as `./catalog.json`, `./search-index.sqlite3`, and `./operations.json`. An exact template already downloaded can be retrieved without these records. When a workflow requires missing records, follow the checkout's [`dx clone`](../../DX-command/commands/clone/SKILL.md) workflow, which reuses verified local records before downloading.

Use the selected checkout's `.venv/bin/python` and `.venv/bin/hf` when available. The workflows use Python 3.11 or later, Pillow for image handling, and Hugging Face tooling for Hub operations.

For workflows that need a Hugging Face account, use the checkout’s [access-token login instructions](../../DX-command/commands/SKILL.md#sign-in-to-hugging-face).

## Choose the workflow

When a workflow writes an author’s local or personal Dataset `operations.json`, number applied batches consecutively from 1 within that log. Every entry in a batch shares that integer `round` and records a UTC `timestamp`. A retry preserves the batch's round. Use the workflow's operation helper and the checkout's `DX-command/designx-dataset-release/references/file-formats.md`.

- **Run a `dx` library command** — open `DX-command/commands/SKILL.md` and follow the relevant entry in its command reference. That reference routes author contributions and maintainer review to their corresponding Skills.
- **Find or archive a template** — use `classify-design-figure/SKILL.md`, including for `dx add` in chat. When archiving a reference, that workflow calls `rewrite-reverse-image-prompt/SKILL.md` for the template prompt.
- **Write or repair a template prompt** — use `rewrite-reverse-image-prompt/SKILL.md`.
- **Render a DesignX design** — after completing template selection and reading the template Skill, follow [template-guided image generation](../../classify-design-figure/SKILL.md#template-guided-image-generation), which uses the [imagegen provider selection](../../imagegen/SKILL.md#choose-the-image-provider). If rendering is unavailable, provide the adapted template prompt and name the missing capability.
- **Edit an existing image directly** — for edits to an existing image, use `imagegen/SKILL.md` unless the user requests a template-based redesign.
- **Record a confirmed choice or summarize preferences** — use `summarize-design-preferences/SKILL.md`.
- **Sync official updates into the workspace** — use `DX-command/SyncLocalFromOfficial/SKILL.md` to update the local catalog and search index and sync the contributor’s existing personal Dataset when available.
- **Sync official updates into a personal fork** — use `DX-command/commands/sync-upstream/SKILL.md` to update the personal Dataset’s catalog and search index from official `main` while keeping the personal operation log.
- **Publish or submit author changes** — use `DX-command/commands/pull/SKILL.md` to merge the existing personal Dataset’s records locally, `DX-command/commands/push/SKILL.md` for complete personal template packages through `dx push`, or `DX-command/commands/submit/SKILL.md` for an official Discussion. Check the requested workspace for valid `catalog.json`, `search-index.sqlite3`, and `operations.json` first. When present, publish that workspace directly with `dx push`, including first-time creation of the personal Dataset. For a combined request such as “给我合并到主线上 <DesignX checkout path>”, follow `DX-command/SyncForkFromLocal/SKILL.md` through submission for review.
- **Initialize or maintain an author library** — use `DX-command/designx-dataset-release/SKILL.md` for requested library maintenance or initialization of a workspace without the required records.
- **Review and merge a submitted change as a maintainer** — use `DX-command/commands/merge/SKILL.md` for `dx merge`, its alias `dx review`, and requests such as `审核一下 <Discussion URL>`. Show the autosaving private image checklist bundled with the merge Skill. The maintainer’s confirmation authorizes recording the choices, validating and repairing the accepted templates as needed, and publishing the templates that pass to `main` in `xiabs/DesignX`. Store verified official update records and review decisions in the private review Dataset. Ask for a checkout containing the workflow if it is missing.

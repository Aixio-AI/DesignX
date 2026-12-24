---
name: ms-clone
description: ModelScope. Use for dx clone or a request to initialize a local workspace from the official DesignX catalog and search index or restore the three author records from a personal Dataset.
---

# dx clone

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Run `python dx --platform ms clone` to initialize `catalog.json`, `search-index.sqlite3`, and `operations.json` directly in the selected DesignX checkout root. On Windows run `.\.venv\Scripts\python.exe DX-ms-command/commands/dx clone` from that root. On macOS and Linux you can also run `.venv/bin/python DX-ms-command/commands/dx clone`.

Repeating the command on a valid workspace reuses its files. For recovery, use the repository, subfolder and revision in `.designx/catalog-source.json` even if all three root files are missing. A personal Dataset needs its own three records. If its pinned revision is unavailable, stop and leave the marker intact. Only reuse an official cache for the matching official source. Create an empty author log with the pinned official base only if `operations.json` is absent. Preserve an existing log byte for byte.

Use `--directory` for a different local destination. Use `--source` for a different Dataset ID or a ModelScope Dataset URL. Use `https://www.modelscope.cn/datasets/<owner>/<dataset>/files?revision=<sha>&path=<folder>` for a pinned subfolder. Omit `&path=<folder>` for the root. If the selected source requires sign-in, follow the [ModelScope access-token login](../SKILL.md#sign-in-to-modelscope).

```text
python dx --platform ms clone
python dx --platform ms clone --directory "./workspace" --source "account/dataset"
```

The command validates the catalog and search index together and records the pinned revision and `platform` value `ms` in `.designx/catalog-source.json`. It preserves an existing local author log and stops when replacing a different catalog, index or source would be necessary. Report the destination and source revision from the result.

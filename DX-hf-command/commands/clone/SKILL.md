---
name: clone
description: Use for dx clone or a request to initialize a local workspace from the official DesignX catalog and search index or restore the three author records from a personal Dataset.
---

# dx clone

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Run `python dx --platform hf clone` to initialize `catalog.json`, `search-index.sqlite3`, and `operations.json` directly in the selected DesignX checkout root. On Windows run `.\.venv\Scripts\python.exe DX-hf-command/commands/dx clone` from that root. On macOS and Linux you can also run `.venv/bin/python DX-hf-command/commands/dx clone`.

For sharded repositories, install the matching [repository shard manifest](../../designx-dataset-release/references/file-formats.md#repository-shard-manifest) beside the catalog. The official filename is `AIXIO-DesignX-shards.json`. Keep personal files such as `alice-DesignX-dev-shards.json` separate.

Repeating the command on a valid workspace reuses those files. When records are missing, reuse a verified cached pair only for the exact official revision recorded in the workspace or pinned with `--source`. If no matching cache is available, download the missing official files from one pinned revision. Create an empty author log with the pinned base only if `./operations.json` is absent. Preserve an existing log byte for byte, including when the catalog or index needs to be restored. For an explicitly selected personal Dataset, restore its own three records from one revision.

Use `--directory` for a different local destination. Use `--source` for a different Dataset ID or a Hub Dataset tree URL that selects a revision or subfolder. If the selected source requires sign-in, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face).

```text
python dx --platform hf clone
python dx --platform hf clone --directory "./workspace" --source "account/dataset"
```

The command validates the catalog and search index together and records the pinned revision in `.designx/catalog-source.json`. It preserves an existing local author log and stops when replacing a different catalog, index or source would be necessary. Report the destination and source revision from the result.

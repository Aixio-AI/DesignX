---
name: ms-sync-local-from-official
description: ModelScope (魔搭). Handle template updates in any language (更新模板库, テンプレートを更新). Preview and sync official DesignX templates into a local workspace or the contributor's existing DesignX-dev Dataset, preserving author changes.
---

# SyncLocalFromOfficial

For every reply, use the user's requested reply language or their current [conversation language](../../skills/designx/SKILL.md#conversation-language). Localize the preview, approval options, conflicts and outcome. Preserve the actual workspace, Dataset ID and revisions. Follow the [host capabilities](../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Use this workflow for [xiabin/DesignX](https://www.modelscope.cn/datasets/xiabin/DesignX) template updates, either directly or as part of a combined update. Run commands from the selected DesignX checkout. Use its Python environment (`.venv/Scripts/python.exe` on Windows, `.venv/bin/python` on macOS/Linux). Default the template workspace to this checkout unless the user supplies another path.

## Preview and confirm

Reuse an incoming preview for the selected workspace. Otherwise run [the preview helper](scripts/preview.py) once. Use `--scope local` for a local-only request, `--scope personal` for a personal-only request and `--scope both` for a combined check.

```text
python DX-ms-command/SyncLocalFromOfficial/scripts/preview.py --directory "WORKSPACE" --scope both
```

- For `local`, report the workspace, baseline, `source.revision`, template counts in `added`, `changed` and `removed`, and filenames in `updated`. Explain any first initialization. Template assets remain on demand.
- For `personal`, show `repo_id`, current `revision`, `upstream_revision` and changed `files`. Use the existing login and the workspace's saved `.designx/modelscope/repo.json` if present. Otherwise preview `<account>/DesignX-dev`. Skip a missing, inaccessible or incompatible personal Dataset. Never create a Dataset or request a login during an automatic check.
- Offer only targets in `available`. A failed preview blocks only that target. Distinguish unavailable and current destinations. If the Hub revisions differ, refresh the preview before proposing a joint sync.

In a combined update, include these differences in the caller's single question. When invoked directly, summarize changes and ask once which targets to update. Wait for a choice. A local approval covers only the local library. Require explicit approval for a write to the named personal Dataset. For a preview-only request or a skipped update, stop before applying.

## Apply approved updates

Use the exact approved targets, workspace and full revisions from the preview. If these were supplied by the caller, proceed without a second prompt. If a revision, account or workspace has changed, preview again and obtain approval for the revised plan. Keep local preferences and caches out of remote updates.

### Sync the local workspace

```text
python DX-ms-command/commands/dx sync-local --directory "WORKSPACE" --expected-upstream OFFICIAL_SHA
```

Use `local.source.revision` for `OFFICIAL_SHA`. Verify the returned workspace, revision and changed files. For a verified manual baseline, preview with `sync-local --dry-run --base-revision BASE_SHA` and preserve that argument during application.

Merge the latest official `catalog.json` and `search-index.sqlite3` with the workspace’s current records using the previously integrated official revision as the common base. Keep local additions and the local author’s `operations.json`. An empty workspace starts from the official snapshot and gets its own empty author log. For an imported workspace whose common base cannot be determined, use `--base-revision` with the verified full official commit SHA.

Match templates by template ID. When the workspace and official catalog independently add the same ID with differing records, compare the full digest of the original reference images in page order. Fetch only the bundles needed for that comparison. A verified match keeps one workspace entry and its matching search document. Report a hash mismatch, evidence that cannot be verified, or incompatible edits to the same template as a conflict. Install the merged catalog and matching index together after validation.

### Sync the existing personal Dataset

Use `personal.repo_id`, `personal.upstream_revision` and `personal.revision` from the approved preview. Follow [the personal upstream merge](../commands/sync-upstream/SKILL.md) to preserve personal additions and the author log. Verify the resulting commit and files.

```text
python DX-ms-command/commands/dx sync-upstream --repo "USER/DesignX-dev" --expected-upstream OFFICIAL_SHA --expected-head PERSONAL_SHA
```

Report each requested destination's outcome and revision separately. If a write may already have committed, verify the remote state before retrying.

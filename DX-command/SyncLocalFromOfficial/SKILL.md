---
name: sync-local-from-official
description: Bring the official DesignX catalog and search index into a local workspace, preserve author changes, and update the contributor's existing personal Dataset when available.
---

# SyncLocalFromOfficial

Use this workflow when asked to bring updates from `xiabs/DesignX` into a DesignX workspace. Run the checkout's launcher against the selected workspace. Its root contains `catalog.json`, `search-index.sqlite3`, and `operations.json`. The launcher defaults to the DesignX checkout root. Public catalog and index updates can be downloaded anonymously.

## Sync the local workspace

```bash
./dx sync-local
./dx sync-local --directory ./workspace
./dx sync-local --dry-run
```

Merge the latest official `catalog.json` and `search-index.sqlite3` with the workspace’s current records using the previously integrated official revision as the common base. Keep local additions and the local author’s `operations.json`. An empty workspace starts from the official snapshot and gets its own empty author log. For an imported workspace whose common base cannot be determined, use `--base-revision` with the verified full official commit SHA.

Match templates by template ID. When the workspace and official catalog independently add the same ID with differing records, compare the full digest of the original reference images in page order. Fetch only the bundles needed for that comparison. A verified match keeps one workspace entry and its matching search document. Report a hash mismatch, evidence that cannot be verified, or incompatible edits to the same template as a conflict. Install the merged catalog and matching index together after validation.

## Sync the existing personal Dataset

After the local update, check the signed-in Hugging Face account and any personal Dataset already selected for this workspace. Use that account’s existing compatible `DesignX-dev` by default. When it exists and the user has write access, run the upstream sync for the same account. If no personal Dataset exists, the local update completes the workflow. If an expected Dataset is inaccessible, report the remote status separately. If sign-in is needed to update that Dataset, follow the [Hugging Face access-token login](../commands/SKILL.md#sign-in-to-hugging-face). [Personal upstream sync](../commands/sync-upstream/SKILL.md)

```bash
./dx sync-upstream --repo "$personal_repo"
```

When asked for a preview, use `--dry-run` for each applicable destination. Report the official revision, local result, and the personal Dataset result when applicable.

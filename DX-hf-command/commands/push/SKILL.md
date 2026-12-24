---
name: push
description: Use for dx push or a request to publish DesignX template ZIPs, WebP previews, browse indexes, and workspace records to the contributor's personal Hugging Face Dataset.
---

# dx push

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Publish an archived DesignX workspace or a prepared template package to the contributor’s personal Dataset. A bare `python dx --platform hf push` uses the checkout containing the launcher. Pass a different directory as a positional path or with `--directory`. The default destination is the configured personal Dataset or `<signed-in-user>/DesignX-dev`.

```text
python dx --platform hf push
python dx --platform hf push --directory ./workspace --repo alice/DesignX-dev
python dx --platform hf push "STAGING_DIR" --repo "AUTHOR_REPO" --expected-parent "PERSONAL_SHA"
```

For a private personal Dataset, use `python dx --platform hf push --repo alice/DesignX-dev --private`. This requires a private destination and creates a missing Dataset as private. Keep private packages and their manifest out of public submissions.

## Prepare the package

Check that the Python environment running `dx push` can import `pyarrow.parquet` before publication. If needed, install it with `python -m pip install pyarrow` in that environment. Ordinary template searches do not need PyArrow.

For a locally authored template, keep its complete archive together. The packager compares the rebuilt ZIP with its published digest, including changes to `SKILL.en.md`, metadata, plotting code and example data. Keep the template ID when the reference images are unchanged. For searchable changes, update the matching SQLite document too.

Use the requested local workspace as the source when it has valid `catalog.json`, `search-index.sqlite3`, and `operations.json`. For archived templates, packaging uses the existing records and template files. Initialize records from a source only for a requested setup or when building a library that lacks the required records.

1. Check the contributor’s account with `hf auth whoami`. When sign-in is needed, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face) with an account that can write to the destination. For a missing personal Dataset, `dx push` creates the destination and publishes the complete local workspace package to it. Ask before saving the destination for reuse. With permission, save only the repo ID and optional folder in the workspace’s `.designx/huggingface/repo.json`.
2. Pass an archived workspace to package its templates automatically. If the user provided raw files, [archive them locally](../../../classify-design-figure/SKILL.md#archive-and-maintain) first. For a prepared package, follow the [Dataset format](references/dataset-format.md).
3. For an existing personal Dataset with updates, reconcile the workspace using [dx pull](../pull/SKILL.md). Add each new template once by template ID to the merged `catalog.json`, and include its matching search document in `search-index.sqlite3`. Publish the resulting records, `operations.json`, each new template’s ZIP and full set of WebP previews, and all three browse indexes in the same commit. Verify that the published index covers every catalog path. Reuse verified assets for existing browse rows. Keep inherited entries in the catalog. Resolve their files through the local upstream manifest. Retain the existing Dataset card. For `dx submit`, keep the complete root indexes and log. The opening post lists the IDs to review.

## Publish and verify

New Hugging Face inventories use [numbered shards](../../designx-dataset-release/references/file-formats.md#repository-shard-manifest). Read the destination’s `<owner>-<dataset>-shards.json` at the pinned parent, falling back to legacy `shards.json`. Verify `repo_id`. Store the verified personal manifest beside the local catalog and keep other repositories’ manifests out of the upload. Keep prior assignments, append new IDs, and publish the manifest and shard indexes alongside the root records. A logged removal retires its position. If a shard becomes empty, remove its five generated indexes and retain the hosted assets. Existing flat personal inventories continue using flat paths. An incomplete numbered package needs its original manifest before publication.

When preparing a package based on existing destination records, pass the full commit SHA with `--expected-parent`. For `dx submit`, pass `--path .` to publish at the personal Dataset root. Use `--prior-folder` for a known earlier publication folder when recovering the first publication time of existing events. The option can be repeated.

The command checks the signed-in owner, prepares the operation log, and publishes against the pinned parent. It preserves verified event IDs and their original operation and first publication times. After a concurrent change, reconcile the package against the latest personal revision before retrying. After a timeout, check whether the package already reached the personal Dataset. Return the verified commit URL with the destination folder when applicable. Use [dx submit](../submit/SKILL.md) when the author asks to open an official Discussion.

For an explicitly requested Git publication, run the ledger preparation on the staging copy before committing. [Git ledger preparation](references/dataset-format.md#prepare-the-operation-log-for-git) · [Git commit and push](../../designx-dataset-release/references/hugging-face-git.md#stage-commit-and-push)

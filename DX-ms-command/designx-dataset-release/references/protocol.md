# DesignX Catalog and Release Protocol

## Source and Catalog

1. Keep `catalog.json`, `search-index.sqlite3`, and `operations.json` at the selected workspace root. The default workspace is the DesignX checkout. Reuse valid existing records for local maintenance and publication. With all three valid records, proceed through [dx push](../../commands/push/SKILL.md) for an authorized personal publication.
2. When establishing a new workspace or following a requested upstream sync, use the author's supplied source. Use [AIXIO/DesignX-MS](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS) as the default upstream reference. Use [dx clone](../../commands/clone/SKILL.md) for initialization from a Dataset, preferring a verified local copy before downloading missing records and creating the empty author log for a new official seed. Accept an explicit catalog file when the user supplies one.
3. Keep the recorded source repository, catalog path, and full commit SHA for inherited records. Fetch a specific template asset from its recorded path and revision when the requested task requires it.

For a single-catalog read use [fetch_catalog.py](../scripts/fetch_catalog.py) with `--directory` and `--source`. The selected ModelScope Dataset defaults to `AIXIO/DesignX-MS` on `master`. Record the pinned commit and workspace platform `ms`. For a full local initialization, use `python DX-ms-command/commands/dx clone` to retrieve the matching SQLite index too. If a file is unavailable, report its exact path and revision.

## Template Access

Honor the saved mode or an explicit user choice. At the first request for template assets without a choice, offer both modes and recommend online, on-demand retrieval. The disk space needed for a full local copy depends on the selected version.

- **Download as needed** (`on-demand`, recommended). Search the catalog with its matching SQLite index when available. Fetch only the missing files needed for the task from ModelScope at their pinned revisions. Reuse assets cached at the same revision to keep repeat searches fast and limit disk use.
- **Download templates locally** (`local`). After the user chooses this mode, fetch the templates in scope into the local cache for offline use. For a large download, estimate its size from the selected `bytes` values in `browse/templates.json` and any additional files before fetching.

Save the chosen mode in `.designx/access.json` in the author's workspace, for example `{"mode": "on-demand"}`. Use it in later sessions until the user changes it. Keep the preference and the `.designx-cache/modelscope/` cache local. Catalog-only work can proceed while the choice is pending.

The access mode applies to inherited templates. In either mode, newly added author templates live in the author's working `items/` directory.

For a selected template, use `python dx retrieve TEMPLATE_ID` from the checkout. Check verified local files and caches, then the configured personal ModelScope Dev Dataset, then the official ModelScope Dataset. Use each repository's own pinned revision and catalog directory, honoring per-item pins within that repository. A logical `items/<type>/<template_id>/` directory is inside the ZIP. The bundle path is `bundles/<template_id>.zip`, relative to the selected Dataset folder. For each search candidate selected for review, use the [browse row](file-formats.md#all-three-browse-indexes) from the pinned source folder. Use `pages` as the image count and fetch missing previews in order, starting at `previews/<template_id>/001.webp`. Treat a legacy `previews/<template_id>.webp` as page 1 only. Check ZIP size, SHA-256 and member paths before extraction. Keep sources, credentials and cache paths specific to ModelScope throughout the request.

Run the [single-file helper](../scripts/fetch_file.py) from the DesignX root. Substitute the approved source, full ModelScope commit SHA, exact repository-relative path and required output location. For an official bundle, use the `sha256` from its browse row as `bundle_sha256`.

```text
python DX-ms-command/designx-dataset-release/scripts/fetch_file.py --source AIXIO/DesignX-MS --revision "SHA" --file "bundles/TEMPLATE_ID.zip" --output "WORKSPACE/.designx-cache/modelscope/SHA/bundles/TEMPLATE_ID.zip" --sha256 "BUNDLE_SHA256"
```

For multiple files group requests by source and SHA. For an explicit bulk request, use the [ModelScope CLI](https://github.com/modelscope/modelscope_hub) with a pinned revision and the selected paths. Always supply at least one file or a matching include pattern unless the user chose a full snapshot. Keep the destination inside the selected revision's cache.

```text
ms-hub --endpoint https://www.modelscope.cn download "REPO_ID" "FILE_PATH" --repo-type dataset --revision "SHA" --local-dir "WORKSPACE/.designx-cache/modelscope/SHA"
```

## Record Format

The public DesignX source provides `catalog.json` and `search-index.sqlite3` for synchronization. Initialize a new author workspace with its own `operations.json` based on the pinned catalog. Official update records are stored in the private review Dataset. [Maintainer review store](../../commands/merge/SKILL.md#private-review-dataset) Continue an author's existing filenames and operation log format when these are already in use. Write JSON as UTF-8 and keep paths relative to their source repository.

Record the source repository, catalog path, and commit SHA once for inherited entries. Keep each added asset's origin and path in the catalog when it differs from that baseline. Reuse the catalog's provenance fields, or use an optional `_meta.designx_item_sources` map keyed by item ID. This lets a reader resolve the assets using the catalog alone. The author can still keep the detailed edit history in `operations.json`.

Store a new author template in `items/<type>/<template_id>/`, with images under `assets/`. Record its path relative to the author's workspace. When the author publishes that folder alongside the catalog, use the same path at the author Dataset revision that contains the catalog. Preserve pinned source links for inherited templates.

Append each applied addition or deletion to the author's operation document. Every new event has a stable `event_id`, the template ID, logical path and `timestamp` of the applied change. The first successful push to a personal destination supplies `published_at`. Store timestamps as UTC RFC 3339 strings at second precision, such as `2026-12-08T12:30:00Z`. Preserve existing rows and their timestamps. A legacy row without a timestamp is readable. Use confirmed historical evidence for any separately authorized backfill. See the required fields and time rules in [File formats](file-formats.md#operationsjson).

For the standard JSON log, prepare a JSON array with the entries of one applied batch in `changes_file`. The helper assigns each new event its own UUID and gives all entries applied in a batch the same next `round` and UTC `timestamp`. Reuse an existing event’s ID for a retry. Keep `published_at` absent during local staging. The first batch starts at 1. Stage distinct applied batches separately. Pass the existing operation log as `operations_before`. If the author is starting a log, first create that input with the pinned `base` and an empty `operations` array. Run from the DesignX root and write the result beside the staged catalog.

```text
python DX-ms-command/designx-dataset-release/scripts/operations.py --input "OPERATIONS_BEFORE" --entries "CHANGES_FILE" --output "STAGING_DIR/operations.json"
```

The helper uses the current UTC time for one applied batch. Pass `--at` with the known offset-aware timestamp of an already applied edit, and stage separate batches if edits took effect at different times. Validate the staged catalog and log together before replacing the working records or publishing. When the author has an existing alternative ledger format, keep its schema and include each new applied operation's UTC timestamp in that format.

## Publishing a Release

For an authorized personal publication, use `dx push` with the existing author workspace. Publish the archived author templates and changed catalog, indexes, and operation document together, using the same relative paths. Preserve links to inherited assets in their original Dataset. Use a guarded commit based on the expected destination HEAD. If it moved, inspect the new state and replay the approved edits without replacing unrelated changes. [Release files](file-formats.md)

For a Git-based release, verify the destination branch still points to the expected parent before pushing the validated Dataset commit. [ModelScope Git workflow](modelscope-git.md#stage-commit-and-push)

Existing release workflows can also store a tag and `.designx/latest.json` pointing to the verified release SHA. Maintain `release.json`, `inventory.jsonl`, `changes.jsonl`, and a passing `iteration.json` when the destination already uses this format or the user requests a formal release. Keep prior releases available. A rollback can publish restored content as a new release.

## Issue submissions

When asked to submit, follow the [submission workflow](../../commands/submit/SKILL.md) to post the pinned personal Dataset root URL and eligible template IDs to [DesignX Issues](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/feedback). The reviewer follows that link to the author's operation document, verifies the listed IDs at that revision, and presents only those changes for selection. The maintainer publishes verified, approved content to the official Dataset and records the applied updates in the private review store. [Template proposal review](template-proposals.md)

## Reading and Syncing Releases

Compare the working catalog with the selected baseline. For personal synchronization, compare the author operation history as well. For a pinned release that already provides an inventory, use the requested entries or compare the inventories for an exact path difference. Follow the saved [template access mode](#template-access) for the new revision. Reuse verified local files and retain the current working state when a requested file fails validation.

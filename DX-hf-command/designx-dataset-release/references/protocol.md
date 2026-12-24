# DesignX Catalog and Release Protocol

## Source and Catalog

1. Keep `catalog.json`, `search-index.sqlite3`, and `operations.json` at the selected workspace root. The default workspace is the DesignX checkout. Reuse valid existing records for local maintenance and publication. With all three valid records, proceed through [dx push](../../commands/push/SKILL.md) for an authorized personal publication.
2. When establishing a new workspace or following a requested upstream sync, use the author's supplied source. Use [AIXIO/DesignX](https://huggingface.co/datasets/AIXIO/DesignX) as the default upstream reference. Use [dx clone](../../commands/clone/SKILL.md) for initialization from a Dataset, preferring a verified local copy before downloading missing records and creating the empty author log for a new official seed. Accept an explicit catalog file when the user supplies one.
3. Keep the recorded source repository, catalog path, and full commit SHA for inherited records. Fetch a specific template asset from its recorded path and revision when the requested task requires it.

For a requested single-catalog read from Hugging Face, resolve the branch or tag to its commit SHA and fetch the selected path with `hf_hub_download(repo_id, filename=catalog_path, repo_type="dataset", revision=sha)`. If the record is unavailable, report the exact file and revision. [Fixed-revision downloads](https://huggingface.co/docs/huggingface_hub/en/guides/download#from-specific-version)

## Template Access

Honor the saved mode or an explicit user choice. At the first request for template assets without a choice, offer both modes and recommend online, on-demand retrieval. A full library download can require about 1 TB of local disk space, depending on the revision and scope.

- **Download as needed** (`on-demand`, recommended). Search the catalog with its matching SQLite index when available. Fetch only the missing files needed for the task from Hugging Face at their pinned revisions. Reuse assets cached at the same revision to keep repeat searches fast and limit disk use.
- **Download templates locally** (`local`). After the user chooses this mode, fetch the templates in scope into the local cache for offline use. For a large download, use the Hub dry run to estimate the download size before fetching.

Save the chosen mode in `.designx/access.json` in the author's workspace, for example `{"mode": "on-demand"}`. Use it in later sessions until the user changes it. Keep the preference and the `.designx/assets/` cache local. Catalog-only work can proceed while the choice is pending.

The access mode applies to inherited templates. In either mode, newly added author templates live in the author's working `items/` directory.

After search, use `python dx retrieve TEMPLATE_ID` from the checkout for a full template. Check verified local files first, including the revision cache. Try the configured Dev Dataset next, then the official Dataset. Use the workspace's `.designx/sync-base.json` for the personal revision and `.designx/upstream-source.json` for the upstream revision when available. Use each repository’s local shard manifest to locate the ID. Apply its asset revision and any local folder prefix before reading the shard browse row. Resolve an unpinned configured Dataset to a single commit before reading its files.

Look up the template ID in each source folder's [browse index](file-formats.md#all-three-browse-indexes). Use `pages` as the image count and fetch missing previews in order from the directory of the row's `preview` file. Use the row's `download` path for the ZIP. Preserve a `shards/<shard>/` prefix exactly once. A catalog pinned inside a shard already supplies that directory. A different repository may use a different shard or flat paths. Treat a legacy `previews/<template_id>.webp` as page 1 only. Group local-mode downloads by repository and SHA when the catalog includes multiple sources. A shared `items/**` filter works when the entire `items/` tree in that source is in scope.

These commands use a pinned Dataset revision and the same cache for local and on-demand access. `item_dir` is an exact repository-relative template directory from the catalog, such as `items/poster/tpl-0123456789abcdef0123`. Use a single explicit path when only one file is needed. [Hugging Face download guide](https://huggingface.co/docs/huggingface_hub/en/guides/download#filter-files-to-download)

```text
hf download "REPO_ID" "FILE_PATH" --repo-type dataset --revision "SHA" --cache-dir "WORKSPACE/.designx/assets"
hf download "REPO_ID" --repo-type dataset --revision "SHA" --include "ITEM_DIR/**" --cache-dir "WORKSPACE/.designx/assets"
```

## Record Format

The public DesignX source provides `catalog.json` and `search-index.sqlite3` for synchronization. Initialize a new author workspace with its own `operations.json` based on the pinned catalog. Official update records are stored in the private review Dataset. [Maintainer review store](../../commands/merge/SKILL.md#private-review-dataset) Continue an author's existing filenames and operation log format when these are already in use. Write JSON as UTF-8 and keep paths relative to their source repository.

Record the source repository, catalog path, and commit SHA once for inherited entries. Keep placements and the asset revision in a [repository shard manifest](file-formats.md#repository-shard-manifest) beside the library records. Search uses the catalog and SQLite independently of those files. The author can still keep the detailed edit history in `operations.json`.

Store a new author template in `items/<type>/<template_id>/`, with images under `assets/`. Record its path relative to the author's workspace. When the author publishes that folder alongside the catalog, use the same path at the author Dataset revision that contains the catalog. Preserve pinned source links for inherited templates.

Append each applied addition or deletion to the author's operation document. Every new event has a stable `event_id`, the template ID, logical path and `timestamp` of the applied change. The first successful push to a personal destination supplies `published_at`. Store timestamps as UTC RFC 3339 strings at second precision, such as `2026-12-08T12:30:00Z`. Preserve existing rows and their timestamps. A legacy row without a timestamp is readable. Use confirmed historical evidence for any separately authorized backfill. See the required fields and time rules in [File formats](file-formats.md#operationsjson).

For the standard JSON log, prepare a JSON array with the entries of one applied batch in `changes_file`. The helper assigns each new event its own UUID and gives all entries applied in a batch the same next `round` and UTC `timestamp`. Reuse an existing event’s ID for a retry. Keep `published_at` absent during local staging. The first batch starts at 1. Stage distinct applied batches separately. Pass the existing operation log as `operations_before`. If the author is starting a log, first create that input with the pinned `base` and an empty `operations` array. Run from the DesignX root and write the result beside the staged catalog.

```text
python DX-hf-command/designx-dataset-release/scripts/operations.py --input "OPERATIONS_BEFORE" --entries "CHANGES_FILE" --output "STAGING_DIR/operations.json"
```

The helper uses the current UTC time for one applied batch. Pass `--at` with the known offset-aware timestamp of an already applied edit, and stage separate batches if edits took effect at different times. Validate the staged catalog and log together before replacing the working records or publishing. When the author has an existing alternative ledger format, keep its schema and include each new applied operation's UTC timestamp in that format.

## Publishing a Release

For the official Dataset, use [stage_release.py](../scripts/stage_release.py) with a complete merged catalog, its matching search index and the local archives for added or changed templates. Obtain `AIXIO-DesignX-shards.json` (or historical `shards.json`) and `browse/templates.json` from the same pinned parent in `PREVIOUS`. Use new folders for `STAGE` and `ROOT_FILES`. The helper operates offline.

```text
python DX-hf-command/designx-dataset-release/scripts/stage_release.py stage --workspace "MERGED" --previous "PREVIOUS" --output "STAGE"
python DX-hf-command/designx-dataset-release/scripts/stage_release.py check --directory "STAGE" --indexes-only
```

Existing positions come from the [shard manifest](file-formats.md#repository-shard-manifest). Use `--initial` in place of `--previous` only for a new inventory. Use `--refresh ID` to repack an existing template after a prompt or metadata edit and `--retire ID` for a confirmed ID removed from the merged catalog. Repeat either flag as needed. Staging checks the generated assets and reuses unchanged browse rows. The full `check` without `--indexes-only` requires a complete local release with all ZIPs and WebPs.

For an authorized release, publish the staged `shards/` changes first. Keep each template and its pages together and publish the shard indexes after the assets or in the same guarded commit. Remove the five obsolete index files when an entire shard is retired. Verify the committed paths, sizes and hashes, including reused assets, and record the verified commit SHA in the root manifest.

```text
python DX-hf-command/designx-dataset-release/scripts/stage_release.py bind --directory "STAGE" --assets-revision "ASSETS_SHA" --output "ROOT_FILES"
```

Publish `ROOT_FILES` against `ASSETS_SHA`. Preserve the existing Dataset card and storage rules. Verify the root manifest, browse tables, asset revision, catalog and SQLite hash at the resulting commit. Exclude `operations.json` from every official release, including the initial seed. Cloning creates a local author log from the pinned official revision. Reconcile a moved branch before retrying either step. The final root commit identifies the release in the private ledger.

For a migration of legacy covers in the official Dataset, run `python DX-hf-command/designx-dataset-release/scripts/migrate_previews.py --revision "FULL_SHA" --output "STAGING"` from the checkout. The default run only stages the numbered WebPs and three browse indexes. After authorization for the official migration, repeat with `--publish` to replace the corresponding flat covers in a single guarded commit on `AIXIO/DesignX` main. The script verifies the committed paths and hashes. The catalog, SQLite search index and ZIPs remain unchanged.

For an authorized personal publication, use `dx push` with the existing author workspace. Publish the archived author templates and changed catalog, indexes, and operation document together, using the same relative paths. Preserve links to inherited assets in their original Dataset. Use a guarded commit based on the expected destination HEAD. If it moved, inspect the new state and replay the approved edits without replacing unrelated changes. [Release files](file-formats.md) · [Hugging Face commit API](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api#huggingface_hub.HfApi.create_commit)

For a Git-based release, verify the destination branch still points to the expected parent before pushing the validated Dataset commit. [Hugging Face Git workflow](hugging-face-git.md#stage-commit-and-push)

Existing release workflows can also store a tag and `.designx/latest.json` pointing to the verified release SHA. Maintain `release.json`, `inventory.jsonl`, `changes.jsonl`, and a passing `iteration.json` when the destination already uses this format or the user requests a formal release. Keep prior releases available. A rollback can publish restored content as a new release.

## Discussion Submissions

When asked to submit, post the pinned personal Dataset root URL and eligible template IDs to [DesignX Discussions](https://huggingface.co/datasets/AIXIO/DesignX/discussions). The reviewer follows that link to the author's operation document, verifies the listed IDs at that revision, and presents only those changes for selection. The maintainer publishes verified, approved content to the official Dataset and records the applied updates in the private review store. [Template proposal review](template-proposals.md)

## Reading and Syncing Releases

Compare the working catalog with the selected baseline. For personal synchronization, compare the author operation history as well. For a pinned release that already provides an inventory, use the requested entries or compare the inventories for an exact path difference. Follow the saved [template access mode](#template-access) for the new revision. Reuse verified local files and retain the current working state when a requested file fails validation.

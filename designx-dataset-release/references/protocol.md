# DesignX Catalog and Release Protocol

## Source and Catalog

1. Use the author's supplied Hugging Face Dataset or directory URL. Use [xiabs/DesignX](https://huggingface.co/datasets/xiabs/DesignX) when the author supplies no URL. Accept an explicit catalog file as the baseline when the user provides one.
2. Resolve the chosen Hugging Face branch or tag to its commit SHA. Fetch only `catalog.json` from the selected directory and revision. Use the record path the author specifies if it differs. If the record is unavailable, report the exact missing file and revision. Use `hf_hub_download(repo_id, filename=catalog_path, repo_type="dataset", revision=sha)` for the single-file read. [Fixed-revision downloads](https://huggingface.co/docs/huggingface_hub/en/guides/download#from-specific-version)
3. Create the author's working copy from that record, or continue the existing working catalog and operation history. Retain the source repository, catalog path, and full commit SHA where future readers can recover them. Fetch a specific asset by its recorded path and revision when a task requires it.

From the Skill directory, use the single-record helper when starting a workspace. Omit `--source` for `xiabs/DesignX`. An existing catalog is reused. Use `--record` only when the selected directory uses a different catalog filename or path.

```bash
python3 scripts/fetch_catalog.py --directory work/catalog
python3 scripts/fetch_catalog.py --directory work/author-catalog --source https://huggingface.co/datasets/alice/designx-items
```

## Template Access

On first use, offer two choices unless the user already specified one.

- **Download templates locally** (`local`). Fetch the templates in scope into a dedicated cache after the user selects this option. Local copies make repeated use faster and take up disk space. For a large download, use the Hub dry run to check the size before fetching.
- **Download as needed** (`on-demand`). Start with the catalog alone. Search its IDs, categories, or paths and fetch only the files for the selected template from Hugging Face. Reuse assets already cached at the matching revision.

Save the chosen mode in `.designx/access.json` in the author's workspace, for example `{"mode": "on-demand"}`. Use it in later sessions until the user changes it. Keep the preference and the `.designx/assets/` cache local. Catalog-only work can proceed while the choice is pending.

The access mode applies to inherited templates. In either mode, newly added author templates live in the author's working `items/` directory.

For each template, prefer its recorded repository, commit SHA, and asset path. Use the pinned catalog source for inherited entries without an override. Search the selected catalog before fetching assets. Group local-mode downloads by repository and SHA when the catalog includes multiple sources, and fetch the paths represented in the catalog from each source. A shared `items/**` filter works when the entire `items/` tree in that source is in scope.

These commands use a pinned Dataset revision and the same cache for local and on-demand access. `item_dir` is an exact repository-relative template directory from the catalog, such as `items/poster/tpl-0123456789abcdef0123`. Use a single explicit path when only one file is needed. [Hugging Face download guide](https://huggingface.co/docs/huggingface_hub/en/guides/download#filter-files-to-download)

```bash
hf download "$repo_id" "$file_path" --repo-type dataset --revision "$sha" --cache-dir "$workspace/.designx/assets"
hf download "$repo_id" --repo-type dataset --revision "$sha" --include "$item_dir/**" --cache-dir "$workspace/.designx/assets"
```

## Record Format

Keep the existing catalog structure. Use `catalog.json` and `operations.json` for a newly initialized workspace. Continue an author's existing filenames and operation log format when these are already in use. Write JSON as UTF-8 and keep paths relative to their source repository.

Record the source repository, catalog path, and commit SHA once for inherited entries. Keep each added asset's origin and path in the catalog when it differs from that baseline. Reuse the catalog's provenance fields, or use an optional `_meta.designx_item_sources` map keyed by item ID. This lets a reader resolve the assets using the catalog alone. The author can still keep the detailed edit history in `operations.json`.

Store a new author template in `items/<type>/<template_id>/`, with images under `assets/`. Record its path relative to the author's workspace. When the author publishes that folder alongside the catalog, use the same path at the author Dataset revision that contains the catalog. Preserve pinned source links for inherited templates.

Append each requested addition or deletion to the author's operation document, identifying the item ID and change. The catalog reflects the author's current selection. The operation document retains the history. For a new JSON operation log, a small `base` object and an ordered `operations` array are sufficient. Here is a compatible example.

```json
{
  "base": {
    "repo_id": "xiabs/DesignX",
    "revision": "1111111111111111111111111111111111111111",
    "catalog_path": "catalog.json"
  },
  "operations": [
    {"op": "delete", "item_id": "tpl-0123456789abcdef0123"}
  ]
}
```

## Publishing a Release

Publish to the author's own Dataset when requested and authorized. Commit the new author template folders and the changed catalog and operation document together, using the same relative paths. Preserve links to inherited assets in their original Dataset. Use a guarded commit based on the expected destination HEAD. If it moved, inspect the new state and replay the approved edits without replacing unrelated changes. [Hugging Face commit API](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api#huggingface_hub.HfApi.create_commit)

Existing release workflows can also store a tag and `.designx/latest.json` pointing to the verified release SHA. Maintain `release.json`, `inventory.jsonl`, `changes.jsonl`, and a passing `iteration.json` when the destination already uses this format or the user requests a formal release. Keep prior releases available. A rollback can publish restored content as a new release.

## Discussion Submissions

When asked to submit, post the author's dataset or directory link to [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions). The reviewer follows that link to the author's operation document, pins the reviewed revision, and presents changes for selection. Writing selected operations to the central Dataset requires the maintainer's authorization. [Template proposal review](template-proposals.md)

## Reading and Syncing Releases

Compare the working catalog and operation history with the selected baseline. For a pinned release that already provides an inventory, use the requested entries or compare the inventories for an exact path difference. Follow the saved [template access mode](#template-access) for the new revision. Reuse verified local files and retain the current working state when a requested file fails validation.

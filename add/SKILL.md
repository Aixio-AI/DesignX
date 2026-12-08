---
name: add
description: Add templates to an author's DesignX catalog. When asked to update the main DesignX library or public directory, publish the additions to an author-owned Hugging Face Dataset and submit its link for merge review in xiabs/DesignX Discussions.
---

# Add Templates to a DesignX Catalog

Resolve the DesignX checkout root from the loaded `add/SKILL.md`. It is the parent of that Skill's `add/` directory on the same host. Resolve checkout-relative paths below from that root, regardless of the shell's current directory.

1. Use the author's Hugging Face Dataset or directory link when supplied. Otherwise use [xiabs/DesignX](https://huggingface.co/datasets/xiabs/DesignX) as the catalog source.
2. Reuse the author's existing catalog. On first use, fetch the catalog record, normally `catalog.json`, with `hf_hub_download` and `repo_type="dataset"`. Save an author-owned copy and keep the source repository, revision, and record path. If the catalog is missing, report the missing file.
3. Store each newly added template in the author's local `items/<type>/<template_id>/` folder, with its images in `assets/`. Add the relative path to the author's `catalog.json` and record the addition in `operations.json`. For a new DesignX item ID, use `tpl-` plus the first 20 characters of the SHA-256 of the ordered image-hash certificate `{"images":[...],"schema":"designx-assets-v1"}`, encoded as compact, sorted-key UTF-8 JSON.
4. When asked to publish to the author's Dataset, package the templates and records in the upload format below. Follow the merge workflow below when the user asks to update the main or public library or to submit to DesignX Discussions.

## Submit an Update to the Main DesignX Library

Treat requests to update the main library, main folder, or public directory as requests to submit the changes for review in `xiabs/DesignX`. An ordinary request to add a template ends with the author's local archive.

1. **Ask about existing Hugging Face access and the author Dataset first.** Check the conversation, existing CLI login, and this checkout's saved `.designx/huggingface/credentials.json` for a previously confirmed account, access token, and Dataset or folder. Ask the user in their language whether they have a Hugging Face access token and an existing author Dataset, or whether to use the recorded details. Reuse answers already given for this request. For missing credentials, ask whether the user can authenticate the CLI or make a token available as an `HF_TOKEN` secret. For the current run, use the existing CLI login or pass the token as `HF_TOKEN` in the subprocess environment.
2. **Use the confirmed author destination.** Reuse the user's existing Dataset or folder when available. Only after the initial check confirms that there is no author Dataset to reuse, create `<account>/DesignX-dev` under the user's authenticated Hugging Face account. Reuse that Dataset if it already exists. Use `hf auth whoami` to verify the active account. If the browser session is already signed in, it can create the fallback Dataset. The upload still requires an authenticated CLI with write access to that Dataset.
3. **Ask before saving credentials for future use.** Once the account and author Dataset are confirmed, explicitly ask the user in their language whether they want to save both the Hugging Face access token and Dataset ID under this DesignX checkout for future runs. Identify the Dataset and the relative save location without showing the token. Get an explicit yes before creating or updating this record. Publishing or signing in does not grant permission to save. If the user declines, use the available credentials for this run only. Until the user answers, leave the checkout's credential store untouched.

   On approval, save `account`, `access_token`, and the full `repo_id` (`account/dataset`) together in `.designx/huggingface/credentials.json` under the checkout root. Save the confirmed `repo_path` too if the author uses a subfolder. Restrict the credential directory to mode `0700` and save the file atomically with mode `0600`. In a Git checkout, add `/.designx/huggingface/` to the local Git exclude file and verify the credential file is untracked and ignored before saving. Keep the store out of staging directories, commits, uploads, and logs. When reusing a saved record, read the token without printing the file, pass it as `HF_TOKEN` to the upload process, and verify the account and target before uploading.
4. **Stage and upload the submission.** Reuse the author's existing catalog and operation history. Build and validate the Dataset format below in `staging_dir`, including the bundles, previews, and updated indexes. Upload the staged files together in one CLI commit. Set `author_repo` to the confirmed `account/dataset` ID and use `repo_path=.` for the Dataset root or the confirmed folder path. If the user specified a branch, pass it with `--revision`.

   ```bash
   # Run only when the author needs a new fallback Dataset.
   hf repos create "$author_repo" --repo-type dataset

   hf upload "$author_repo" "$staging_dir" "$repo_path" --repo-type dataset \
     --commit-message "Add DesignX templates for review"
   ```

5. **Verify the upload, then submit the merge request.** Check that the uploaded revision contains the records, indexes, previews, and bundles. Download the new ZIPs from that revision and verify their hashes and member paths against the staged files. Check that the maintainer can open the author Dataset or folder link. Use the commit-pinned URL when available. Post that URL as the entire body in [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions), with a title that identifies the proposed update. Check for an existing discussion for the same revision before retrying. The maintainer reads `operations.json` and locates each added template in its bundle.

   ```bash
   hf discussions create xiabs/DesignX --repo-type dataset \
     --title "Merge request: Add DesignX templates" --body "$submission_url"
   ```

   Return the uploaded revision link and the posted discussion link.

## Hugging Face Dataset Upload Format

Use the layout and file formats of the public [DesignX Dataset](https://huggingface.co/datasets/xiabs/DesignX). The author's upload adds `operations.json` for merge review. All paths below are relative to the author Dataset root or the submitted subfolder.

```text
catalog.json
search-index.sqlite3
operations.json
bundles/<template_id>.zip
previews/<template_id>.webp
browse/templates.json
browse/templates.json.gz
browse/templates.parquet
```

**Template bundle and preview.** Create one ZIP for each added template. The ZIP contains this tree, with the original archived image files and the complete English template instructions.

```text
items/<type-slug>/<template_id>/
  SKILL.en.md
  metadata.json
  assets/<reference-image>
  assets/<additional-reference-image>
```

- Use the same `tpl-<20 lowercase hex digits>` ID in the catalog, records, ZIP filename, preview filename, and ZIP member paths. Use a lowercase, hyphenated type slug. Keep the full `items/...` prefix inside the ZIP and publish the template files through their bundles.
- In `metadata.json`, use the archive schema version `"1.2"` for new templates. Keep the `id`, full ordered-asset `sha256`, and `sha256_schema: "designx-assets-v1"`. Store `reference_assets` as ordered filenames relative to `assets/` and include additional images only when the template has them. In the same order, record `image_geometry` entries with `asset`, `width`, `height`, `aspect_ratio`, and `orientation`. Retain the template's classification, search terms, layout, and available provenance. Preserve the original image bytes.
- Create one WebP preview from the first reference image. Fit it within 560 × 420 pixels while preserving the aspect ratio, as in the public release. Keep the preview outside the ZIP.

**Catalog and SQLite search index.** Write `catalog.json` as UTF-8 using DesignX schema `5.0`. Preserve the seven-level array tree in this order: Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette. Each leaf contains relative template folder paths such as `items/poster/tpl-0123456789abcdef0123`. Write a matching SQLite index with these tables:

```sql
CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID;
```

In `header`, set the value for key `schema_version` to `designx-search-index-v1` and the value for key `catalog_sha256` to the SHA-256 of the exact uploaded `catalog.json` bytes. Store one row per catalog path in `templates`. Its `document` is JSON with the template's search metadata: `visual_styles`, `color_palettes`, `subject_path`, `content_keywords`, `content`, `structure`, `style`, `aspect_ratios`, `aspect_ratio_keywords`, and `image_geometry`. Reuse matching search records from the pinned source index for inherited entries and add or update records for the author's changes.

**Browse indexes.** Write one row per template hosted in the author Dataset or submitted folder, including previous author-hosted entries. Sort rows by `type`, `title`, and `id`. Use the public dataset's field order and types:

- `id`, `title`, `type`, `scenario`, `purpose`, `domain`, `subject`, `style`, `palette`, and `orientation` are strings. Use the catalog labels for facets and use the Subject as `title`. Orientation is `portrait`, `landscape`, `square`, or `mixed` if pages have different orientations.
- `keywords` is a list of strings from the template's `content_keywords`, with duplicates removed. `preview` and `download` are strings pointing to `previews/<template_id>.webp` and `bundles/<template_id>.zip` relative to the uploaded folder.
- `bytes` is the exact ZIP size (Parquet `int64`), `pages` is the number of reference images (`int32`), `sha256` is the lowercase hexadecimal SHA-256 of the ZIP bytes, and `source_path` is the template's `items/<type-slug>/<template_id>` folder inside the ZIP. `sha256` and `source_path` are strings.

Store the rows as a UTF-8 JSON array in `browse/templates.json`. Gzip those exact bytes into `browse/templates.json.gz`. Write the same rows in the same field order to `browse/templates.parquet` with required (non-nullable) columns and Zstandard compression. For a new Dataset at the repo root, include a `README.md` Dataset card with this frontmatter. Preserve existing card settings and Hub-managed `.gitattributes` when updating an author repo.

```yaml
---
configs:
  - config_name: default
    data_files:
      - split: train
        path: browse/templates.parquet
---
```

**Merge record and inherited templates.** Keep the existing `operations.json` history and record new additions with the same `item_id` and logical `path` used in the catalog. For example:

```json
{
  "base": {
    "repo_id": "xiabs/DesignX",
    "revision": "<full source commit SHA>",
    "catalog_path": "catalog.json"
  },
  "operations": [
    {
      "op": "add",
      "item_id": "tpl-0123456789abcdef0123",
      "path": "items/poster/tpl-0123456789abcdef0123"
    }
  ]
}
```

The reviewer resolves each `add` to `bundles/<item_id>.zip` and opens the `path` inside it. Keep inherited templates in the author catalog with their original pinned source repository, revision, and catalog path in `_meta.designx_source` (`repo_id`, `revision`, `path`). Preserve any per-template source overrides. Reuse inherited assets at their source. The author browse indexes enumerate the files actually hosted by the author.

Before uploading, verify that the SQLite header hash matches the catalog and the index paths match the catalog leaves. Read back the three browse indexes and compare their rows. For each new template, verify that the operation, browse row, metadata ID, ZIP members, and preview all agree. Check ZIP integrity and compare the archive size and SHA-256 with the browse row.

## Choose Template Access on First Use

When the workspace has no saved choice, ask in the user's language whether they want a **local library** for faster repeat use with a larger download and disk footprint, or **on-demand access** for lower storage use. Honor a choice already given. Save `{"mode":"local"}` or `{"mode":"on-demand"}` in the workspace's private `.designx/access.json` and reuse it on later runs.

- **Local library**. After the user chooses it, download the referenced template assets to a dedicated local cache. Group requests by the source repository and pinned revision. Reuse existing assets and fetch only missing files on later runs.
- **On demand**. Start with the catalog only. Search the catalog for the requested type, tags, or item ID, then fetch only the matching templates from the recorded Hugging Face source. Use a fixed revision and exact filenames or a pattern for the chosen template directory. Keep the downloaded assets available for reuse.

While the choice is pending, continue with the catalog and any assets the user explicitly requests. Keep the preference and the `.designx/assets/` cache in the local workspace. The access mode controls inherited assets. In either mode, the author's additions live in `items/`.

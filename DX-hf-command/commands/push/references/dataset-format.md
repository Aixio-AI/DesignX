# Hugging Face Dataset Upload Format

The author package uses the public DesignX asset and index layout and includes its own `operations.json`. Preserve the existing personal log when uploading to an author Dataset. For `dx submit`, all paths are relative to the personal Dataset root. The opening post links the pinned root and lists the template IDs to review. [Public DesignX Dataset](https://huggingface.co/datasets/AIXIO/DesignX)

```text
catalog.json
search-index.sqlite3
operations.json
<owner>-<dataset>-shards.json
shards/<N>/bundles/<template_id>.zip
shards/<N>/previews/<template_id>/001.webp
shards/<N>/previews/<template_id>/002.webp  # if the template has a second image
shards/<N>/catalog.json
shards/<N>/search-index.sqlite3
shards/<N>/browse/templates.json
shards/<N>/browse/templates.json.gz
shards/<N>/browse/templates.parquet
browse/templates.json
browse/templates.json.gz
browse/templates.parquet
```

**Stable positions.** Use the [sequential shard manifest](../../../designx-dataset-release/references/file-formats.md#repository-shard-manifest) from the pinned personal destination. New personal inventories start at 1. Allocate in author operation order, up to 4,000 positions per shard. Keep existing positions through updates and leave deleted positions empty. Each shard catalog, SQLite file and browse table covers its hosted subset. Keep the author's history and the complete inherited catalog at the root. Existing flat personal inventories retain their layout.

**Template bundle and previews.** Create one ZIP for each added template. Use this ZIP layout for the original archived image files and the complete English template instructions.

```text
items/<type-slug>/<template_id>/
  SKILL.en.md
  metadata.json
  assets/<reference-image>
  assets/<additional-reference-image>
```

- Use the same `tpl-<20 lowercase hex digits>` ID in the catalog, records, ZIP filename, preview folder, and ZIP member paths. Use a lowercase, hyphenated type slug. Keep the full `items/...` prefix inside the ZIP and publish the template files through their bundles.
- In `metadata.json`, use the archive schema version `"1.2"` for new templates. Keep the `id`, full ordered-asset `sha256`, and `sha256_schema: "designx-assets-v1"`. Store `reference_assets` as ordered filenames relative to `assets/` and include additional images only when the template has them. In the same order, record `image_geometry` entries with `asset`, `width`, `height`, `aspect_ratio`, and `orientation`. Retain the template's classification, search terms, layout, and available provenance. Preserve the original image bytes.
- Create one WebP for each image in `reference_assets` order. Store the previews outside the ZIP in the same shard under `previews/<template_id>/`. Number files from 1 with at least three digits (`001.webp`, `002.webp`, …). A single image gets its own folder with `001.webp`. Fit each preview within 560 × 420 pixels while preserving the aspect ratio.

**Catalog and SQLite search index.** Write `catalog.json` as UTF-8 using DesignX schema `5.0`. Preserve the seven-level array tree in this order: Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette. Each leaf contains relative template folder paths such as `items/poster/tpl-0123456789abcdef0123`. Write a matching SQLite index using the following tables.

```sql
CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID;
```

In `header`, set the value for key `schema_version` to `designx-search-index-v1` and the value for key `catalog_sha256` to the SHA-256 of the exact uploaded `catalog.json` bytes. Store one row per catalog path in `templates`. Its `document` is a JSON object containing the search fields `visual_styles`, `color_palettes`, `subject_path`, `content_keywords`, `content`, `structure`, `style`, `aspect_ratios`, `aspect_ratio_keywords`, and `image_geometry`. Reuse matching search records from the pinned source index for inherited entries and add or update records for the author's changes.

**Browse indexes.** Write one row per template hosted in the author Dataset, including previous author-hosted entries. Sort rows by `type`, `title`, and `id`. Use the public dataset’s field order and types.

- `id`, `title`, `type`, `scenario`, `purpose`, `domain`, `subject`, `style`, `palette`, and `orientation` are strings. Use the catalog labels for facets and use the Subject as `title`. Orientation is `portrait`, `landscape`, `square`, or `mixed` if pages have different orientations.
- `keywords` is a list of strings from the template's `content_keywords`, with duplicates removed. At the root, `preview` and `download` point to `shards/<N>/previews/<template_id>/001.webp` and `shards/<N>/bundles/<template_id>.zip`. Within a shard, omit the `shards/<N>/` prefix. Use `pages` to enumerate the numbered previews. Only unchanged legacy rows may retain `previews/<template_id>.webp`, which shows the first image alone.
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

**Merge record and inherited templates.** Keep the existing `operations.json` history. Give each new addition the `item_id` and logical `path` used in the catalog. Pass all entries from one applied author batch to the append helper together so they share one integer `round`. Each author log starts its batches at 1 and advances once for each distinct batch. Store the batch's `timestamp` in **UTC**, in RFC 3339 format `YYYY-MM-DDTHH:MM:SSZ`. Keep each event’s UUID and operation time through retries, packaging and publication. A published author event also carries its first `published_at` for the personal destination. The private review database records the verified official merge and links it to the author event when available. A published author entry looks like this.

```json
{
  "base": {
    "repo_id": "AIXIO/DesignX",
    "revision": "<full source commit SHA>",
    "catalog_path": "catalog.json"
  },
  "operations": [
    {
      "op": "add",
      "item_id": "tpl-0123456789abcdef0123",
      "path": "items/poster/tpl-0123456789abcdef0123",
      "event_id": "301b9cb9-f434-4b10-baad-ab8036ac1acd",
      "timestamp": "2026-12-08T09:15:00Z",
      "published_at": "2026-12-08T10:00:00Z",
      "round": 1
    }
  ]
}
```

The reviewer uses the matching root browse row's `download` and opens the operation's `path` inside the ZIP. Keep inherited templates in the author catalog with their original pinned source repository, revision, and catalog path in `_meta.designx_source` (`repo_id`, `revision`, `path`). Keep locations in separate repository manifests. Exclude inherited repositories’ manifests from the author upload. Reuse inherited assets at their source. The author browse indexes enumerate the files actually hosted by the author.

Before uploading, verify that the SQLite header hash matches the catalog and the index paths match the catalog leaves. Read back the three browse indexes and compare their rows. For each new template, verify that the operation, browse row, metadata ID, ZIP members, and previews all agree. Check every numbered WebP from 1 through `pages` against the corresponding reference image. Check ZIP integrity and compare the archive size and SHA-256 with the browse row.

## Prepare the operation log for Git

`dx push` prepares publication fields automatically. For a personal Git upload, run the same helper against the personal branch head used for staging. Set `repo_path` to `.` for the root or to the target subfolder. Pass each known earlier publication folder with the optional `--prior-folder` argument. Copy the prepared files into the dedicated Dataset checkout for the [Git commit and push](../../../designx-dataset-release/references/hugging-face-git.md#stage-commit-and-push).

Run the [submission helper](../../scripts/prepare_submission.py) from the DesignX root with the selected Python interpreter.

```text
python DX-hf-command/commands/scripts/prepare_submission.py --repo "AUTHOR_REPO" --expected-parent "PERSONAL_SHA" --path "REPO_PATH" --directory "STAGING_DIR"
```

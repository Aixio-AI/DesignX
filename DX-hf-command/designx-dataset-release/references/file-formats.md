# DesignX Dataset File Formats

Keep Dataset and ZIP paths relative, separated with `/` even on Windows. Use portable file names without drive prefixes, reserved device names, trailing periods, trailing spaces or Windows stream separators. Reject paths that collide after case folding and Unicode normalization. Preserve downloaded source bytes. For newly generated records use UTF-8 with LF endings so that recorded hashes agree across systems.

Use UTF-8 for JSON, JSONL, YAML, and Markdown. A JSONL file contains one JSON object per nonempty line. Use relative POSIX paths with no leading slash, backslash, empty segment, `.`, or `..`. Paths in a bundled submission are relative to its Dataset folder unless the field explicitly names the Dataset repository or the ZIP as its root. Pin sources by full 40-character Git commit SHA and use lowercase hexadecimal for SHA-256.

## Published Bundle Layout

```text
README.md
.gitattributes
catalog.json
search-index.sqlite3
<owner>-<dataset>-shards.json
browse/templates.json
browse/templates.json.gz
browse/templates.parquet
shards/<N>/catalog.json
shards/<N>/search-index.sqlite3
shards/<N>/browse/templates.json
shards/<N>/browse/templates.json.gz
shards/<N>/browse/templates.parquet
shards/<N>/bundles/<template_id>.zip
shards/<N>/previews/<template_id>/001.webp
shards/<N>/previews/<template_id>/002.webp  # if the template has a second image
```

Use this layout for official releases and new personal publications. Each numbered folder is independently browsable. Root browse rows include `shards/<N>/` on both asset paths. The corresponding shard rows omit exactly that prefix. Keep every page with its ZIP. Both catalogs and ZIP members use the same logical `items/...` paths. Keep `operations.json` at the root of local author workspaces and personal Datasets only. Exclude it from `AIXIO/DesignX` and all shards. Existing personal libraries with flat asset paths continue in that layout. Read historic official shard names directly from pinned rows.

### Repository shard manifest

The manifest describes only templates hosted at this destination. Read it at the same revision as the root browse table. The catalog and search index describe searchable content. A separate manifest locates files for each repository. A personal Dataset has its own sequence space, including when it is private.

- Name the file by replacing the slash in the Dataset ID with a hyphen and adding `-shards.json`. For example, `AIXIO-DesignX-shards.json` declares `"repo_id": "AIXIO/DesignX"` and `team-art-photo-dev-shards.json` can declare `"repo_id": "team-art/photo-dev"`. Read the declared ID and check it against the repository. Reject filename collisions before replacing a local manifest.
- Keep manifests beside the local catalog. Look up the ID in the selected repository’s `sequence_by_id` after search. A personal publication under a subfolder can also carry a local `folder` relative to the repository root. Publish only the destination’s own manifest. Keep private manifests in authorized workspaces.
- Read historical `shards.json` at a pinned source when the named file is absent. Preserve all assignments and retired positions. Replace the old filename in the same guarded commit as the new manifest.

- `capacity` is 4000, `templates` counts active IDs and `lookup` is `browse/templates.parquet`. Each `sequence_by_id` entry maps one template ID to a unique positive integer. Compute `N = (sequence - 1) // 4000 + 1` and use its decimal representation with no leading zeros.
- Each entry of `shards`, ordered by `number`, has `path` equal to `shards/<N>/`, active `templates`, the sum of `pages`, `first_sequence = (N - 1) * 4000 + 1` and `last_sequence = min(N * 4000, highest_allocated)`. Omit empty shards.
- Preserve surviving IDs and leave retired positions vacant. Append each distinct new ID after the maximum of the previous sequences, shard ends and optional top-level `last_sequence`. Keep that top-level field when the last allocated position falls in a retired shard. For example, after 39,399 allocations and 29 removals, the next template gets 39,400 in shard 10. Sequence 40,001 starts shard 11.
- For official publication, set `revision` in the manifest to the verified asset commit. A personal manifest committed together with its assets takes the pinned download revision on installation. Keep `designx_item_sources` and shard paths out of both the catalog and SQLite documents. Update the SQLite header hash when catalog bytes change. [Staging and publication](protocol.md#publishing-a-release)

### `catalog.json`

The root is an object. The reserved `_meta` object has `schema_version: "5.0"` and preserves the hierarchy, vocabulary, aliases, and provenance. Every other root key is a Type label. The seven levels are Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette. An intermediate array contains single-key objects for the next level. A Color Palette leaf is an array of paths such as `items/poster/tpl-0123456789abcdef0123`. Include each path once and keep each leaf within the limit in the archive schema. Preserve the source of inherited entries in `_meta.designx_source` with `repo_id`, `revision`, and `path`. Keep template locations in the repository manifests. When the immediate fetched catalog differs from the inherited default, the fetch helper records it in `_meta.designx_catalog_source` with the same three fields. [Catalog schema and a complete example](../../../classify-design-figure/references/archive-schema.md#catalog-json)

### `operations.json`

The root is an object with a `base` object and an ordered `operations` array. An empty log uses `"operations": []`. Set `base.repo_id` to the source Dataset ID, `base.revision` to the pinned source commit, and `base.catalog_path` to the source catalog path relative to the source Dataset root. Keep that baseline and existing records when appending.

A personal fork records the last integrated official SHA in the `dx sync-upstream` commit title. When the merged catalog and index already match the personal copy, the catalog can carry an explicit `_meta.designx_upstream_revision` checkpoint. Upstream sync leaves the author log intact. [Upstream sync](../../commands/sync-upstream/SKILL.md)

Each applied record carries `round`, the positive integer for its applied batch within this log. The first batch is round 1. Keep operations in append order, repeat the round for each operation in that batch, and advance by one for the next batch. Two templates archived in separate author batches can have rounds 1 and 2, while those same two templates applied together in the first official merge both have round 1. Preserve valid assigned rounds on retries. To backfill a legacy log, use known batch boundaries. Consecutive historical official entries with the same `applied_commit` represent one batch. A legacy row with no verified batch association is treated as a separate historical batch. Equal timestamps alone are insufficient evidence of a shared batch.

Each new event gets its own `event_id`, a canonical lowercase, hyphenated UUID. Carry it through staging, publication, pull and retry. A later deletion and re-addition each get a new ID. For copies without an ID, use the business fields and the occurrence within the template’s history to match legacy records. A reused ID with conflicting operation data needs resolution.

`timestamp` is the time the operation took effect. `published_at` is the first successful publication of that operation to the personal destination. An unpublished local operation omits `published_at`. New operations published by one push share one UTC `published_at`, captured when preparing the upload that succeeds. They retain their original operation times. If the client loses the response after the commit reaches the remote, a retry adopts the value in that commit. A pull keeps the remote fields for shared events. Existing legacy rows can omit either time or the ID. Older single timestamps retain their recorded values and cannot establish a separate creation or publication time. Official clone and fork use the exact catalog and search index bytes and start a separate author log. Clone from a personal Dataset retains its existing log. [Pull](../../commands/pull/SKILL.md) · [Push](../../commands/push/SKILL.md)

An author operation has `op` (`add` or `delete`), `item_id` (`tpl-` followed by 20 lowercase hex digits), `path` (the added or removed template's logical `items/<type-slug>/<item_id>` directory), and `timestamp`. A new local operation records when the author applied the change. A legacy deletion may have only its item ID. Resolve the affected path against the pinned catalog when reading such an entry.

```json
{
  "base": {
    "repo_id": "AIXIO/DesignX",
    "revision": "7c25e2069a6b2fcde83d98e59006bf227e74ae72",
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

### DesignX-Review private ledger

The private review Dataset belongs to the official Dataset's namespace. On Hugging Face, `AIXIO/DesignX-Review` serves `AIXIO/DesignX` by default and has this file layout once the first ledger commit exists.

```text
.gitattributes
reviews/
  review-decisions.sqlite3
```

Hugging Face manages `.gitattributes` and its Git LFS attributes. The SQLite file is the authoritative copy of maintainer decisions and verified official merges. Keep the review page, exported selections, manifests, temporary writer inputs, and staging diagnostics in the maintainer's local review directory.

#### SQLite tables

Use the existing review writers to create and update the tables. All columns are `TEXT` except `official_update_batches.round`, which is an `INTEGER`. The only optional values are `review_decisions.source_event_id`, `review_decisions.reason`, and `official_updates.source_event_id`, stored as SQL `NULL` when absent. Account names and source repository IDs use case-insensitive comparison.

- **`review_decisions`** stores a maintainer's recorded choice. The columns are `reviewer`, `contributor`, `item_id`, `content_sha256`, `decision`, `timestamp`, `discussion_url`, `source_repo`, `source_revision`, `source_operations_path`, `source_event_id`, and `reason`. The composite primary key is `reviewer`, `item_id`, `content_sha256`, `contributor`, `source_repo`, `source_revision`, and `source_operations_path`. Set `decision` to `approved` or `rejected`. The timestamp is the time of the recorded decision. Use the signed-in maintainer to scope the review history and the original submission fingerprint to match an approval when resuming its merge. [Review history](../../commands/merge/SKILL.md#review-history)
- **`official_update_batches`** stores one batch per verified official commit. The columns are `applied_commit` (primary key), `round` (unique positive integer), and `timestamp` (effective merge time). Use the maintainer's supplied effective time or the verified official commit's creation time. Allocate one round per new commit and reuse it on retries.
- **`official_updates`** stores the items applied by a verified official commit. The columns are `event_id` (primary key), `applied_commit` (foreign key to the batch), `contributor`, `op`, `item_id`, `path`, `bundle_path`, `bundle_sha256`, `discussion_url`, `source_repo`, `source_revision`, `source_path`, and `source_event_id`. The unique keys are `(source_repo, source_revision, source_path, op, item_id)` and `(contributor, source_event_id)`. Here `source_path` has the same meaning as `source_operations_path` in `review_decisions`. Both identify the operation log relative to the author Dataset root. The `path` column identifies the finalized template directory within the official ZIP.

Use the canonical DesignX Discussion URL, a `tpl-` ID with 20 lowercase hex digits, full 40-digit lowercase Git SHAs, 64-digit lowercase SHA-256 values, and canonical lowercase hyphenated UUIDs for event IDs. Store both kinds of time in UTC RFC 3339 with second precision and a trailing `Z`.

The presence of a decision records that a maintainer reviewed the item. A matching applied row linked to its batch records the verified merge. Match the author event when available or use the pinned author repository, revision, operation log path, and template ID. Preserve verified historical applied rows, including those with missing author event IDs or no separate decision record.

Load the private ledger at a pinned revision before filtering or recording. Write decisions and verified merge receipts to the same SQLite working copy. Publish the updated snapshot with the pinned private head as `parent_commit` and verify the affected rows from the returned revision. On concurrent changes, load the current private snapshot and replay the same decisions or verified receipts.

#### Review decision writer input

Pass a JSON array like the following to `review_decisions.py record --entries`. Supply the authenticated maintainer with `--reviewer`. Include `reason` when supplied by the maintainer and `source_event_id` when it is present in the author log.

```json
[
  {
    "contributor": "alice",
    "item_id": "tpl-0123456789abcdef0123",
    "content_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "decision": "approved",
    "timestamp": "2026-12-08T12:25:00Z",
    "discussion_url": "https://huggingface.co/datasets/AIXIO/DesignX/discussions/1",
    "source_repo": "alice/DesignX-dev",
    "source_revision": "2222222222222222222222222222222222222222",
    "source_operations_path": "operations.json",
    "source_event_id": "301b9cb9-f434-4b10-baad-ab8036ac1acd"
  }
]
```

### Private official update records

After verifying the official content commit, pass the contributor, `applied_commit`, and effective time to `review_updates.py append` with `--contributor`, `--official-commit`, and `--at`. Its `--entries` input is a JSON array with one object per applied template, using `op` (`add` for Discussion submissions), `item_id`, `path`, `bundle_path` (the published ZIP path, including its shard when present), `bundle_sha256` (the final official ZIP hash), `discussion_url`, and `source`. Name the pinned author repository, revision, and operation log in `source.repo_id`, `source.revision`, and `source.operations_path`. Include `source.event_id` when the author log provides it. The writer assigns an official `event_id` when the entry omits it.

The following object is one entry in the `operations` array returned by `review_updates.py list`. The helper joins the batch for `round` and `timestamp`. The durable remote record is the SQLite row and its batch.

```json
{
  "op": "add",
  "item_id": "tpl-0123456789abcdef0123",
  "path": "items/poster/tpl-0123456789abcdef0123",
  "event_id": "cb9763b8-405d-4739-9141-b42ccc4bd75e",
  "timestamp": "2026-12-08T12:30:00Z",
  "round": 1,
  "contributor": "alice",
  "applied_commit": "3333333333333333333333333333333333333333",
  "bundle_path": "shards/1/bundles/tpl-0123456789abcdef0123.zip",
  "bundle_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
  "source": {
    "repo_id": "alice/DesignX-dev",
    "revision": "2222222222222222222222222222222222222222",
    "operations_path": "operations.json",
    "event_id": "301b9cb9-f434-4b10-baad-ab8036ac1acd"
  },
  "discussion_url": "https://huggingface.co/datasets/AIXIO/DesignX/discussions/1"
}
```

[Review and merge workflow](../../commands/merge/SKILL.md#apply-an-authorized-merge)

### `search-index.sqlite3`

Use SQLite with these tables.

```sql
CREATE TABLE header (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE templates (path TEXT PRIMARY KEY, document TEXT NOT NULL) WITHOUT ROWID;
```

The two header keys are `schema_version` with value `designx-search-index-v1` and `catalog_sha256` with the SHA-256 of the exact published `catalog.json` bytes. Store a row for every catalog path. Each `document` string encodes an object with `visual_styles`, `color_palettes`, `subject_path`, `content_keywords`, `content`, `structure`, `style`, `aspect_ratios`, `aspect_ratio_keywords`, and `image_geometry`. Use string arrays for label or keyword lists, a string for `content`, an object for `structure`, and the ordered geometry objects from the archived metadata. Compare the index's path set with the catalog leaves and verify the catalog hash before upload.

### ZIP bundles and WebP previews

A bundle contains a template's `items/<type-slug>/<template_id>/SKILL.en.md`, `metadata.json`, and the original reference images under `assets/`. A lowercase hyphenated Type slug identifies the directory. The English Markdown contains complete instructions with one prompt per page in the source order. Keep relative asset references.

For new templates, metadata is a JSON object with `schema_version: "1.2"`, `id`, `sha256`, `sha256_schema: "designx-assets-v1"`, and `reference_assets`. `reference_assets` is an ordered array of paths relative to `assets/`. Its companion `image_geometry` array follows that order. Each entry includes `asset`, positive integer `width` and `height`, reduced width-to-height ratio `aspect_ratio` as a string, and `orientation` as `portrait`, `landscape`, or `square`. Keep classification, search fields, and source provenance. The metadata digest hashes compact, key-sorted JSON of the ordered per-image SHA-256 array with its schema marker. The ZIP digest hashes the published ZIP bytes. [Template metadata and geometry](../../../classify-design-figure/references/archive-schema.md#per-skill-metadatajson)

Write one WebP per image in `reference_assets` order under the assigned shard's `previews/<template_id>/`, including for single-image templates. Number the files from 1 with at least three digits (`001.webp`, `002.webp`, …). Fit each image within 560 × 420 pixels at its original aspect ratio. Verify every preview's format, dimensions and order, then check the archive's integrity, layout, original images, size and digest.

### All three browse indexes

`browse/templates.json` is a JSON array sorted by `type`, `title`, and `id`. `browse/templates.json.gz` is the gzip-compressed byte-for-byte form of that JSON. `browse/templates.parquet` stores the same rows in the same field order, with required (non-nullable) columns and Zstandard compression.

The columns in order are `id`, `title`, `type`, `scenario`, `purpose`, `domain`, `subject`, `style`, `palette`, `orientation`, `keywords`, `preview`, `download`, `bytes`, `pages`, `sha256`, `source_path`. `keywords` is a list of deduplicated strings from `content_keywords`. `bytes` and `pages` are respectively Parquet `int64` and `int32`. All other columns are strings. Use the Subject as `title`, the catalog labels as facets, and `portrait`, `landscape`, `square`, or `mixed` as the template orientation. `mixed` indicates different page orientations. `preview` and `download` identify the first WebP and the ZIP using the [published layout](#published-bundle-layout). `bytes` and `sha256` describe that ZIP, `pages` gives the reference image count, and `source_path` is the logical directory in the ZIP.

Use one row per template. Read numbered previews from 1 through `pages` in the same folder. An unchanged legacy row may still point to `previews/<template_id>.webp`. This file shows only the first image.

The official browse rows cover the full hosted library. Author browse rows cover all templates hosted at the personal Dataset root, including entries outside the current review. Verify that each new operation, catalog entry, SQLite row, browse row, ZIP, and set of previews identifies the same template.

### `README.md` and `.gitattributes`

The Hub Dataset card is Markdown with YAML frontmatter. A standard bundle root has a `configs` array containing a `config_name: default` entry with `data_files` pointing the `train` split to `browse/templates.parquet`. Preserve any existing card metadata.

Preserve the Hub-managed `.gitattributes`. For the official release, keep `filter=lfs diff=lfs merge=lfs -text` on the basename patterns `catalog.json`, `search-index.sqlite3` and `templates.json` so the rules also apply within shards. [Bundle upload instructions](../../commands/push/references/dataset-format.md)

## Local Workspace Files

- `catalog.json`, `search-index.sqlite3`, and `operations.json` are the active records at the workspace root, which defaults to the DesignX checkout. Keep the index matched to the catalog's exact bytes.
- `items/<type-slug>/<template_id>/` is the unpacked archive with the same layout as the ZIP member paths. Local catalog and operation records use these logical paths.
- `.designx/access.json` is an object with `mode` set to `local` or `on-demand`. `.designx/assets/` is the Hugging Face cache for an author workspace.
- `.designx/huggingface/repo.json`, when the author chooses to remember the destination, contains a `repo_id` string and an optional `repo_path` for a subfolder. Authentication belongs to the Hugging Face CLI session.
- `.designx-cache/<full-commit>/` holds bundles and extracted inherited templates for that exact revision. A cached catalog and index can seed missing workspace records after verification against a revision pinned by the workspace or an explicit Dataset URL.
- `.designx-state/preferences.sqlite3` stores confirmed template choices in the local SQLite table `designx_preference_choices` with `event_id`, `type_key`, `scenario_key`, `purpose_key`, `template_path`, `traits_json`, and `recorded_at`. Keep local preferences and caches out of the Dataset. [DesignX storage paths](../../../README.md#where-designx-stores-data)

## Formal Release Files

These records describe separate destinations that use the formal release protocol. For public `AIXIO/DesignX` releases, track official applied changes in the private review database. The helpers operate on a formal release candidate directory.

- `.designx/latest.json` points to the verified release. `version` is the release tag and `revision` is the full SHA. Use the established destination convention for optional fields.
- `release.json` is an object with `protocol: "designx-dataset/1"`, `repo_id`, `version` (`vMAJOR.MINOR.PATCH`), `previous` (`null` on the initial release, otherwise a version/revision pointer), nonempty `data_roots` (directory prefixes ending in `/`, or the empty string for the repository root), `license`, `file_counts`, and optional `sample_counts`. Each count object has integer `add`, `update`, and `delete` counts. A legacy baseline pointer has `legacy: true` with an optional label or null `version`.
- `inventory.jsonl` has unique `path` strings, nonnegative integer `size` in bytes, and `sha256` per managed file.
- `changes.jsonl` has `op` (`add`, `update`, or `delete`), `path`, and a `before` or `after` object with `size` and `sha256` when that side exists. A diff is a comparison of inventories, so its rows describe file changes without event timestamps.
- `sample-changes.jsonl` is present with `release.json.sample_counts`. Each row has an `op` and a unique `sample_id`. Counts must match the rows.
- `iteration.json` is an object with `protocol: "designx-iteration/1"`, `status: "passed"`, matching `repo_id`, `version`, and `base`, plus `run_id`, `goal`, `scope` (a nonempty string array), `method.summary`, `open_items`, `next_actions`, and `checks`. An optional `intake` is a pointer. Each check has `id`, `required` (Boolean), and `status` (`passed`, `failed`, or `pending`). At least one check must be required. Required checks need `passed` status and nonempty `evidence`.
- `items/metadata.jsonl` has a unique `item_id` per active template and image paths relative to `items/` in `file_name`, `file_names`, or corresponding suffixed fields. The paths must exist in the inventory.
- `.designx/operations.jsonl` records applied formal release events. Each row has a unique `event_id`, `item_id`, `op` (`add`, `update`, or `delete`), `before` and `after` snapshots, and the applied `timestamp` on new events. Use null for the absent state in an add or deletion. Store ordered `images` entries with `path` and `sha256` for adds and deletions. Updates use `images_before` and `images_after`. Preserve the publication version, provenance, and the proposal digest when supplied. Replay verifies the snapshots against the previous state.
- A private normalized `proposal.json` uses `protocol: "designx-items-proposal/1"`, `proposal_id`, `source` (`repo_id`, `revision`, optional `items_path`), `target` (`repo_id: "AIXIO/DesignX"`, `base_revision`), and nonempty `operations`. Each proposed row has unique `op_id`, `op` (`add` or `delete`), `item_id`, `reason`, and ordered `images` entries with `path` and `sha256`. Additions also include `source_item_id` and `license`. Assign an applied timestamp when executing a selected operation.

Validate the inventory diff, declared counts, iteration checks, and ledger replay before a formal publication. [Formal review and release workflow](template-proposals.md) · [Iteration checks](iteration.md#optional-formal-release-checks)

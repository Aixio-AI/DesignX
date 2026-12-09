# DesignX Template Library Commands

Send these commands to Codex with the DesignX Skill available. Resolve the current project or the workspace named by the user. Track the pinned source, the author's publish destination, and the official Dataset separately. When a workflow needs a source and none is recorded or supplied, use `xiabs/DesignX`. The write destination follows the command and the user's request.

Compare templates by ID. Use the catalog path and metadata to compare classification, the prompt or bundle digest to compare instructions, and the ordered-image digest to compare source images. An unavailable bundle gives an unknown comparison for its contents. Preserve operation history and batch ordering and apply the command's timestamp rules. Use [the published file formats](../../designx-dataset-release/references/file-formats.md) to prepare or validate release files.

## Initialize and sync

### `dx init`

Create a blank template library in the chosen local workspace. Write a schema 5.0 empty `catalog.json`, a matching `search-index.sqlite3` with empty template rows, and an empty local `operations.json`. Use an empty `base` object for this unbound local log. Stop before overwriting an existing library and use that library instead if it is the intended target. Before the first Hub publication, populate `base` with a real pinned catalog. For a new standalone author Dataset, publish the empty catalog and index to establish that baseline first.

### `dx fork`

Run `./dx fork` to create a public Dataset from the official snapshot under the logged-in user’s account. The default name is `DesignX-dev`. The fork copies the official catalog and search index from the same revision and initializes an empty personal `operations.json`. Use `dx push` when the local workspace already has the three valid author records you want to publish. [Fork instructions and options](../fork/SKILL.md)

### `dx sync-local`

Run `./dx sync-local` to merge the official catalog and search index into the local DesignX workspace, preserving local additions and the author operation log. Pass `--directory` for a different workspace, `--dry-run` for a preview, or `--base-revision` with the verified official base of an imported workspace. [Local sync workflow](../../SyncLocalFromOfficial/SKILL.md#sync-the-local-workspace)

### `dx sync-upstream`

Run `./dx sync-upstream` to merge the official catalog and search index into the signed-in user's existing `DesignX-dev`. It preserves the personal branch’s additions and operation log and publishes a verified commit there when the records change. Use `--dry-run` for a preview. [Sync upstream instructions and options](../sync-upstream/SKILL.md)

### `dx clone`

Run `./dx clone` to download the official catalog and search index into the DesignX checkout and initialize its local operation log. The historical `base.revision` in `operations.json` identifies the start of the log. The clone revision is recorded in `.designx/catalog-source.json`. [Clone instructions and options](../clone/SKILL.md) · [Template access](../../designx-dataset-release/references/protocol.md#template-access)

### `dx fetch`

Resolve the recorded or supplied source to a new commit. Cache the catalog and search index from the pinned source and compare them with the current baseline. Include the author operation log when fetching from a personal Dataset. Report the old and new commit and the affected template IDs. Leave the project's active records and source pointer in place.

### `dx pull`

Run `./dx pull` to merge the personal Dataset’s `catalog.json`, `operations.json`, and `search-index.sqlite3` into the local workspace. It matches identified events by `event_id` and adopts the remote record for shared events. Unpublished events retain their local operation times. It compares operation histories against their shared baseline and verifies catalog and index consistency before installing the result. The default source is the configured personal Dataset or the signed-in user’s `DesignX-dev`. [Pull instructions and options](../pull/SKILL.md)

## Edit, inspect, and publish an author library

### `dx add <template>`

Route this chat command to [classify-design-figure](../../../classify-design-figure/SKILL.md#archive-and-maintain). Its archive workflow maintains the author's local catalog and active search index and records new additions in a tracked workspace's `operations.json`. These local changes are available for `dx commit`.

### `dx remove <template-id>`

Resolve the exact template in the current author catalog. Remove its catalog and search entries and append a `delete` operation with its previous path. Preserve the source revision or archived bundle for recovery. Validate the revised records together. [Operation logging](../../designx-dataset-release/references/protocol.md#record-format)

### `dx status`

Report the workspace and author remote, the pinned baseline, and the state of changes since that baseline. Show edits awaiting a local commit, a verified local commit awaiting publication, and unresolved conflicts. Compute status from saved records and content digests.

### `dx diff`

Compare the requested workspaces or revisions. With one explicit revision, compare it with the current workspace. With neither side specified, compare the workspace with its baseline. Report added, removed, or changed template IDs and show classification, prompt, and asset changes when their evidence is available. Use [the inventory diff helper](../../designx-dataset-release/references/iteration.md#optional-formal-release-checks) for releases that supply inventories.

### `dx commit`

Freeze the selected changes into one verified local release. Record its expected remote parent, included operations, and hashes for the catalog, index, previews, and bundles that will ship. Use a local Git commit in a dedicated Dataset Git checkout. In other workspaces, keep the validated release in local staging with its expected parent and manifest. [Git staging workflow](../../designx-dataset-release/references/hugging-face-git.md#stage-commit-and-push)

### `dx log`

For an author workspace or personal revision, show its `operations.json` in batch order. For official update history, use the authorized private review store and its applied-update records. Report the round, operation time, action, and template ID. Include `event_id` and `published_at` when present. Include the recorded source and applied commit where available. The log base identifies the start of its history.

### `dx push`

Publish the current valid workspace’s template ZIPs, WebP previews, browse indexes, and three library records together to the personal Dataset. Use those local records for first-time publication to a missing personal Dataset. Run `./dx push` for the current checkout, or pass an archived workspace or prepared package using a positional path or `--directory`. You can also send `dx push` in chat. With a valid local package, the command creates a missing personal Dataset and publishes the local snapshot directly. First publication sets `published_at` in UTC while preserving each event's original `timestamp` and ID. The command verifies the resulting revision and returns its URL. [Push instructions and options](../push/SKILL.md)

## Contribute and maintain the official library

### `dx submit`

Publish all eligible new author templates in one batch, including their ZIPs, previews, browse indexes, and review records. Keep inherited history and unrelated operations out of the review package. Link the verified revision in one official DesignX Discussion. [Submit Skill](../submit/SKILL.md)

### `dx review`

Use [the review Skill](../../review-designx-submission/SKILL.md) to pin the linked author revision, show the maintainer the image checklist, and validate the selected templates one at a time. Repair taxonomy or `SKILL.en.md` when needed and report the results. Report proposed removals separately from the image checklist.

### `dx merge`

Send `dx merge Discussion #12` in chat to merge that Discussion's approved templates into `xiabs/DesignX`. The merge Skill uses the maintainer review workflow to publish the verified templates, record the verified official merge in the private review store, and close a fully handled Discussion. [Merge Skill](../merge/SKILL.md)

### `dx revert`

Resolve the requested version or operation batch and inspect its before and after state. Stage the inverse change against the current catalog, leaving later unrelated changes in place. Use a recoverable old bundle when restoring an item and report conflicts with later edits. Record inverse additions and deletions as new applied operations. Use `dx push` to publish compatible restored templates with their bundles and previews. For a logged removal, `dx push` updates the active catalog and browse indexes. Use the Dataset release workflow for a removal that also needs the hosted files removed. Use the authorized official release workflow and its supported operation format for an official revert. The Discussion merge helper handles reviewed additions. [Release and rollback rules](../../designx-dataset-release/references/protocol.md#publishing-a-release)

### `dx release`

Verify the selected official revision, including the catalog, indexes and assets. Verify the related official update records in the private review store. Create the requested version tag at that revision and record the release notes and pinned commit. Use formal release files when the official library already uses that protocol or the maintainer asks for them. [Formal release files](../../designx-dataset-release/references/file-formats.md#formal-release-files)

## Find templates

### `dx search`

Use [classify-design-figure](../../../classify-design-figure/SKILL.md#retrieve) and its search helper with the selected catalog and matching SQLite index. Return matching template IDs and classifications. Fetch previews or reference assets for the requested results according to the workspace's access mode.

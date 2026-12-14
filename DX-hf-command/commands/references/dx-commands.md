# DesignX Template Library Commands

These examples work by intent in any language. Use the user's [conversation language](../../../skills/designx/SKILL.md#conversation-language) for all replies and confirmations. Keep literal commands and technical identifiers unchanged.

Use these requests in any host that can read the DesignX instructions. The [command guide](../SKILL.md) describes the local runtime. The six Dataset commands are `clone`, `fork`, `pull`, `push`, `sync-local` and `sync-upstream`. The root launcher also provides local search and host tools. Follow the linked workflows for the remaining chat requests. Use the DesignX checkout root as the default library workspace, or the workspace explicitly named by the user. Keep the library's three records together at that workspace root. Track the pinned source, the author's publish destination, and the official Dataset separately. When a workflow needs a source and none is recorded or supplied, use `xiabs/DesignX`. The write destination follows the command and the user's request.

Compare templates by ID. Use the catalog path and metadata to compare classification, the prompt or bundle digest to compare instructions, and the ordered-image digest to compare source images. An unavailable bundle gives an unknown comparison for its contents. Preserve operation history and batch ordering and apply the command's timestamp rules. Use [the published file formats](../../designx-dataset-release/references/file-formats.md) to prepare or validate release files.

## Initialize and sync

### `dx update` in chat

Use [designx-update](../../../designx-update/SKILL.md) for a combined check. It delegates template previews and updates to [SyncLocalFromOfficial](../../SyncLocalFromOfficial/SKILL.md). For template-only requests use that workflow directly. Personal Dataset writes need explicit approval.

### `dx init`

Create a blank template library in the chosen local workspace. Write a schema 5.0 empty `catalog.json`, a matching `search-index.sqlite3` with empty template rows, and an empty local `operations.json`. Use an empty `base` object for this unbound local log. Stop before overwriting an existing library and use that library instead if it is the intended target. Before the first Hub publication, populate `base` with a real pinned catalog. For a new standalone author Dataset, publish the empty catalog and index to establish that baseline first.

### `dx fork`

Run `python dx --platform hf fork` to create a public Dataset from the official snapshot under the logged-in user’s account. The default name is `DesignX-dev`. The fork copies the official catalog and search index from the same revision and initializes an empty personal `operations.json`. Use `dx push` when the local workspace already has the three valid author records you want to publish. [Fork instructions and options](../fork/SKILL.md)

### `dx sync-local`

Run `python dx --platform hf sync-local` to merge the official catalog and search index into the local DesignX workspace, preserving local additions and the author operation log. Pass `--directory` for a different workspace, `--dry-run` for a preview, or `--base-revision` with the verified official base of an imported workspace. [Local sync workflow](../../SyncLocalFromOfficial/SKILL.md#sync-the-local-workspace)

### `dx sync-upstream`

Run `python dx --platform hf sync-upstream` to merge the official catalog and search index into the signed-in user's existing `DesignX-dev`. It preserves the personal branch’s additions and operation log and publishes a verified commit there when the records change. Use `--dry-run` for a preview. [Sync upstream instructions and options](../sync-upstream/SKILL.md)

### `dx clone`

Run `python dx --platform hf clone` to complete setup at the workspace root. Reuse valid existing `catalog.json`, `search-index.sqlite3`, and `operations.json`. For missing records, use a verified local copy from the required source revision before downloading. Initialize a missing local author log when seeding from the official Dataset. The historical `base.revision` in `operations.json` identifies the start of the log. The clone revision is recorded in `.designx/catalog-source.json`. [Clone instructions and options](../clone/SKILL.md) · [Template access](../../designx-dataset-release/references/protocol.md#template-access)

### `dx fetch`

Resolve the recorded or supplied source to a new commit. Cache the catalog and search index from the pinned source and compare them with the current baseline. Include the author operation log when fetching from a personal Dataset. Report the old and new commit and the affected template IDs. Leave the project's active records and source pointer in place.

### `dx pull`

Run `python dx --platform hf pull` to merge the personal Dataset’s `catalog.json`, `operations.json`, and `search-index.sqlite3` into the local workspace. It matches identified events by `event_id` and adopts the remote record for shared events. Unpublished events retain their local operation times. It compares operation histories against their shared baseline and verifies catalog and index consistency before installing the result. The default source is the configured personal Dataset or the signed-in user’s `DesignX-dev`. [Pull instructions and options](../pull/SKILL.md)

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

Publish the current valid workspace’s template ZIPs, WebP previews, browse indexes, and three library records together to the personal Dataset. Use those local records for first-time publication to a missing personal Dataset. Run `python dx --platform hf push` for the current checkout, or pass an archived workspace or prepared package using a positional path or `--directory`. You can also send `dx push` in chat. With a valid local package, the command creates a missing personal Dataset and publishes the local snapshot directly. First publication sets `published_at` in UTC while preserving each event's original `timestamp` and ID. The command verifies the resulting revision and returns its URL. [Push instructions and options](../push/SKILL.md)

## Contribute and maintain the official library

### `dx submit`

Publish all eligible new author templates in one batch, including their ZIPs, previews, browse indexes, and review records. Keep inherited history and unrelated operations out of the review package. Link the verified revision in one official DesignX Discussion. [Submit Skill](../submit/SKILL.md)

### `dx merge`

`dx review <Discussion URL>` and natural-language requests such as `审核一下 <Discussion URL>` are aliases for this workflow.

Send `dx merge <Discussion URL>` in chat to open a private review page for templates absent from official `main` and from the maintainer's prior decisions. Review each template on the page, wait for the choices to save, and reply **继续**, **continue**, or the equivalent in your language in the chat. This confirmation authorizes the merge. DesignX records the decisions, validates each accepted template, and repairs taxonomy or `SKILL.en.md` as needed. It publishes templates that pass validation to `main` in `xiabs/DesignX` and closes the Discussion when all items are handled. Report proposed removals separately from the checklist. [Merge Skill](../merge/SKILL.md)

### `dx revert`

Resolve the requested version or operation batch and inspect its before and after state. Stage the inverse change against the current catalog, leaving later unrelated changes in place. Use a recoverable old bundle when restoring an item and report conflicts with later edits. Record inverse additions and deletions as new applied operations. Use `dx push` to publish compatible restored templates with their bundles and previews. For a logged removal, `dx push` updates the active catalog and browse indexes. Use the Dataset release workflow for a removal that also needs the hosted files removed. Use the authorized official release workflow and its supported operation format for an official revert. The Discussion merge helper handles reviewed additions. [Release and rollback rules](../../designx-dataset-release/references/protocol.md#publishing-a-release)

### `dx release`

Verify the selected official revision, including the catalog, indexes and assets. Verify the related official update records in the private review store. Create the requested version tag at that revision and record the release notes and pinned commit. Use formal release files when the official library already uses that protocol or the maintainer asks for them. [Formal release files](../../designx-dataset-release/references/file-formats.md#formal-release-files)

## Find templates

### `dx search`

For a quick read-only local ranking use `python dx search "QUERY" --directory "WORKSPACE" --limit 10` or call `designx_search` through the [client tools](../../../skills/designx/references/clients.md). For a complete retrieval request, follow the workflow below.

Use the [full catalog search in classify-design-figure](../../../classify-design-figure/SKILL.md#retrieve). Return matching template IDs and classifications regardless of download status. When previews or template files are needed, reuse verified local copies and retrieve missing files from their recorded source.

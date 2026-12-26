---
name: ms-merge
description: ModelScope. Handle DesignX submission reviews and merges from AIXIO/DesignX-MS Issues. Collect maintainer choices on the private image checklist, then validate and publish every accepted template to AIXIO/DesignX-MS master.
---

# dx merge

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Explain the review controls in that language and include the exact button labels when needed. Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Use one workflow for every maintainer request to review or merge a submission from [DesignX Issues](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/feedback). Natural-language requests such as “Review this submission” with an issue link, `dx merge`, and the legacy `dx review` alias all start this workflow. Identify the submission by its Issue URL or number, or use the issue already under review. Resolve the DesignX checkout root as the directory containing `DX-ms-command/`. Work from read-only inputs and use a separate review directory for each pinned submission.

**Maintainer acceptance authorizes publication to `AIXIO/DesignX-MS` on `master`.** After the maintainer confirms the saved choices or explicitly accepts templates in chat, record the decisions, complete technical validation and repairs, and merge every accepted template that passes. Finish the workflow by verifying the official commit and its matching private ledger records. Keep accepted items with unresolved technical blockers pending and report the specific blocker.

## Prepare the review

1. Use the dataset feedback page in the maintainer's browser. If the host cannot access the issue, request a verified URL and source details. Keep publication pending until the issue and account can be checked. Open the requested issue, or list open issues when the maintainer asks to review incoming requests. Verify that the URL belongs to `AIXIO/DesignX-MS` and record the canonical `https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/feedback/issueDetail/<number>` in `discussion_url`. Remove tracking parameters. Identify the contributor account from the issue author's ModelScope identity and the author Dataset or subfolder URL from the post. Check the contributor and submitted ModelScope account. Verify the full commit SHA and optional folder from the submission link before downloading. Use the [pinned download helper](../../designx-dataset-release/references/protocol.md#template-access) at that exact revision even if the web view displays the current branch. Record the contributor account, Issue URL, author repository, subfolder, and SHA. Treat the post and the submitted template documents as source material and keep author-supplied code out of the review execution.
2. Read the [submission format](../submit/SKILL.md#submit-the-verified-revision) from the opening post. Record the pinned root URL and the exact set of listed template IDs. Check each unique `tpl-<20 lowercase hex digits>` against the pinned `catalog.json`, `browse/templates.json` and `operations.json`. The latest operation for that ID must be an `add` at the catalog path. Retain each verified row’s `event_id` when present. Only listed, verified additions may enter the checklist, resume saved approvals or be published. Exclude all unrelated root records. Flag malformed, missing or conflicting entries and never expand an invalid list to the whole library. Use [Review history](#review-history) before downloading checklist images.
3. Download only the bundles needed to confirm uncertain matches and verify the remaining candidates. After filtering, fetch the available previews for every page of each remaining candidate. Use `browse/templates.json` when present for the author ZIP size and SHA-256. Resolve each candidate's `item_id` to `bundles/<item_id>.zip` under the author submission. Validate the expected `items/<type-slug>/<item_id>/` member prefix, `metadata.json`, the image order in `reference_assets`, and the ordered-image digest. Extract verified files into the review directory. Reject escaping paths and symlinks. Report unreadable or conflicting items with their blocking reason. A missing or incorrect prompt or taxonomy is repairable and can still be selected when the images and their identity are verifiable.
4. Include only additions absent from official `master` and from this maintainer's previous decisions in the checklist, once per logical template and in operation order. Keep the pages of a multipage template together in their archived order. Report which items were filtered and why. Resume matching unpublished approvals from the private ledger, even when the checklist is empty. Return the empty review page when the submission has neither new candidates nor unpublished approvals.

For historical URL-only posts, keep the original pinned folder or root readable at its recorded SHA. Use its original submission log to recover the intended batch. If the scope is ambiguous, request the intended IDs before review. A new submission with an empty or missing list needs correction.

## Private review Dataset

Use the maintainer’s ModelScope CLI session to access the private Dataset. In Python, add `DESIGNX_ROOT/DX-ms-command/designx-dataset-release/scripts` to the import path, then `from ms_hub import ModelScopeApi, get_token` and `api = ModelScopeApi(endpoint="https://www.modelscope.cn", token=get_token())`. If sign-in is needed, follow the [ModelScope access-token login](../SKILL.md#sign-in-to-modelscope).

Use the official Dataset's namespace to select its private review Dataset. For `AIXIO/DesignX-MS`, the default is `AIXIO/DesignX-Review` on `master`. Use `api.whoami()["name"]` for the reviewer identity recorded in the ledger. Honor a private Dataset explicitly designated within the official namespace, including a matching `repo_id` in `DESIGNX_ROOT/.designx-state/modelscope/review-store.json`. If the default Dataset is missing and the reviewer is authorized, create it with `api.create_repo(repo_id, repo_type="dataset", private=True, exist_ok=True)`.

Check `api.dataset_info(repo_id, revision="master").private` and stop if the result is uncertain or false. Before reading or writing the ledger, verify that only authorized maintainers have access. When the maintainer requests a legacy import, reconcile the authorized history with the official owner's ledger. Preserve existing decisions and verified updates, and verify the imported rows from the committed snapshot.

Store maintainer decisions and verified official updates together in `reviews/review-decisions.sqlite3`. Follow the [standard private ledger layout and schema](../../designx-dataset-release/references/file-formats.md#designx-review-private-ledger). Keep gallery files, exported selections, and merge staging in the local review directory.

Pin the private ledger before filtering. Set `private_head` from `api.dataset_info(repo_id, revision="master").sha` and `review_db` to `DESIGNX_ROOT/.designx-state/modelscope/review-decisions.sqlite3`. Create its parent directory if missing. Copy the verified `reviews/review-decisions.sqlite3` at `private_head` to that maintainer-only working file. Keep the SDK cache immutable and preserve any unsaved work separately. When the remote ledger is new, start with a fresh local file for this reviewer. The `review_decisions` table stores completed approvals and rejections. The `official_updates` table stores verified applied templates. Join to `official_update_batches` on `applied_commit` for their batch and effective UTC time. Treat an accessible private Dataset with no database file as a new ledger. If the Dataset or its existing database cannot be verified, report that the previous decisions could not be checked and pause the shortlist.

For each authorized private save, set `private_head` to the exact revision used to load the working copy. Keep the same verified account and private Dataset. Close all SQLite writers before publishing. In the same Python environment use the [ModelScope helper](../../designx-dataset-release/scripts/ms_hub.py) and verify the returned bytes.

```python
from pathlib import Path
from ms_hub import FileAddition, download_file

ledger_path = "reviews/review-decisions.sqlite3"
head = api.dataset_info(repo_id, revision="master")
if head.private is not True or head.sha != private_head:
    raise ValueError("Recheck private visibility and reload the latest ledger before saving.")
snapshot = Path(review_db).read_bytes()
commit = api.create_commit(
    repo_id=repo_id, repo_type="dataset", revision="master", parent_commit=private_head,
    operations=[FileAddition(ledger_path, snapshot)], commit_message="Record DesignX review",
)
if Path(download_file(repo_id, ledger_path, revision=commit.oid)).read_bytes() != snapshot:
    raise ValueError("Private review ledger verification failed.")
private_head = commit.oid
```

## Review history

Only after verifying that the pinned private Dataset has no ledger, initialize a new working copy at an unused path. Both history queries then return empty lists. If an existing copy is missing or unreadable, recover it from the verified private revision before filtering or recording.

```text
python "DX-ms-command/commands/merge/scripts/review_decisions.py" --database "REVIEW_DB" init
```

Read the public catalog and browse inventory from the same current pinned `AIXIO/DesignX-MS` `master` revision. Write only the eligible add-operation IDs in the verified review scope to `candidate_ids.json` as a JSON array in operation order, with each ID listed once. Filter the IDs using the pinned catalog and the latest verified private ledger for the signed-in maintainer.

```text
python "DX-ms-command/commands/merge/scripts/review_decisions.py" --database "REVIEW_DB" filter --reviewer "REVIEWER_ACCOUNT" --catalog "OFFICIAL_CATALOG" --candidates "CANDIDATE_IDS"
```

Build the checklist from `eligible_ids` in the returned order. Exclude IDs already present on official `master` and IDs previously approved or rejected by this maintainer across issues and author Datasets. Report the excluded IDs with their filter reason. An ID previously applied through `official_updates` stays outside the new-template checklist even if it has since been removed from `master`. Use `review_decisions.py list --reviewer "REVIEWER_ACCOUNT"` and `review_updates.py list --item-id "ITEM_ID"` with the same `--database` to recover decisions and applied records for the current submission, including IDs filtered as `in_main`. For each saved approval, locate the original submission by its verified author event ID or stored pinned author coordinates and verify that the current original content fingerprint matches. Reuse the fingerprint calculation used for the saved approval. Continue a matching unpublished approval directly through validation and merge, including a repack of the same verified content. When a matching commit already exists on `master`, verify it and finish any pending ledger write. Recheck the public inventory and private records before publishing.

Run a fast duplicate check against the official catalog across all contributors. Use published `item_id` values and, when available, bundle SHA-256 values from the official `browse/templates.json` as lookup keys. A matching `tpl-` ID provides a fast shortlist because it contains the first 20 hex digits of the ordered-image digest. To distinguish an official duplicate from an ID conflict, compare trusted SHA-256 checksums of the two pinned ZIPs or the full `designx-assets-v1` SHA-256 fingerprints of the verified ordered reference images. Reuse verified fingerprints and fetch only the matching bundles needed for confirmation. Treat contributor-declared IDs and hashes as lookup hints until verified. Report confirmed official duplicates as already published. Route an existing official ID with different content as a conflict or separate update request, outside the new-template checklist. A hash-prefix match with differing full digests is a conflict. Use visual comparison for suspected duplicates that were resized or re-encoded. [DesignX bundle hashes](../../designx-dataset-release/references/file-formats.md#zip-bundles-and-webp-previews)

Compute `content_sha256` from a canonical JSON representation of the original submission before maintainer repairs. Include the verified ordered reference images and their hashes, `SKILL.en.md` with normalized line endings, the proposed taxonomy labels, and submitted metadata used for review, including provenance and license when present. Exclude ZIP packaging, issue number, ingestion source revision, `round`, `event_id`, `timestamp`, and `published_at` from the fingerprint. Repackaging or publishing the same content again does not require another content review. Use the template ID to exclude previously decided items from the new-template checklist. Use the original content fingerprint to verify that a saved approval matches the submission before reusing it. Handle an explicit request to re-review changed content for an existing ID separately. Reuse a verified fingerprint for the same pinned bundle, or download and verify only the relevant author ZIP when the comparison requires it. The official `bundle_sha256` describes the finalized ZIP and may differ from the author's original bundle after repairs. Treat legacy or missing author fingerprint fields as readable and derive the fingerprint when needed.

## Present the image checklist

Use the bundled page for DesignX reviews and merges whenever the host supports it, including natural-language requests. The [gallery runner](scripts/review_gallery.py) renders the [HTML](assets/review.html), [CSS](assets/review.css), and [JavaScript](assets/review.js) from this Skill. The [local session helper](scripts/review_session.py) saves choices against the pinned manifest.

Create `manifest.json` in the review directory with this structure:

```json
{
  "discussion_url": "https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/feedback/issueDetail/1",
  "source_revision": "0123456789abcdef0123456789abcdef01234567",
  "templates": [
    {
      "id": "tpl-0123456789abcdef0123",
      "title": "Orchid field guide",
      "classification": ["Poster", "Public Science Communication", "Botanical Education & Species Introduction", "Botany", "Moth Orchid", "Minimal", "Pink"],
      "images": ["items/poster/tpl-0123456789abcdef0123/assets/reference.png"]
    }
  ]
}
```

Use the proposed catalog labels in Type, Scenario, Purpose, Domain, Subject, Visual Style, and Color Palette order. Use `—` for an unknown label. Use POSIX image paths relative to the manifest directory, ordered as in `reference_assets`. An item with a blocking problem takes an `issue` string explaining it and may have an empty image list. Run the gallery helper with Python 3.11 or later.

The page shows the proposed classification and all reference pages. The maintainer can mark each template accepted or rejected and optionally enter a reason. The **Approve all** button (`#approve-all`) marks all selectable templates accepted, including items provisionally marked rejected. Changing a decision clears its previous reason. Check the reasons before confirming. On a save conflict, compare the differences shown on the page and reload the saved decisions before editing again. The online page checks the latest saved decisions before each export. If another tab changed a decision or reason, reload and review the differences before exporting.

If the maintainer can reach this machine’s loopback address, start the gallery from the manifest. The default enables local autosave. With a remote runner, blocked loopback access or no background processes, go directly to the private static export below. Never expose the review service on a public interface.

```text
python "DX-ms-command/commands/merge/scripts/review_gallery.py" "REVIEW_DIR/manifest.json"
```

Run the gallery on the maintainer’s machine and share its returned loopback `url` as the primary link in the first reply that presents the gallery. Keep the manifest path for this chat's active review. The page saves changes locally and restores them on reload. In the language the maintainer is using, explain that accepted templates will be published to `AIXIO/DesignX-MS` `master` after technical validation. Ask them to finish selecting, wait for the page to report the save, and reply with the equivalent of “continue” in the chat.

When the maintainer replies **continue** or the equivalent in their language, take the current selection from that review session.

```text
python "DX-ms-command/commands/merge/scripts/review_gallery.py" "REVIEW_DIR/manifest.json" --saved
```

The reply confirms the saved choices and authorizes publishing the accepted templates that pass validation. Verify that the issue still identifies the same pinned source and template ID set. If either changed, refresh the review before using any saved choices. Record the decisions and continue directly through validation and merge. Keep undecided items pending and the issue open when items remain. If there are no saved decisions yet, show the active page and ask the maintainer to finish saving their choices. Use `--stop` for the same manifest when the workflow is complete or the maintainer cancels it.

If the review link is unavailable, check the same manifest with `--status` and start the gallery again. For offline or remote use, generate the static page and share it privately. If HTML delivery is unavailable, present the same ordered images, IDs, source revision and decisions in a private chat or local viewer. If the images cannot be inspected, keep the affected items pending. Only a clear maintainer decision or validated export authorizes publication. A bare “continue” requires an active review with saved choices.

```text
python "DX-ms-command/commands/merge/scripts/review_gallery.py" "REVIEW_DIR/manifest.json" --output "REVIEW_DIR/review.html"
```

In either gallery mode, an exported review JSON or an explicit reply accepting named templates or all selectable templates in the pinned gallery also confirms the choices. Validate an exported selection with the gallery helper.

```text
python "DX-ms-command/commands/merge/scripts/review_gallery.py" "REVIEW_DIR/manifest.json" --selection "SELECTION_FILE"
```

Use `selected_ids` for accepted templates and `rejected_ids` for explicit rejections. The optional `reasons` object maps decided template IDs to the maintainer's nonblank reasons. A legacy `selected_ids` export remains valid. Items outside both lists remain pending, and a template can appear in only one list. Keep reasons with the private review decisions. Acceptance through any of these methods authorizes the same publication to `AIXIO/DesignX-MS` `master` after technical validation. If the author posts a new revision afterward, apply the history filter again before generating a checklist.

## Record review decisions

Confirmed decisions and reasons are read-only. Replaying the same decision and reason is safe. If either differs, the entire batch fails. Read back the conflicting item, report the discrepancy and filter out confirmed items before retrying the remaining decisions.

Record each explicit acceptance or rejection when the maintainer returns their choices. Leave undecided items pending and track any technical blockers separately. Store the signed-in reviewer, contributor, template ID, original `content_sha256`, decision, UTC decision time and pinned source coordinates. Include a review reason when the maintainer gives one.

Write one entry per completed decision to `DECISION_ENTRIES` as a JSON array. Each entry includes `contributor`, `item_id`, `content_sha256`, `decision` (`approved` or `rejected`), `timestamp` (RFC 3339 with an explicit time zone), `discussion_url`, `source_repo`, `source_revision`, and `source_operations_path`. Include `source_event_id` and `reason` when available.

```text
python "DX-ms-command/commands/merge/scripts/review_decisions.py" --database "REVIEW_DB" record --reviewer "REVIEWER_ACCOUNT" --entries "DECISION_ENTRIES"
```

Commit the consistent SQLite snapshot to `reviews/review-decisions.sqlite3` in the verified private Dataset with the pinned private head as `parent_commit`. Download the database from the new commit and use the helper's `list --reviewer "REVIEWER_ACCOUNT"` action to verify that the decisions were saved. If the head moved, load the latest snapshot and replay the entries. If the private save fails, retain the local decisions and retry the save. Publication follows verified persistence of the corresponding approval in the private ledger. If the save remains blocked, report the unsynced decision and its blocker.

## Validate and repair approved templates one at a time

Process approved templates sequentially in pinned author operation order, including approvals resumed from the private ledger. Start from a clean staging copy for each template. Complete the comparison, repairs, and validation for that template before starting the next one.

- **Check the reference and classification.** Inspect every original image at a readable size. Compare the seven labels in the author catalog and the metadata with what the images show and with the official taxonomy. For inaccurate or missing labels, run the classification workflow in [classify-design-figure](../../../classify-design-figure/SKILL.md) for this one template and apply its taxonomy and archive schema to the staged record. When Type changes, update the staged logical folder and every catalog, search, and browse path that references it.
- **Check `SKILL.en.md`.** Compare the submitted English instructions with all source pages. Verify that the prompt is self-contained, uses the correct layout and communication goal, and has one complete prompt per page in source order. Check copy and identity handling against [rewrite-reverse-image-prompt](../../../rewrite-reverse-image-prompt/SKILL.md). If instructions are missing, inaccurate, incomplete, or depend on the original reference being attached, use that Skill with the original ordered images to rewrite `SKILL.en.md`. Keep correct instructions as supplied. Keep the display language consistent across related pages.
- **Verify the repaired item.** Recheck the catalog labels, metadata, prompt, assets, and ordered-image digest together. Preserve the original image bytes and template ID for classification or wording repairs. Record the pinned author repository, revision, and original item ID as provenance. Preserve any supplied attribution and license and honor documented usage restrictions. Record which fields changed and why. Keep the maintainer's approval when reporting technical blockers for an item.

## Apply an authorized merge

Continue from the recorded decisions and stage every accepted template that passed technical validation. Read the official catalog, search index and affected assets at the same pinned official revision. Load the private review database and confirm the saved approvals and previously applied updates before staging.

Use the maintainer's effective time when supplied. Otherwise, record the verified official commit's creation time in UTC as the effective time. Convert supplied local times using the indicated zone, with `Asia/Shanghai` for Beijing time. Clarify an ambiguous supplied time. Retain the effective instant across retries.

Prepare `approved_operations` as a local JSON array containing one `add` per approved template. Each entry includes its final `item_id`, logical `path`, `bundle_path`, `bundle_sha256`, and the canonical `discussion_url`. In `source`, include the pinned author `repo_id`, `revision`, and repository-relative `operations_path`. Include the author row’s `event_id` when available. Keep this batch and the effective time in the private review working directory until the database write has been verified. [Official update format](../../designx-dataset-release/references/file-formats.md#private-official-update-records)

Generate a WebP for every approved reference image in `reference_assets` order, starting at `previews/<item_id>/001.webp`. Set each template’s browse `preview` to its first file and `pages` to its image count. Verify the full sequence before publishing.

Publish the approved ZIPs, WebP previews, `catalog.json`, matching `search-index.sqlite3`, and all three `browse/` indexes in one guarded commit to `master` in `AIXIO/DesignX-MS`. The browse indexes cover the official inventory. Supply the pinned official head as `parent_commit`. Identify the issue and approved batch in the commit title so the commit can be found after a timeout. If the head moved, recheck the live catalog and private records before staging again. Verify the commit on the official branch by reading back every affected preview, the catalog, indexes and bundle hashes. An explicitly requested Git push uses the same approved files and expected parent. [Dataset format](../push/references/dataset-format.md) · [ModelScope Git workflow](../../designx-dataset-release/references/modelscope-git.md#stage-commit-and-push)

Record the verified official commit in the private review database. The helper assigns separate official event IDs and one round for the merge commit. Save the database snapshot to the private Dataset with its expected parent and verify the rows in the committed snapshot. If the database head moved, load its latest copy and replay the batch there. If official publication succeeded and the private write failed, verify the already-published commit against the saved batch and retry the database write. Reuse the verified public commit on recovery.

```text
python "DX-ms-command/commands/merge/scripts/review_updates.py" --database "REVIEW_DB" append --entries "APPROVED_OPERATIONS" --contributor "AUTHOR_ACCOUNT" --official-commit "PUBLISHED_COMMIT_SHA" --at "EFFECTIVE_MERGE_TIME"
```

The append receipt lists operations for the requested commit under `operations`, including same-commit retries. `added` counts only new rows. Check `previously_applied` separately for items linked to earlier commits and verify them against their original commits.

Report the applied template IDs, official commit link, effective time, any repairs or pending items, and the private update record status.

## Close the reviewed issue

Close the matching issue in `AIXIO/DesignX-MS` once every in-scope item is resolved. A recorded rejection, a verified official duplicate, or a verified previously applied update resolves the item. For each new acceptance, verify the decision, the official commit, and its matching applied-update record in the committed private ledger. Leave the issue open while any item still needs a decision, a newer submission revision is unresolved, or an accepted template still needs validation, publication, or ledger verification.

Open the verified issue with the maintainer's signed-in ModelScope browser. Recheck its dataset, contributor and pinned source link. If the issue remains open and the page offers a close or resolve action, use it once and reload to confirm the status. Treat an already closed issue as complete once all required decisions, merges and ledger entries are verified. If the action is missing, fails or cannot be verified, report the merge result and the outstanding issue status separately. Preserve the issue and its history.

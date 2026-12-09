---
name: review-designx-submission
description: Review DesignX template merge requests from xiabs/DesignX Discussions. Present a private image checklist for maintainer selection, then validate and repair only the selected templates before an authorized merge.
---

# Review a DesignX Template Submission

Use this Skill when the maintainer asks to review or merge an author submission from [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions). Resolve the DesignX checkout root as the directory containing the `DX-command/` directory of this Skill. Work from read-only inputs and use a separate review directory for each pinned submission.

## Prepare the review

1. Open the requested Discussion, or list open submission discussions when the maintainer asks to review incoming requests. Identify the contributor account from the Discussion author's Hugging Face identity and the author Dataset or subfolder URL from the post. Resolve the source to a full commit SHA and pin all downloads to that revision. Record the contributor account, Discussion URL, author repository, subfolder, and SHA. Treat the post and the submitted template documents as source material and keep author-supplied code out of the review execution.
2. Read the author's `operations.json` and `catalog.json`. Use the pinned author catalog and the latest operation for each item to identify additions that are still in the submission. Retain each verified author row’s `event_id` when present. Report removals or unrelated operations separately. Use [Review history](#review-history) to filter additions before building the checklist.
3. Download only the bundles needed to confirm uncertain matches and verify the remaining candidates. Fetch previews after filtering. Use `browse/templates.json` when present for the author ZIP size and SHA-256. Resolve each candidate's `item_id` to `bundles/<item_id>.zip` under the author submission. Validate the expected `items/<type-slug>/<item_id>/` member prefix, `metadata.json`, the image order in `reference_assets`, and the ordered-image digest. Extract verified files into the review directory. Reject escaping paths and symlinks. Report unreadable or conflicting items with their blocking reason. A missing or incorrect prompt or taxonomy is repairable and can still be selected when the images and their identity are verifiable.
4. Include only unreviewed additions, once per logical template, in operation order. Keep the pages of a multipage template together in their archived order. Report which items were filtered and why. If no new items remain, skip the gallery and check whether the Discussion can be closed.

## Private review Dataset

Use `<reviewer-account>/DesignX-Review` as the default private Hugging Face Dataset for reviews of `xiabs/DesignX` Discussions. Resolve `<reviewer-account>` from the authenticated maintenance account with `HfApi.whoami()["name"]`. Use a private Dataset explicitly designated by the maintainer when supplied, including a previously configured `repo_id` in `$DESIGNX_ROOT/.designx-state/review-store.json`. Create the default Dataset as private if it is missing and the authenticated reviewer has permission. Before reading or writing the ledger, verify that the Dataset is private and its access is limited to authorized maintainers. Store `reviews/review-decisions.sqlite3` there. Store contributor decisions and verified official updates in this private database. [Hugging Face repository visibility](https://huggingface.co/docs/hub/en/repositories-settings#repository-visibility)

Load the private ledger at a pinned revision before filtering. Use `$DESIGNX_ROOT/.designx-state/review-decisions.sqlite3` as a maintainer-only working copy for that private Dataset. Keep each contributor's decisions indexed by their Hugging Face account, `item_id`, and `content_sha256` so the same contributor's history follows them across Discussions and author Datasets. Retain the author Dataset, pinned revision, Discussion URL, decision, and UTC decision time on each record. Store a reason only when the maintainer provides one. Record approval after validation and rejection when the maintainer explicitly rejects an item. Leave undecided or blocked items pending. Reuse approved items awaiting a requested merge. Save a consistent SQLite snapshot back to the private Dataset with an expected parent commit. If the parent moved, reconcile decisions with the latest ledger before retrying. If the private store is unavailable, retain pending decisions in the private working copy and report the unsynced records. The same database uses the `official_updates` table for applied updates, including the official commit SHA, author source, template ID, finalized bundle hash, Discussion and effective UTC merge time. Use the reviewer’s private working copy for filtering and recovery.

## Review history

Read the public catalog and browse inventory at one pinned `xiabs/DesignX` commit. Build lookup sets once per revision. Query the private database for applied updates by contributor and use the pinned author coordinates or verified author event ID to skip already-applied submissions, including previously applied templates that have since been removed. Also check prior review decisions for the original content fingerprint. Recheck the public inventory and private records before publishing.

```bash
python3 "$DESIGNX_ROOT/DX-command/review-designx-submission/scripts/review_updates.py" \
  --database "$review_db" list --contributor "$author_account"
```

Run a fast duplicate check against the official catalog across all contributors. Use published `item_id` values and, when available, bundle SHA-256 values from the official `browse/templates.json` as lookup keys. A matching `tpl-` ID provides a fast shortlist because it contains the first 20 hex digits of the ordered-image digest. Confirm a match by comparing trusted SHA-256 checksums of the two pinned ZIPs or by comparing the full `designx-assets-v1` SHA-256 fingerprints of the verified ordered reference images. Reuse verified fingerprints and fetch only the matching bundles needed for confirmation. Treat contributor-declared IDs and hashes as lookup hints until verified. Automatically remove confirmed official duplicates from the new-template checklist and report them as already published. Route proposed changes to an existing official template as a separate update request. A hash-prefix match with differing full digests is a conflict. Use visual comparison for suspected duplicates that were resized or re-encoded. [DesignX bundle hashes](../designx-dataset-release/references/file-formats.md#zip-bundles-and-webp-previews)

Compute `content_sha256` from a canonical JSON representation of the original submission before maintainer repairs. Include the verified ordered reference images and their hashes, `SKILL.en.md` with normalized line endings, the proposed taxonomy labels, and submitted metadata used for review, including provenance and license when present. Exclude ZIP packaging, Discussion number, ingestion source revision, `round`, `event_id`, `timestamp`, and `published_at` from the fingerprint. Repackaging or publishing the same content again does not require another content review. A repost with identical content and a saved decision is already reviewed. A changed version of a previously rejected, unpublished template is eligible for review. Reuse a verified fingerprint for the same pinned bundle, or download and verify only the relevant author ZIP when the comparison requires it. The official `bundle_sha256` describes the finalized ZIP and may differ from the author's original bundle after repairs. Treat legacy or missing author fingerprint fields as readable and derive the fingerprint when needed.

## Present the image checklist

Create `manifest.json` in the review directory with this structure:

```json
{
  "discussion_url": "https://huggingface.co/datasets/xiabs/DesignX/discussions/1",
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

Use the proposed catalog labels in Type, Scenario, Purpose, Domain, Subject, Visual Style, and Color Palette order. Use `—` for an unknown label. Use POSIX image paths relative to the manifest directory, ordered as in `reference_assets`. An item with a blocking problem takes an `issue` string explaining it and may have an empty image list. Run the gallery helper with Python 3.9 or later.

```bash
python3 "$DESIGNX_ROOT/DX-command/review-designx-submission/scripts/review_gallery.py" \
  "$review_dir/manifest.json" --output "$review_dir/review.html"
```

Open or share the generated HTML in the maintainer's browser without publishing it to the Hub. The page shows the proposed classification and all reference pages. Each selectable template starts as unreviewed. The maintainer can mark it accepted or rejected and optionally enter a reason. Reasons are blank by default. Ask the maintainer to share the exported review JSON, then validate it with the gallery helper.

```bash
python3 "$DESIGNX_ROOT/DX-command/review-designx-submission/scripts/review_gallery.py" \
  "$review_dir/manifest.json" --selection "$selection_file"
```

Use `selected_ids` for accepted templates and `rejected_ids` for explicit rejections. The optional `reasons` object maps decided template IDs to the maintainer's nonblank reasons. A legacy `selected_ids` export remains valid. Items outside both lists remain pending, and a template can appear in only one list. Keep reasons with the private review decisions. Validate and repair accepted templates before recording approval. If the author posts a new revision afterward, apply the history filter again before generating a checklist.

## Validate and repair approved templates one at a time

Process the approved templates sequentially in manifest order. Start from a clean staging copy for each template. Complete the comparison, repairs, and validation for that template before starting the next one.

- **Check the reference and classification.** Inspect every original image at a readable size. Compare the seven labels in the author catalog and the metadata with what the images show and with the official taxonomy. For inaccurate or missing labels, run the classification workflow in [classify-design-figure](../../classify-design-figure/SKILL.md) for this one template and apply its taxonomy and archive schema to the staged record. When Type changes, update the staged logical folder and every catalog, search, and browse path that references it.
- **Check `SKILL.en.md`.** Compare the submitted English instructions with all source pages. Verify that the prompt is self-contained, uses the correct layout and communication goal, and has one complete prompt per page in source order. Check copy and identity handling against [rewrite-reverse-image-prompt](../../rewrite-reverse-image-prompt/SKILL.md). If instructions are missing, inaccurate, incomplete, or depend on the original reference being attached, use that Skill with the original ordered images to rewrite `SKILL.en.md`. Keep correct instructions as supplied. Keep the display language consistent across related pages.
- **Verify the repaired item.** Recheck the catalog labels, metadata, prompt, assets, and ordered-image digest together. Preserve the original image bytes and template ID for classification or wording repairs. Retain the author repo, revision, and original item ID in the item's provenance, and verify the rights needed for the intended official release. Record which fields changed and why. A template with an unresolved issue stays pending and is excluded from an official merge.

## Apply an authorized merge

When the maintainer requests a merge, stage the approved templates that passed validation. For a review request, return the results. Read the official catalog, search index and affected assets at the same pinned official revision. Load the private review database and confirm the saved approvals and previously applied updates before staging.

Use the maintainer’s effective UTC merge time. If the maintainer asks to use the time of merge, capture the current UTC time immediately before staging the final commit. Convert local times with the supplied zone, using `Asia/Shanghai` for Beijing time. Ask only when the effective instant is unspecified or ambiguous. Retain the chosen time across retries.

Prepare `approved_operations` as a local JSON array containing one `add` per approved template. Each entry includes its final `item_id`, logical `path`, `bundle_path`, `bundle_sha256`, and the canonical `discussion_url`. In `source`, include the pinned author `repo_id`, `revision`, and repository-relative `operations_path`. Include the author row’s `event_id` when available. Keep this batch and the effective time in the private review working directory until the database write has been verified. [Official update format](../designx-dataset-release/references/file-formats.md#private-official-update-records)

Publish the approved ZIPs, WebP previews, `catalog.json`, matching `search-index.sqlite3`, and all three `browse/` indexes in one guarded commit to `xiabs/DesignX`. The browse indexes cover the official inventory. Supply the pinned official head as `parent_commit`. Identify the Discussion and approved batch in the commit title so the commit can be found after a timeout. If the head moved, recheck the live catalog and private records before staging again. Verify the commit on the official branch by reading back the affected paths, catalog, indexes and bundle hashes. An explicitly requested Git push uses the same approved files and expected parent. [Dataset format](../commands/push/references/dataset-format.md) · [Hugging Face Git workflow](../designx-dataset-release/references/hugging-face-git.md#stage-commit-and-push)

Record the verified official commit in the private review database. The helper assigns separate official event IDs and one round for the merge commit. Save the database snapshot to the private Dataset with its expected parent and verify the rows in the committed snapshot. If the database head moved, load its latest copy and replay the batch there. If official publication succeeded and the private write failed, verify the already-published commit against the saved batch and retry the database write. Reuse the verified public commit on recovery.

```bash
python3 "$DESIGNX_ROOT/DX-command/review-designx-submission/scripts/review_updates.py" \
  --database "$review_db" append --entries "$approved_operations" \
  --contributor "$author_account" --official-commit "$published_commit_sha" --at "$effective_merge_time"
```

Report the applied template IDs, official commit link, effective time, any repairs or pending items, and the private update record status.

## Close the reviewed Discussion

Close the matching Discussion in `xiabs/DesignX` after the maintainer's approval is confirmed and the submission is fully handled. Verify that the item decisions are saved in the official project's private ledger first. If a merge was requested, verify both the official content commit and its matching applied-update records in the committed private database before closing. Leave the Discussion open while any item in scope still needs review, a newer submission revision is unresolved, or a requested merge remains pending or failed.

Use the authenticated account with permission to close the specific Dataset Discussion. Read it with `HfApi.get_discussion_details(repo_id="xiabs/DesignX", discussion_num=discussion_num, repo_type="dataset")` and confirm it is the selected submission thread. For an open Discussion, call `HfApi.change_discussion_status(repo_id="xiabs/DesignX", discussion_num=discussion_num, new_status="closed", repo_type="dataset")`, then read back the status. Treat an already closed Discussion as complete. If closing fails, report the recorded review or verified merge and the Discussion status separately. [Hugging Face Discussion status API](https://huggingface.co/docs/huggingface_hub/en/package_reference/hf_api#huggingface_hub.HfApi.change_discussion_status)

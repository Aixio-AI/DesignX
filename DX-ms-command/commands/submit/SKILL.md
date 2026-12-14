---
name: ms-submit
description: ModelScope (魔搭). Use for dx submit or an author's request to send all eligible new templates together to the official DesignX library, main folder, or public directory for maintainer review.
---

# dx submit

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

## Collect all new templates

A request to submit sends every eligible new template in the author's current workspace together in one issue. Build the full batch automatically and proceed directly to publication. A request only to list pending templates returns the list and ends there.

Use the current workspace when its `catalog.json`, `search-index.sqlite3`, and `operations.json` are valid. Read the author’s catalog and log from that snapshot. Identify inherited templates using the official catalog revision from the most recent `dx sync-upstream` commit, or the original clone or fork revision if the fork has not been synchronized. The author log’s historical `base.revision` can predate that snapshot. Include each author-added `item_id` once when its latest operation is an addition and it is still in the author catalog. Exclude inherited entries, removals, and IDs already present in the current official catalog. Keep the resulting IDs and versions for the final readback. If the batch is empty, report that there are no new templates to submit and finish before uploading or opening an issue.

When the author log includes other operations, stage a submission subfolder with its own `operations.json`, a `base` identifying the pinned upstream catalog, and the full batch of eligible additions. Copy each original `event_id` when present and preserve operation timestamps and grouping, numbering distinct batches from 1 within the submission log. Keep the author's complete history in place.

## Publish the submission files

Use the contributor’s ModelScope CLI session for uploads and the same account in the browser for issues. If sign-in is needed, follow the [ModelScope access-token login](../SKILL.md#sign-in-to-modelscope).

If the personal Dataset is missing and the local workspace already has valid `catalog.json`, `search-index.sqlite3` and `operations.json`, publish that workspace to initialize the destination with [dx push](../push/SKILL.md). Use the returned personal commit URL for the checks below.

Reuse an existing personal Dataset revision when its pinned folder contains exactly the eligible template IDs and versions for this submission. Compare event IDs when available and verify the bundle hashes. When a new package is needed, call [`dx push`](../push/SKILL.md) once with the complete batch and the pinned personal parent revision used for staging. Use a fresh self-contained subfolder when publishing the batch at the root or a previous submission path would replace other records. Keep each eligible template’s original ID and timestamp.

Before opening the issue, resolve the returned commit URL and confirm that the submission at that path has exactly the batch’s eligible IDs, matching bundle hashes, and accessible records and previews. Reuse that URL when resuming after a successful upload.

## Submit the verified revision

1. Save the exact ModelScope URL returned by `dx push`, including its full revision and any subfolder path. Recheck the files at that revision with the [pinned download helper](../../designx-dataset-release/references/protocol.md#template-access). A browser may show the current branch even for a link with revision parameters. Use the recorded SHA for all comparisons.
2. Open [xiabin/DesignX feedback](https://www.modelscope.cn/datasets/xiabin/DesignX/feedback) on ModelScope in the contributor's signed-in browser. If the deep link is unavailable, open the [dataset](https://www.modelscope.cn/datasets/xiabin/DesignX) and choose the feedback or issues tab. Check open and closed issues from this contributor for the same pinned link in the opening post. Reuse any match.
3. Otherwise use the page's new issue action once. Give it a short title identifying the additions, and put the pinned URL alone in the body. Read back the issue author, dataset and pinned link. If submission timed out, check for a matching issue before retrying.
4. Return the submission link and the verified issue URL. Record the issue as `https://www.modelscope.cn/datasets/xiabin/DesignX/feedback/issueDetail/<number>`. If the browser, permissions or issue controls are unavailable, report the uploaded revision separately and supply the prepared title and link. Treat the issue as pending until verified.

The maintainer reviews submissions and closes resolved issues through the [merge Skill](../merge/SKILL.md).

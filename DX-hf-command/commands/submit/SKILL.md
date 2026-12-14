---
name: submit
description: Use for dx submit or an author's request to send all eligible new templates together to the official DesignX library, main folder, or public directory for maintainer review.
---

# dx submit

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

## Collect all new templates

A request to submit sends every eligible new template in the author's current workspace together in one Discussion. Build the full batch automatically and proceed directly to publication. A request only to list pending templates returns the list and ends there.

Use the current workspace when its `catalog.json`, `search-index.sqlite3`, and `operations.json` are valid. Read the author’s catalog and log from that snapshot. Identify inherited templates using the official catalog revision from the most recent `dx sync-upstream` commit, or the original clone or fork revision if the fork has not been synchronized. The author log’s historical `base.revision` can predate that snapshot. Include each author-added `item_id` once when its latest operation is an addition and it is still in the author catalog. Exclude inherited entries, removals, and IDs already present in the current official catalog. Keep the resulting IDs and versions for the final readback. If the batch is empty, report that there are no new templates to submit and finish before uploading or opening a Discussion.

When the author log includes other operations, stage a submission subfolder with its own `operations.json`, a `base` identifying the pinned upstream catalog, and the full batch of eligible additions. Copy each original `event_id` when present and preserve operation timestamps and grouping, numbering distinct batches from 1 within the submission log. Keep the author's complete history in place.

## Publish the submission files

Use the contributor’s authenticated session for uploading files and opening the Discussion. If sign-in is needed, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face).

If the personal Dataset is missing and the local workspace already has valid `catalog.json`, `search-index.sqlite3` and `operations.json`, publish that workspace to initialize the destination with [dx push](../push/SKILL.md). Use the returned personal commit URL for the checks below.

Reuse an existing personal Dataset revision when its pinned folder contains exactly the eligible template IDs and versions for this submission. Compare event IDs when available and verify the bundle hashes. When a new package is needed, call [`dx push`](../push/SKILL.md) once with the complete batch and the pinned personal parent revision used for staging. Use a fresh self-contained subfolder when publishing the batch at the root or a previous submission path would replace other records. Keep each eligible template’s original ID and timestamp.

Before opening the Discussion, resolve the returned commit URL and confirm that the submission at that path has exactly the batch’s eligible IDs, matching bundle hashes, and accessible records and previews. Reuse that URL when resuming after a successful upload.

## Submit the verified revision

Look for an existing Discussion by this contributor on `xiabs/DesignX` with the same pinned URL in its opening comment, including closed Discussions. Use `HfApi.get_repo_discussions` with `author` set to the contributor and inspect matching candidates with `get_discussion_details`. Set `repo_type="dataset"` on both requests. Reuse a match. Otherwise create one Discussion with a title identifying the additions and the pinned URL as its entire body. The SDK works on hosts whose `hf` CLI has no Discussions command.

```python
from huggingface_hub import HfApi

api = HfApi(token=True)
discussion = api.create_discussion(
    repo_id="xiabs/DesignX", repo_type="dataset",
    title=title, description=submission_url,
)
```

Read back the Discussion to verify the submission link. If creation timed out, repeat the lookup before retrying. Return the pinned submission URL and the Discussion URL. The maintainer reviews submissions, publishes accepted templates, and closes the Discussion through the [merge Skill](../merge/SKILL.md).

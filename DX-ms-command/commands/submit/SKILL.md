---
name: ms-submit
description: ModelScope. Use for dx submit or an author's request to send all eligible new templates together to the official DesignX library, main folder, or public directory for maintainer review.
---

# dx submit

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

## Collect all new templates

A request to submit sends every eligible new template in the author's current workspace together in one issue. Build the full batch automatically and proceed directly to publication. A request only to list pending templates returns the list and ends there.

Use the current workspace when its `catalog.json`, `search-index.sqlite3`, and `operations.json` are valid. Read the author’s catalog and log from that snapshot. Identify inherited templates using the official catalog revision from the most recent `dx sync-upstream` commit, or the original clone or fork revision if the fork has not been synchronized. The author log’s historical `base.revision` can predate that snapshot. Include each author-added `item_id` once when its latest operation is an addition and it is still in the author catalog. Exclude inherited entries, removals, and IDs already present in the current official catalog. Keep the resulting IDs and versions for the final readback. If the batch is empty, report that there are no new templates to submit and finish before uploading or opening an issue.

## Use the personal Dataset root

Keep the full author history and all hosted templates together at the personal Dataset root. Never create a `submissions/` directory or a separate copy of the catalog, log, indexes, previews or bundles for review.

Use the contributor’s ModelScope CLI session for uploads and the same account in the browser for issues. If sign-in is needed, follow the [ModelScope access-token login](../SKILL.md#sign-in-to-modelscope).

Reuse a pinned root revision that already contains the eligible versions, even when it includes other templates. If publication is needed, reconcile existing root records with [dx pull](../pull/SKILL.md) using the bare Dataset ID in `--repo`, then run [dx push](../push/SKILL.md) once with `--path .` to override any saved folder. For a missing Dataset, initialize it directly from the complete workspace with the same push. Preserve unrelated records, original event IDs, timestamps and rounds.

Verify each eligible ID against the same root revision. Check the latest add operation and its event ID when available, catalog membership, browse row, bundle hash and page previews. Resolve mismatches before submitting. Reuse the verified revision on retries.

## Submit the verified revision

Put the personal Dataset root URL with its full 40-character commit SHA on the first line of the opening post. After a blank line, list each eligible template ID once in operation order as a Markdown bullet. The list defines the review scope. Replace the example account, repository, revision and IDs with the verified values.

```text
https://www.modelscope.cn/datasets/<owner>/DesignX-dev/files?revision=<full-commit-sha>

- tpl-0123456789abcdef0123
- tpl-abcdef0123456789abcd
```

1. Save the exact ModelScope URL returned by `dx push`, including its full revision at the repository root. Recheck the files at that revision with the [pinned download helper](../../designx-dataset-release/references/protocol.md#template-access). A browser may show the current branch even for a link with revision parameters. Use the recorded SHA for all comparisons.
2. Open [AIXIO/DesignX-MS feedback](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/feedback) on ModelScope in the contributor's signed-in browser. If the deep link is unavailable, open the [dataset](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS) and choose the feedback or issues tab. Check open and closed issues from this contributor for the same pinned root URL and set of listed IDs in the opening post. Reuse a match only when both agree.
3. Otherwise use the page's new issue action once. Give it a short title identifying the additions, and use the complete post above as the body. Read back the issue author, Dataset, URL and IDs. If submission timed out, check for a matching issue before retrying.
4. Return the submission link and the verified issue URL. Record the issue as `https://www.modelscope.cn/datasets/AIXIO/DesignX-MS/feedback/issueDetail/<number>`. If the browser, permissions or issue controls are unavailable, report the uploaded revision separately and supply the prepared title and complete post. Treat the issue as pending until verified.

The maintainer reviews submissions and closes resolved issues through the [merge Skill](../merge/SKILL.md).

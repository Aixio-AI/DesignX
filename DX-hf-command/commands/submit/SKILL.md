---
name: submit
description: Use for dx submit or an author's request to send all eligible new templates together to the official DesignX library, main folder, or public directory for maintainer review.
---

# dx submit

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

## Collect all new templates

A request to submit sends every eligible new template in the author's current workspace together in one Discussion. Build the full batch automatically and proceed directly to publication. A request only to list pending templates returns the list and ends there.

Use the current workspace when its `catalog.json`, `search-index.sqlite3`, and `operations.json` are valid. Read the author’s catalog and log from that snapshot. Identify inherited templates using the official catalog revision from the most recent `dx sync-upstream` commit, or the original clone or fork revision if the fork has not been synchronized. The author log’s historical `base.revision` can predate that snapshot. Include each author-added `item_id` once when its latest operation is an addition and it is still in the author catalog. Exclude inherited entries, removals, and IDs already present in the current official catalog. Keep the resulting IDs and versions for the final readback. If the batch is empty, report that there are no new templates to submit and finish before uploading or opening a Discussion.

## Use the personal Dataset root

Keep the full author history and all hosted templates together at the personal Dataset root. Never create a `submissions/` directory or a separate copy of the catalog, log, indexes, previews or bundles for review.

Use the contributor’s authenticated session for uploading files and opening the Discussion. If sign-in is needed, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face).

Reuse a pinned root revision that already contains the eligible versions, even when it includes other templates. If publication is needed, reconcile existing root records with [dx pull](../pull/SKILL.md) using the bare Dataset ID in `--repo`, then run [dx push](../push/SKILL.md) once with `--path .` to override any saved folder. For a missing Dataset, initialize it directly from the complete workspace with the same push. Preserve unrelated records, original event IDs, timestamps and rounds.

Verify each eligible ID against the same root revision. Check the latest add operation and its event ID when available, catalog membership, browse row, bundle hash and page previews. Resolve mismatches before submitting. Reuse the verified revision on retries.

## Submit the verified revision

Put the personal Dataset root URL with its full 40-character commit SHA on the first line of the opening post. After a blank line, list each eligible template ID once in operation order as a Markdown bullet. The list defines the review scope. Replace the example account, repository, revision and IDs with the verified values.

```text
https://huggingface.co/datasets/<owner>/DesignX-dev/tree/<full-commit-sha>

- tpl-0123456789abcdef0123
- tpl-abcdef0123456789abcd
```

Check open and closed [DesignX Discussions](https://huggingface.co/datasets/AIXIO/DesignX/discussions) by the same contributor with `HfApi.get_repo_discussions` and `get_discussion_details`. Reuse a thread only when the pinned root URL and the set of listed IDs both match. Otherwise use `HfApi.create_discussion` on `AIXIO/DesignX` with a short title and the complete post above as the description. Use `repo_type="dataset"` throughout.

Read back the author, URL and IDs. If creation times out, repeat the lookup before retrying. Return the verified revision and Discussion links. The maintainer handles review and closure through the [merge Skill](../merge/SKILL.md).

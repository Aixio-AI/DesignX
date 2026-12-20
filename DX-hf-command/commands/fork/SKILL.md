---
name: fork
description: Use for dx fork or a request to create a personal public Hugging Face Dataset seeded with the official DesignX catalog and search index and a separate personal operation log.
---

# dx fork

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Use this command to seed a personal library from the official DesignX snapshot. To publish an existing local library with all three valid author records, use [dx push](../push/SKILL.md).

Use the user's Hugging Face CLI session on the host running DesignX. If sign-in is needed, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face) with permission to create the personal Dataset.

From the DesignX root, run `python dx --platform hf fork`. The default public Dataset is `<logged-in-user>/DesignX-dev`. If the user supplies another name, use `python dx --platform hf fork --name <dataset-name>` under the same account.

The command copies the exact bytes of `catalog.json` and `search-index.sqlite3` from a single commit on `AIXIO/DesignX`’s `main` into the Dataset root. It initializes a personal `operations.json` with an empty operations array and that official commit as its base. Template images, previews, and bundles stay upstream.

If the destination already contains different records, preserve them and report the conflict. Use the command result to give the user the destination Dataset URL and the official source revision.

When the user wants to edit this fork locally, run [dx pull](../pull/SKILL.md) with the returned Dataset ID in the chosen workspace before making changes. This records the personal revision used to check later pushes.

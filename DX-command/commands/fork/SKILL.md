---
name: fork
description: Use for dx fork or a request to create a personal public Hugging Face Dataset seeded with the official DesignX catalog and search index and a separate personal operation log.
---

# dx fork

Use this command to seed a personal library from the official DesignX snapshot. To publish an existing local library with all three valid author records, use [dx push](../push/SKILL.md).

Use the user's Hugging Face CLI session on the host running DesignX. For a missing or expired login, ask the user to run `hf auth login` there and enter a token with write access in the terminal. Keep credentials in the Hugging Face CLI and out of the chat and checkout.

From the DesignX root, run `./dx fork`. The default public Dataset is `<logged-in-user>/DesignX-dev`. If the user supplies another name, use `./dx fork --name <dataset-name>` under the same account.

The command copies the exact bytes of `catalog.json` and `search-index.sqlite3` from a single commit on `xiabs/DesignX`’s `main` into the Dataset root. It initializes a personal `operations.json` with an empty operations array and that official commit as its base. Template images, previews, and bundles stay upstream.

If the destination already contains different records, preserve them and report the conflict. Use the command result to give the user the destination Dataset URL and the official source revision.

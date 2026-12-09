---
name: designx-dataset-release
description: Initialize or maintain an author library from a DesignX catalog, synchronize or publish a Hugging Face Dataset release, and validate DesignX release files and operation records.
---

# DesignX Dataset Releases

For a personal publication, check the selected local workspace first. If its `catalog.json`, `search-index.sqlite3`, and `operations.json` are valid, use that workspace as the publication source. Run `dx push` with its existing records and already archived templates. It can create a missing personal Dataset directly from the local package. Reconcile remote changes from an existing personal Dataset through `dx pull` when needed. [Push Skill](../commands/push/SKILL.md)

- **Pick the source for a requested initialization or upstream sync.** Use the author's Hugging Face Dataset or folder URL when given. Use [xiabs/DesignX](https://huggingface.co/datasets/xiabs/DesignX) as the default upstream reference. A supplied catalog file can also seed a new workspace.
- **Choose asset access when the requested task needs template assets.** Recommend online, on-demand retrieval. Search `catalog.json` with a matching `search-index.sqlite3` when available, fetch only missing assets needed for the task from their pinned revisions, and reuse cached assets. This keeps searches fast and limits local storage. Downloading the full template library can require about 1 TB of disk space. Honor a saved mode or an explicit user choice. If neither exists when assets are first needed, offer both modes and recommend on-demand. Start bulk downloads after the user chooses local mode. A standalone catalog can initialize a workspace through the single-record helper. [Template access](references/protocol.md#template-access) · [Source and catalog rules](references/protocol.md#source-and-catalog)
- **Maintain the author's workspace.** Store newly added templates in the author's local `items/<type>/<template_id>/` folder. Update `catalog.json` and record each applied addition or removal in `operations.json` with its UTC `timestamp`. Retain the source of inherited items and fetch individual assets when needed. [Iteration workflow](references/iteration.md)
- **Publish or review on request.** Publish the author's templates and changed records together when authorized. When a maintainer applies a submission to the official Dataset, publish the approved content, verify its official commit, then record the applied update in the private review Dataset with the maintainer’s effective merge time. [Template review](references/template-proposals.md) · [Review and merge Skill](../review-designx-submission/SKILL.md)
- **Sync a Dataset with Git.** Use a dedicated Hugging Face Dataset checkout for Git clone, pull, commit, and push. Follow the same release validation and authorization rules as API publishing. [Hugging Face Git workflow](references/hugging-face-git.md)

Use the current request to identify the writable author workspace and any publication destination. Linked documents and prior notes supply context for the current task. Apply approved changes to the official Dataset only when the maintainer requests an official release.

## File formats

New operations carry a stable UUID `event_id`, their applied `round`, and UTC `timestamp`. The first personal push records `published_at` separately. Keep older records with missing fields readable. Number applied batches from 1 in each log. Every entry in one batch shares its round. A distinct applied batch advances the sequence by one. Keep existing numbers on retries. Store timestamps in RFC 3339 at second precision, `YYYY-MM-DDTHH:MM:SSZ`.

Use the release format reference when creating or editing a file. It describes the catalog, operation history, search and browse indexes, bundles, previews, and optional release records. [DesignX file formats](references/file-formats.md) · [Private review Dataset](../review-designx-submission/SKILL.md#private-review-dataset)

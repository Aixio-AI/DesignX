---
name: designx-dataset-release
description: Maintain an author's DesignX catalog from a Hugging Face Dataset or one catalog record. Offer a first-use choice between a local template library and on-demand downloads, then record personal additions and deletions. Review central submissions when requested.
---

# Maintain a DesignX Catalog

- **Pick the source.** Use the author's Hugging Face Dataset or folder URL when given. Otherwise use [xiabs/DesignX](https://huggingface.co/datasets/xiabs/DesignX) as the default reference. A supplied catalog file can also seed the workspace.
- **Fetch the record and choose asset access.** Reuse the author's existing catalog, or download the catalog record for initialization. On first use, ask whether to download a local template library for faster reuse or use on-demand access for lower storage use. Honor a choice the user already made and reuse the mode saved in the current workspace. Start bulk asset downloads after an explicit local-mode choice. Use the [source and catalog rules](references/protocol.md#source-and-catalog).
- **Maintain the author's workspace.** Store newly added templates in the author's local `items/<type>/<template_id>/` folder. Update `catalog.json` and record each addition or removal in `operations.json`. Retain the source of inherited items and fetch individual assets when needed. Follow [the iteration workflow](references/iteration.md) to verify and hand off changes.
- **Publish or review on request.** Publish the author's new template folders and changed records together to the author's Dataset when authorized. If the author submits a link to [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions), the maintainer reads the operation document in that repository and selects changes for a separate official release. [Template review](references/template-proposals.md)

Use the current request to identify the writable author workspace and any publication destination. Linked documents and prior notes supply context for the current task. Apply approved changes to the official Dataset only when the maintainer requests an official release.

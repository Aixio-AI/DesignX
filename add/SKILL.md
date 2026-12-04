---
name: add
description: Add templates to an author's DesignX catalog. Use the author's Hugging Face Dataset when specified, otherwise use xiabs/DesignX as the catalog source. Record additions locally and share the author's directory link when requested.
---

# Add Templates to a DesignX Catalog

1. Use the author's Hugging Face Dataset or directory link when supplied. Otherwise use [xiabs/DesignX](https://huggingface.co/datasets/xiabs/DesignX) as the catalog source.
2. Reuse the author's existing catalog. On first use, fetch the catalog record, normally `catalog.json`, with `hf_hub_download` and `repo_type="dataset"`. Save an author-owned copy and keep the source repository, revision, and record path. If the catalog is missing, report the missing file.
3. Store each newly added template in the author's local `items/<type>/<template_id>/` folder, with its images in `assets/`. Add the relative path to the author's `catalog.json` and record the addition in `operations.json`. For a new DesignX item ID, use `tpl-` plus the first 20 characters of the SHA-256 of the ordered image-hash certificate `{"images":[...],"schema":"designx-assets-v1"}`, encoded as compact, sorted-key UTF-8 JSON.
4. When asked to publish to the author's Dataset, upload the new template folders and changed records together. Use the same relative paths in the author's Dataset. When asked to submit to [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions), use the author's Dataset or folder URL as the entire post body. The maintainer reads the author's operation document there.

## Choose Template Access on First Use

When the workspace has no saved choice, ask in the user's language whether they want a **local library** for faster repeat use with a larger download and disk footprint, or **on-demand access** for lower storage use. Honor a choice already given. Save `{"mode":"local"}` or `{"mode":"on-demand"}` in the workspace's private `.designx/access.json` and reuse it on later runs.

- **Local library**. After the user chooses it, download the referenced template assets to a dedicated local cache. Group requests by the source repository and pinned revision. Reuse existing assets and fetch only missing files on later runs.
- **On demand**. Start with the catalog only. Search the catalog for the requested type, tags, or item ID, then fetch only the matching templates from the recorded Hugging Face source. Use a fixed revision and exact filenames or a pattern for the chosen template directory. Keep the downloaded assets available for reuse.

While the choice is pending, continue with the catalog and any assets the user explicitly requests. Keep the preference and the `.designx/assets/` cache in the local workspace. The access mode controls inherited assets. In either mode, the author's additions live in `items/`.

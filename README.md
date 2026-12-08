# DesignX

DesignX is a set of Codex Skills for turning design references into reusable templates, finding a template for a new brief, and generating a design after you choose a template. It also tracks confirmed choices and helps you maintain your own template library.

[Getting started](#getting-started) · [Where DesignX stores data](#where-designx-stores-data) · [How to use the Skills](#how-to-use-the-skills) · [Worked example](#worked-example) · [Connect a template library](#connect-a-template-library)

## Getting started

Clone the repository, then open the checkout in Codex. These commands use Python 3.11 on macOS or Linux. The catalog search and archive scripts use Pillow.

```bash
git clone https://github.com/JIA-Lab-research/DesignX.git
cd DesignX
python3 -m venv .venv
source .venv/bin/activate
python -m pip install Pillow
```

In Codex, ask it to follow a Skill's `SKILL.md` and provide the relevant inputs, such as a brief, a reference image, a catalog path, or a dataset URL. Ask it to use `.venv/bin/python` when running repository scripts. You can start the worked example with a single reference image.

## Where DesignX stores data

The DesignX checkout that supplies `classify-design-figure/SKILL.md` owns the template cache and preference state. The paths below are relative to that checkout's root and resolve on its host, including when Codex runs elsewhere.

- **Archived templates** live in `items/`, with `catalog.json` at the checkout root.
- **Downloaded templates** live in `.designx-cache/<full-commit>/`. That revision folder holds the catalog, search index, ZIPs under `bundles/`, and extracted templates under `items/`.
- **Confirmed template choices** go into `.designx-state/preferences.sqlite3` for this checkout. Keep preference state private and out of Git commits and dataset releases.

These paths are fixed for the checkout, including when a task specifies a separate working or storage directory. To establish a different data root, use the Skill from that DesignX checkout. Project and output folders can hold deliverables or temporary transfer files. An explicit catalog path can supply search input. If the checkout cannot reach Hugging Face, transfer the downloads from a connected environment and verify them in the checkout before use. If the required path is inaccessible, report the affected step and path. [Storage and retrieval rules](classify-design-figure/SKILL.md#paths)

## How to use the Skills

### Find or archive a template

- **`classify-design-figure`**. For recommendations, give Codex your brief and an explicit source catalog path if you want to use one. Include the format, audience, required copy, and dimensions. When the library has enough suitable candidates, the Skill presents up to 10 options with previews where available and highlights its top pick. The default target is six based on the brief and four that also reflect confirmed preferences. Reply with a candidate number or template ID to choose. To archive a reference, provide the image or multipage folder and use the Skill from the destination checkout. [Skill instructions](classify-design-figure/SKILL.md)
- **`rewrite-reverse-image-prompt`**. Attach a reference image or a multipage set and specify the language of any text in the new design. You get one self-contained image prompt per page, with rewritten copy and instructions for layout, hierarchy, type, color, and imagery. The archive workflow uses this Skill to prepare the template's `SKILL.en.md`. [Skill instructions](rewrite-reverse-image-prompt/SKILL.md)

### Generate an image and remember your choice

- **`imagegen`**. For a new image, provide a prompt or a brief with the desired size, content, and visual constraints. For an edit, attach the image to change and describe the edits. The standalone Skill uses Codex's built-in image tool by default. In the template workflow, the selected template's written instructions and your brief drive GPT Image generation. [Skill instructions](imagegen/SKILL.md)
- **`summarize-design-preferences`**. Confirm a template to record your choice. To review your preferences, ask for a summary for a specific format and use case, such as event posters for local festivals. The Skill summarizes recurring layouts, colors, and other traits from confirmed choices stored in a local SQLite database. [Skill instructions](summarize-design-preferences/SKILL.md)

### Maintain or share a library

- **`add`**. Provide the template files and your author dataset URL. The Skill adds the template to your working catalog, stores it under `items/<type>/<template_id>/`, and logs the addition in `operations.json`. [Skill instructions](add/SKILL.md)
- **`designx-dataset-release`**. Provide your author dataset URL or a local catalog and describe what you want to add, remove, or publish. Choose a local copy of the template assets for repeat use or on-demand downloads. To offer changes to the shared library, publish them to your own dataset and submit its link for maintainer review. [Skill instructions](designx-dataset-release/SKILL.md) · [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions)

## Worked example

Make a **Riverside Coffee Festival** poster using a reference from your own files. Use a separate DesignX checkout if you want an isolated example library. Choose a portrait poster with room for a headline and event details. Attach it or give Codex its file path, then send these prompts in order.

**1. Archive the reference.**

> Follow `classify-design-figure/SKILL.md` to archive my reference poster in this DesignX checkout. If the library is new, start its root `catalog.json` with `{"_meta":{"schema_version":"5.0","vocabulary":{}}}` and follow `classify-design-figure/references/archive-schema.md` when adding entries. Follow `rewrite-reverse-image-prompt/SKILL.md` to write the template instructions in English. Return the template ID and path.

You should get a catalog entry and a folder under the checkout's `items/poster/` containing `SKILL.en.md`, `metadata.json`, and the original reference in `assets/`.

**2. Find a template for the new brief.**

> Follow `classify-design-figure/SKILL.md` and search this checkout's `catalog.json` for a 4:5 portrait poster for a local coffee festival. The headline is “Riverside Coffee Festival.” Include “18 September, 10 AM–4 PM,” “Riverside Market Hall,” and “Reserve your free ticket.” Show the available candidates, preview them, and explain which layout best fits the copy. Wait for my selection.

A library with one suitable template should return a single option. Use its number or exact template ID in your reply.

**3. Confirm the template and generate the poster.**

> Use option 1. Record this selection and generate one 4:5 portrait poster. Keep the headline, date, venue, and call to action exactly as written.

Codex records the confirmed choice and uses the selected template's `SKILL.en.md` with the brief to generate the new poster. The generation step uses Codex's built-in image tool or a configured GPT Image CLI. [Generation workflow](classify-design-figure/SKILL.md#gpt-image-only-generation)

To bring this template into a separate author library, give `add/SKILL.md` the archived template folder and the destination dataset URL. Use `designx-dataset-release/SKILL.md` when you are ready to publish that library.

## Connect a template library

Template retrieval checks the checkout first. Use its `catalog.json` when available, then look for a matching catalog and index in the required or already cached revision. For each template, use its complete extracted folder first, then unpack a valid cached ZIP if needed. A complete cache hit works offline. Download only missing or unusable files for the selected revision, and check for a verified copy to transfer before downloading again. A request for refreshed data can resolve a new revision. [Retrieval instructions](classify-design-figure/SKILL.md#retrieve) · [DesignX Dataset](https://huggingface.co/datasets/xiabs/DesignX)

To start an editable author workspace from your own Hugging Face Dataset, use this separate catalog initialization command.

```bash
python -m pip install huggingface_hub
python designx-dataset-release/scripts/fetch_catalog.py \
  --directory ./designx-library \
  --source https://huggingface.co/datasets/YOUR-ACCOUNT/YOUR-DATASET
```

The author-workspace command downloads the catalog record. For remote assets in an author workspace, use the repository and revision recorded in the catalog. [Author asset access](designx-dataset-release/references/protocol.md#template-access)

## License

The `imagegen/` directory includes an [Apache 2.0 license](imagegen/LICENSE.txt). DesignX currently has no repository-wide license.

# DesignX

DesignX turns design references into reusable templates, finds a template for a new brief, and generates a design after you choose a template. The `designx` Agent Skill works with Codex, Claude Code, and Google Antigravity or Gemini CLI. DesignX also tracks confirmed choices and helps you maintain your own template library.

[Install the Skill](#install-the-skill) · [Getting started](#getting-started) · [Where DesignX stores data](#where-designx-stores-data) · [How to use the Skills](#how-to-use-the-skills) · [Worked example](#worked-example) · [Template library commands](#template-library-commands) · [Connect a template library](#connect-a-template-library)

## Install the Skill

The `designx` entry point uses the Agent Skills format. Use a version of GitHub CLI with `gh skill install`. Sign in with `gh auth login` using an account that has access to this repository, then run the command for your client from your project's Git checkout. [Skill entry point](skills/designx/SKILL.md) · [Agent Skills specification](https://agentskills.io/specification)

```bash
# Codex
gh skill install JIA-Lab-research/DesignX designx --agent codex --scope project

# Claude Code
gh skill install JIA-Lab-research/DesignX designx --agent claude-code --scope project

# Google Antigravity app or CLI
gh skill install JIA-Lab-research/DesignX designx --agent antigravity --scope project
gh skill install JIA-Lab-research/DesignX designx --agent antigravity-cli --scope project

# Google Gemini CLI
gh skill install JIA-Lab-research/DesignX designx --agent gemini-cli --scope project
```

To try changes from a local DesignX checkout, replace the repository name with its absolute path and add `--from-local`. Use `--scope user` if you want to install it for all projects on your machine. [GitHub CLI installation reference](https://cli.github.com/manual/gh_skill_install)

The installer copies the entry point. Give the agent your existing DesignX checkout path, open DesignX directly as the project, or set up the default checkout on the Mac or Linux host that runs the agent. The checkout supplies the workflow scripts and stores the library data.

```bash
designx_data="${XDG_DATA_HOME:-$HOME/.local/share}/designx"
mkdir -p "$designx_data"
gh repo clone JIA-Lab-research/DesignX "$designx_data/checkout"
python3 -m venv "$designx_data/checkout/.venv"
"$designx_data/checkout/.venv/bin/python" -m pip install Pillow huggingface_hub
```

The Skill uses the checkout's `.venv/bin/python` and `.venv/bin/hf` when available. Use Hugging Face CLI login in that environment when submitting changes.

Open a new agent session and ask it to use DesignX. For example, “Use DesignX to find three portrait poster templates for a coffee festival. Wait for my choice.” For image generation in a client without a built-in GPT Image tool, ask to use the DesignX GPT Image CLI and configure `OPENAI_API_KEY` in that environment. [Image CLI setup](imagegen/references/cli.md)

## Getting started

To use the workflows directly from their files, open an existing DesignX checkout or clone one. These commands use Python 3.11 on macOS or Linux. The catalog search and archive scripts use Pillow.

```bash
git clone https://github.com/JIA-Lab-research/DesignX.git
cd DesignX
python3 -m venv .venv
source .venv/bin/activate
python -m pip install Pillow huggingface_hub
```

Ask your agent to follow the relevant Skill's `SKILL.md` and provide the inputs, such as a brief, a reference image, a catalog path, or a dataset URL. Use `.venv/bin/python` when running the checkout's scripts. You can start the worked example with a single reference image.

## Where DesignX stores data

The DesignX checkout that supplies `classify-design-figure/SKILL.md` owns the template cache and preference state. The paths below are relative to that checkout's root and resolve on its host, including when Codex runs elsewhere.

- **Archived templates** live in `items/`, with `catalog.json` at the checkout root.
- **Downloaded templates** live in `.designx-cache/<full-commit>/`. That revision folder holds the catalog, search index, ZIPs under `bundles/`, and extracted templates under `items/`.
- **Confirmed template choices** go into `.designx-state/preferences.sqlite3` for this checkout. Keep preference state private and out of Git commits and dataset releases.

These paths are fixed for the checkout, including when a task specifies a separate working or storage directory. To establish a different data root, use the Skill from that DesignX checkout. Project and output folders can hold deliverables or temporary transfer files. An explicit catalog path can supply search input. If the checkout cannot reach Hugging Face, transfer the downloads from a connected environment and verify them in the checkout before use. If the required path is inaccessible, report the affected step and path. [Storage and retrieval rules](classify-design-figure/SKILL.md#paths)

## How to use the Skills

### Find or archive a template

- **`classify-design-figure`**. Use when you want template recommendations for a brief or want to classify and archive a reference image or multipage set. For recommendations, it ranks up to 10 templates and waits for your choice before generation. For archiving, ask to add a template or send `dx add` in chat. This Skill classifies the reference, archives it, and updates the local library. [Skill instructions](classify-design-figure/SKILL.md)
- **`rewrite-reverse-image-prompt`**. Use when you want a reusable image prompt from a reference or need to write or repair a template's `SKILL.en.md`. It produces one self-contained prompt per page with rewritten copy and guidance for layout, typography, color, and imagery. [Skill instructions](rewrite-reverse-image-prompt/SKILL.md)

### Generate an image and remember your choice

- **`imagegen`**. Use when you ask to create a new image, edit an attached image, or generate a design after selecting a template. It uses the brief and, in a template workflow, the selected template's instructions. [Skill instructions](imagegen/SKILL.md)
- **`summarize-design-preferences`**. Runs when you confirm a template choice, request a preference summary, or `classify-design-figure` needs preference evidence for a recommendation. It records confirmed selections and summarizes recurring visual traits for the relevant scenario. [Skill instructions](summarize-design-preferences/SKILL.md)

### Maintain a library, submit changes, or review submissions

- **`commands`**. Use when you send a `dx` command in the agent conversation. It explains what each command does and routes author and maintainer tasks to the corresponding Skills. [Skill instructions](DX-command/commands/SKILL.md)
- **`clone`**. Use `dx clone` to download the official catalog and search index and initialize the local author operation log. [Clone Skill](DX-command/commands/clone/SKILL.md)
- **`fork`**. Use `dx fork` to create a public Dataset in your own Hugging Face account with the official catalog and search index plus an empty personal operation log. [Fork Skill](DX-command/commands/fork/SKILL.md)
- **`sync-upstream`**. Run `./dx sync-upstream` to merge the latest official catalog and search index into your remote `DesignX-dev` while keeping your personal additions and operation log. [Sync upstream Skill](DX-command/commands/sync-upstream/SKILL.md)
- **`pull`**. Run `./dx pull` to merge the three personal Dataset records into your workspace. Shared events adopt the remote record, including its operation time and recorded first publication time. [Pull Skill](DX-command/commands/pull/SKILL.md)
- **`push`**. Send `dx push` in chat to publish new or revised template ZIPs, WebP previews, browse indexes, and the library records to your personal Dataset. The command returns a pinned version you can share. [Push Skill](DX-command/commands/push/SKILL.md)
- **`submit`**. Send `dx submit` in chat to submit all eligible new templates together. Codex publishes the files to your personal Dataset and links their exact revision in one official DesignX Discussion for review. [Submit Skill](DX-command/commands/submit/SKILL.md)
- **`merge`**. As a maintainer, send `dx merge Discussion #12` in chat to merge the approved templates from that Discussion into `xiabs/DesignX`. [Merge Skill](DX-command/commands/merge/SKILL.md)
- **`SyncLocalFromOfficial`**. Ask to bring official updates into your workspace and any existing personal `DesignX-dev`. It syncs the catalog and search index, preserves author changes, and merges matching template IDs into one entry. [Skill instructions](DX-command/SyncLocalFromOfficial/SKILL.md)
- **`SyncForkFromLocal`**. Use for an author request spanning these steps, such as `给我合并到主线上 <DesignX checkout path>`. It routes personal synchronization and publication through to official review. [Skill instructions](DX-command/SyncForkFromLocal/SKILL.md)
- **`designx-dataset-release`**. Use when you want to initialize, maintain, or publish an author library. It reuses existing workspace records and loads a source catalog for a library that needs initialization. [Skill instructions](DX-command/designx-dataset-release/SKILL.md)
- **`review-designx-submission`**. Use when a maintainer asks to review or merge a submission from DesignX Discussions. It opens an image checklist, then verifies the classification and `SKILL.en.md` for each selected template, repairs them as needed, and merges validated selections when requested. It saves decisions and verified official update records in the maintainer’s private review Dataset. [Skill instructions](DX-command/review-designx-submission/SKILL.md) · [DesignX Discussions](https://huggingface.co/datasets/xiabs/DesignX/discussions)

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

To bring this template into a separate author library, send `dx add` to Codex with the archived template folder and the destination workspace. Send `dx push` in chat to publish the complete template package to your personal Dataset. Send `dx submit` when you want all eligible additions reviewed by the official project.

## Template library commands

The public `xiabs/DesignX` Dataset publishes the catalog, indexes and template assets. Maintainers keep review decisions and the verified official update history in the private `<reviewer-account>/DesignX-Review` Dataset by default. Local workspaces and personal Datasets keep their own author `operations.json`. [Maintainer review store](DX-command/review-designx-submission/SKILL.md#private-review-dataset)

If your workspace already contains valid `catalog.json`, `search-index.sqlite3`, and `operations.json`, sign in with `hf auth login` and run `./dx push` to publish it directly. The command creates the personal Dataset when needed. To start from the official snapshot, run `./dx clone` for a local library or `./dx fork` for a personal Dataset. Each initializes a new author log from that snapshot. Use `./dx fork --name my-dataset` to choose a different Dataset name.

Run `./dx sync-local` to merge official catalog and index updates into the local workspace. Run `./dx sync-upstream` to do the same for an existing personal Dataset. Both support `--dry-run`. To update both in the agent conversation, ask Codex to run SyncLocalFromOfficial. Run `./dx pull` to merge your personal Dataset’s three records into the workspace. Run `./dx push` to package and publish templates from the checkout, or pass an archived workspace or prepared package such as `./dx push ./staging`. You can also send `dx push` in chat. The default personal Dataset is the configured repository or `<username>/DesignX-dev`. To invoke the launcher from any directory in the same shell, run `export PATH="$PWD/DX-command/commands:$PATH"` from the DesignX root. Send `dx add`, `dx submit`, and `dx merge` in the agent conversation. [Command reference](DX-command/commands/references/dx-commands.md)

- **Setup and sync** cover `dx init`, `dx fork`, `dx sync-local`, `dx sync-upstream`, `dx clone`, `dx fetch`, and `dx pull`. A default clone copies the catalog and search index from one official revision and initializes the local author log.
- **Author changes and publication** cover `dx add`, `dx remove`, `dx status`, `dx diff`, `dx commit`, `dx log`, and `dx push`. [Author command reference](DX-command/commands/references/dx-commands.md#edit-inspect-and-publish-an-author-library)
- **Official contributions and releases** cover `dx submit`, `dx review`, `dx merge`, `dx revert`, and `dx release`. The independent review Skill handles maintainer selections and authorized merges. [Review and merge](DX-command/review-designx-submission/SKILL.md)
- **Template lookup** uses `dx search` with the selected catalog and its matching index. [Template retrieval](classify-design-figure/SKILL.md#retrieve)

## Connect a template library

Template retrieval checks the checkout first. Use its `catalog.json` when available, then look for a matching catalog and index in the required or already cached revision. For each template, use its complete extracted folder first, then unpack a valid cached ZIP if needed. A complete cache hit works offline. Download only missing or unusable files for the selected revision, and check for a verified copy to transfer before downloading again. A request for refreshed data can resolve a new revision. [Retrieval instructions](classify-design-figure/SKILL.md#retrieve) · [DesignX Dataset](https://huggingface.co/datasets/xiabs/DesignX)

To clone the official `xiabs/DesignX` records, run `./dx clone` from the DesignX root. To copy the three records from your own Hugging Face Dataset to the same destination, use `--source`.

```bash
python -m pip install huggingface_hub
./dx clone --source https://huggingface.co/datasets/YOUR-ACCOUNT/YOUR-DATASET
```

The clone command preserves the source files byte for byte and records their pinned revision separately in `.designx/catalog-source.json`. For remote assets, use the recorded source and any per-template overrides in the catalog. [Author asset access](DX-command/designx-dataset-release/references/protocol.md#template-access)

## License

The `imagegen/` directory includes an [Apache 2.0 license](imagegen/LICENSE.txt). DesignX currently has no repository-wide license.

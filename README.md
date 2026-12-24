<p align="center">
  <img src="./DesignX-Logo.svg" alt="DesignX logo" width="128" height="128">
</p>

<h1 align="center"><img src="./DesignX-Wordmark.svg" alt="DesignX" width="300" height="90"></h1>

<p align="center">
  <strong>Find high-quality layouts across <a href="https://huggingface.co/datasets/AIXIO/DesignX">36,306 design templates</a></strong><br>
  163 design types · 46,104 reference images · 1,560 multi-page templates
</p>

DesignX turns design references into reusable templates and finds matches for a new brief. Choose a template, request a fresh batch of unseen templates or create an original from the brief. You can use the same workflows from an Agent Skills client, a local CLI, a JSON tool adapter or an MCP client. DesignX also tracks confirmed choices and helps you maintain your own template library.

**Using the repository URL in chat?** Paste a request such as “https://github.com/Aixio-AI/DesignX 用这个 SKILL，给我生成一个介绍深圳的海报”. On first use, an agent with local access suggests a library folder, usually `~/DesignX`. You can accept it or specify a different folder. Setup installs a personal Skill that reuses the library across conversations.

**Models and frameworks** — Connect GPT, DeepSeek, Claude, Gemini, Kimi or a local model through the tools your client supports. Use `python dx doctor` to inspect the local runtime. The text model and image provider can be different. Plain chat can work with supplied references and return a prompt. Local actions require a runner, and rendering requires an image-capable tool. [Client registration, JSON and MCP examples](skills/designx/references/clients.md)

**Conversation language** — Ask in any language. DesignX follows your [conversation language](skills/designx/SKILL.md#conversation-language) from the first setup question through the final report, unless you request a different reply language. Examples here work by meaning. You can ask in Japanese for a poster with English text and keep the conversation in Japanese.

**Multilingual template search** — Your agent turns the subject into English catalog terms and also searches the original wording. For example, “レモンソーダ” and “صودا الليمون” can both lead to `lemon soda` and `lemon sparkling water`. The artwork keeps the language and exact text you requested. This uses the agent you already have and needs no extra translation service. [How it works](classify-design-figure/SKILL.md#multilingual-template-search)

**For agents handling a request to use DesignX** — Even without a personal Skill, [look for the local library](skills/designx/SKILL.md#locate-the-checkout) before any download. Check the user's chosen folder, the `checkout` path in `~/.designx/config.json`, `~/DesignX` and earlier installation locations. Use an existing library directly. Only if none is available, follow [first installation](skills/designx/SKILL.md#first-installation), get approval for the proposed folder, and include the one-time explanation on success.

[Install the Skill](#install-the-skill) · [Check for updates](#check-for-updates) · [Getting started](#getting-started) · [Where DesignX stores data](#where-designx-stores-data) · [How to use the Skills](#how-to-use-the-skills) · [Worked example](#worked-example) · [Template library commands](#template-library-commands) · [Connect a template library](#connect-a-template-library)

## Install the Skill

### Personal setup for your client

Use Python 3.11+ and Git on the computer where the library will live. The default library folder is `DesignX` in the current user's home directory, for example `C:\Users\Li\DesignX` on Windows, `/Users/li/DesignX` on macOS or `/home/li/DesignX` on Linux.

1. Use [the installer](skills/designx/scripts/install.py) from an existing checkout or installed Skill if available. Otherwise download [just install.py](https://raw.githubusercontent.com/Aixio-AI/DesignX/main/skills/designx/scripts/install.py) to a temporary folder. For a private repository use an authenticated GitHub download.
2. Run the script with Python 3.11+ (`py -3` or `python` on Windows, `python3` on macOS and Linux). Pass `--checkout "PATH"` for the approved folder. To save a library location without installing the personal Skill, add `--library-only`. You can register the same folder later by running the installer again.
3. Read the printed library and Skill paths. After setup, follow `skills/designx/SKILL.md` in the chosen checkout. Future chats can simply say “Use DesignX” or include the repository link.

Run **one** of these examples. The first two assume the downloaded file is in the current folder. The last one registers a checkout you already have.

```text
py -3 install.py
python3 install.py --checkout "/Volumes/Design Library/DesignX"
python skills/designx/scripts/install.py --checkout .
```

To change the default, ask “把 DesignX 的默认库设为 D:\DesignX” or use `--checkout` with the exact directory. A new or empty folder starts a fresh library. Existing templates stay in their original location. The installer records the absolute path in `~/.designx/config.json` and registers `designx` under `~/.agents/skills/` by default. Use `--client claude-code`, `--client gemini-cli`, `--client kimi-cli` or `--skills-dir "PATH"` for a different client. Multiple clients can share one checkout. See [all installation options](skills/designx/references/clients.md#register-one-shared-library). If a saved drive is offline, reconnect it or select another folder.

### Project installation and other clients

To install the [Agent Skills entry point](https://agentskills.io/specification) for a project using GitHub CLI, sign in with `gh auth login` if required and run the command for your client from the project's Git checkout.

```bash
# Codex
gh skill install Aixio-AI/DesignX designx --agent codex --scope project

# Claude Code
gh skill install Aixio-AI/DesignX designx --agent claude-code --scope project

# Google Antigravity app or CLI
gh skill install Aixio-AI/DesignX designx --agent antigravity --scope project
gh skill install Aixio-AI/DesignX designx --agent antigravity-cli --scope project

# Google Gemini CLI
gh skill install Aixio-AI/DesignX designx --agent gemini-cli --scope project
```

To try changes from a local DesignX checkout, replace the repository name with its absolute path and add `--from-local`. Use `--scope user` if you want to install it for all projects on your machine. [GitHub CLI installation reference](https://cli.github.com/manual/gh_skill_install)

GitHub CLI copies the entry point. Give your agent the path to the persistent DesignX checkout that supplies the workflow scripts and library data.

Open a new agent session and ask it to use DesignX. For example, “Use DesignX to find three portrait poster templates for a coffee festival. Wait for my choice.” DesignX uses the platform’s built-in image tool by default. You can configure your own image API or [connect Aixio when a model is missing](#connect-aixio-when-a-model-is-missing). [Image provider setup](imagegen/references/providers.md)

## Check for updates

Ask the `designx` Skill to check for updates in your language, for example “检查 DesignX 更新” or “DesignX の更新を確認して”. You can also send `dx update` in chat. With local command access, DesignX checks for changes on your first request after each 15-day interval. If updates are available, it summarizes them and asks once which to apply. Otherwise it stays quiet. You can pause or resume these checks.

The [update workflow](designx-update/SKILL.md) handles GitHub changes and calls [ModelScope SyncLocalFromOfficial](DX-ms-command/SyncLocalFromOfficial/SKILL.md) or [Hugging Face SyncLocalFromOfficial](DX-hf-command/SyncLocalFromOfficial/SKILL.md) for template updates. You can choose individual destinations or skip the update.

- **GitHub Skills** — compare official `main` with the local checkout. Update a clean `main` by fast-forward, including its workflow scripts. Local edits or conflicts are reported for your review.
- **Local template library** — preview additions, changes and removals from the selected official Dataset. Sync the catalog and index while preserving local additions and operation history.
- **Personal Dataset on the selected platform** — optionally preview and separately approve an update to an existing `<account>/DesignX-dev`. Missing personal Datasets are skipped.

## Choose a template platform

On first use, run `python dx doctor --detect` in the checkout. The DesignX Skill does this automatically for a new online workflow. The command works with Python's standard library and reports the host operating system, architecture, Python interpreter, available tools and Dataset platform.

For a new workspace, DesignX checks anonymous access to the actual catalog and SQLite index on Hugging Face. If either file fails validation, it tries ModelScope. Each check requests just the first 256 bytes per file. When neither service is available, use local templates and retry later. No failed choice is saved.

The first successful choice is saved in `~/.designx/environment.json` with the operating system, architecture and check time. This file is separate from the library path and 15-day update timer. Use `python dx doctor --refresh` to recheck after changing networks in an unbound workspace. Plain `python dx doctor`, read-only tools and help commands stay offline. Set `DESIGNX_OFFLINE=1` to suppress automatic probes.

| Platform | Official Dataset | Branch | Command guide | Authentication for writes |
|---|---|---|---|---|
| `hf` | [AIXIO/DesignX](https://huggingface.co/datasets/AIXIO/DesignX) | `main` | [Hugging Face](DX-hf-command/commands/SKILL.md) | `hf auth login` |
| `ms` | [xiabin/DesignX](https://www.modelscope.cn/datasets/xiabin/DesignX) | `master` | [ModelScope / 魔搭](DX-ms-command/commands/SKILL.md) | `ms-hub login --endpoint https://www.modelscope.cn` |

Use Python 3.11+ and Git. The following commands work in a Python environment on Windows, macOS and Linux. For a ModelScope workspace, run these from the DesignX root.

```text
python -m pip install "modelscope-hub>=0.7.3" Pillow
python dx --platform ms clone
python dx --platform ms sync-local --dry-run
```

Use `--platform hf` for Hugging Face. The root launcher also recognizes a Dataset URL via `--source` or `--repo`. An explicit choice skips probing. Existing workspace records retain their platform. With no recorded platform, `python dx clone` and `python dx sync-local` use the cached choice or run first-use detection. To use both on one computer, keep separate records, for example `python dx --platform ms clone --directory ../DesignX-ms` alongside an existing Hugging Face workspace. Pass the same directory on later local commands. Specify the platform for remote-only commands such as `python dx --platform ms fork`. Revisions, accounts and publication approvals are independent across platforms.

Both launchers implement `clone`, `fork`, `pull`, `push`, `sync-local` and `sync-upstream`. For packaging, install `pyarrow`, `PyYAML` and Pillow. ModelScope writes require Git LFS. For chat workflows use the platform's Skill guide. On ModelScope, use [submission](DX-ms-command/commands/submit/SKILL.md), [review and merge](DX-ms-command/commands/merge/SKILL.md), [personal publication](DX-ms-command/SyncForkFromLocal/SKILL.md) and [release instructions](DX-ms-command/designx-dataset-release/SKILL.md). Use the [command reference](DX-ms-command/commands/references/dx-commands.md) for other operations.

## Getting started

Run workflow commands from the selected checkout. Create the virtual environment once, then use its Python directly. Check the [template platform](#choose-a-template-platform) before installing the corresponding SDK.

**Windows (Command Prompt or PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe dx doctor --detect
```

**macOS and Linux**

```bash
python3 -m venv .venv
.venv/bin/python dx doctor --detect
```

Use the same interpreter for the next two commands. For `hf`, run `python -m pip install Pillow huggingface_hub`. For `ms`, run `python -m pip install Pillow "modelscope-hub>=0.7.3"` and ensure Git is available. Then use `python dx clone` to initialize the records. For a manual choice, pass the same `--platform` to the launcher. [Shell-specific examples](skills/designx/references/clients.md#run-commands-on-the-host) cover quoted executable paths. For any `./dx` example below, you can use the environment's Python with `dx` and the same arguments.

## Where DesignX stores data

The DesignX checkout that supplies `classify-design-figure/SKILL.md` owns the template cache and preference state. The paths below are relative to that checkout's root and resolve on its host, including when the chat client runs elsewhere.

- **Library records** live directly at the checkout root as `catalog.json`, `search-index.sqlite3`, and `operations.json`. `dx clone` initializes missing records and reuses a valid existing library.
- **Archived and retrieved templates** for this catalog live in `items/`. Staged ZIPs go in `.designx-cache/<full-commit>/bundles/` for Hugging Face or `.designx-cache/modelscope/<full-commit>/bundles/` for ModelScope.
- **Confirmed template choices** and summaries stay in `.designx-state/preferences.sqlite3`. On confirmation, the agent records the selected template, its design context and the visual features and order of the options shown together. A verified local search index can supply template tags before download. [Personalized ranking](classify-design-figure/references/personalized-ranking.md) compares similar design requests, gives recent evidence more weight with a configurable 90-day half-life and keeps the first six recommendations independent of history. Keep this private state out of Git and releases.

These paths are fixed for the checkout, including when a task specifies a separate working or storage directory. To establish a different data root, use the Skill from that DesignX checkout. Project and output folders can hold deliverables or temporary transfer files. An explicit catalog path can supply search input. If the checkout cannot reach the selected Dataset platform, transfer the downloads from a connected environment and verify them in the checkout before use. If the required path is inaccessible, report the affected step and path. [Storage and retrieval rules](classify-design-figure/SKILL.md#paths)

## How to use the Skills

### Find or archive a template

- **Add a template.** Share an image or folder and say “Save this poster as a template.” The agent prepares the classification and design instructions, then runs [`dx add`](#add-templates-locally) locally. A multipage design stays together. The agent can add several independent designs in one batch.
- **Find a template.** Describe your brief in your own language. [`classify-design-figure`](classify-design-figure/SKILL.md) recommends up to 10 templates per round, followed by “以上模板都不好，重新推荐” (show unseen templates) and “以上模板都不好，原创生成” (create an original).

### Remove a local template

- **`remove-template`**. Ask the agent to “remove template `tpl-0123456789abcdef0123`” using the exact ID you want to remove. The template disappears from catalog search, and the agent records the deletion in `operations.json`. The files under `items/` and remote Datasets stay in place. [Skill instructions](classify-design-figure/remove-template/SKILL.md)
- **`rewrite-reverse-image-prompt`**. Use when you want a reusable image prompt from a reference or need to write or repair a template's `SKILL.en.md`. It produces one self-contained prompt per page with rewritten copy and guidance for layout, typography, color, and imagery. [Skill instructions](rewrite-reverse-image-prompt/SKILL.md)

### Generate an image and remember your choice

- **`imagegen`**. Render a design with a chosen template, [create an explicitly requested original after catalog search](skills/designx/SKILL.md#generate-directly-from-the-brief), or edit an existing image. [Template selection workflow](skills/designx/SKILL.md#retrieve-a-template-before-generating) · [Image generation instructions](imagegen/SKILL.md)
- **`summarize-design-preferences`**. Runs when you confirm a template choice, request a preference summary, or `classify-design-figure` needs preference evidence for a recommendation. It records confirmed selections and summarizes recurring visual traits for the relevant scenario. [Skill instructions](summarize-design-preferences/SKILL.md)

### Connect Aixio when a model is missing

If your usual tools cannot handle a request, [aixio-fallback](aixio-fallback/SKILL.md) can offer GPT Image or Nano Banana for pictures, Seedance or Kling for videos, and image-to-layer conversion for DesignX. The available models depend on the live Aixio menu.

Choose one-time use or allow DesignX to select Aixio whenever the requested capability is missing. Once you agree, the agent [sets up the connection](aixio-fallback/SKILL.md#connect-after-approval), installs any missing `aixio` and `aixio-design` Skills and checks your account. It reuses a working connection. Complete any personal registration, sign-in or consent prompts in the browser. If a step needs your help, the agent explains just that step and resumes where it stopped.

Setup checks spend no credits. The agent reports available models, remaining credits and any verified monthly free allowance. Generation can cost credits. Ask to turn off fallback at any time. Only the preference is stored in `~/.designx/aixio-fallback.json`. The local status check works without signing in.

```text
python -B aixio-fallback/scripts/fallback.py status
```

### Maintain a library, submit changes, or review submissions

The links below describe Hugging Face. For ModelScope use the [corresponding command guide](DX-ms-command/commands/SKILL.md) and its Issue workflow.

- **`commands`**. Use when you send a `dx` command in the agent conversation. It explains what each command does and routes author and maintainer tasks to the corresponding Skills. [Skill instructions](DX-hf-command/commands/SKILL.md)
- **`clone`**. Use `dx clone` to initialize missing root records from a verified catalog and search index or reuse the current workspace. [Clone Skill](DX-hf-command/commands/clone/SKILL.md)
- **`fork`**. Use `dx fork` to create a public Dataset in your own Hugging Face account with the official catalog and search index plus an empty personal operation log. [Fork Skill](DX-hf-command/commands/fork/SKILL.md)
- **`sync-upstream`**. Run `./dx sync-upstream` to merge the latest official catalog and search index into your remote `DesignX-dev` while keeping your personal additions and operation log. [Sync upstream Skill](DX-hf-command/commands/sync-upstream/SKILL.md)
- **`pull`**. Run `./dx pull` to merge the three personal Dataset records into your workspace. Shared events adopt the remote record, including its operation time and recorded first publication time. [Pull Skill](DX-hf-command/commands/pull/SKILL.md)
- **`push`**. Send `dx push` in chat to publish new or revised template ZIPs, WebP previews, browse indexes, and the library records to your personal Dataset. The command returns a pinned version you can share. [Push Skill](DX-hf-command/commands/push/SKILL.md)
- **`submit`**. Send `dx submit` in chat to submit all eligible new templates together. The agent links a fixed revision of your personal Dataset root and lists the template IDs for review. It reuses the published files without creating a submission folder. [Submit Skill](DX-hf-command/commands/submit/SKILL.md)
- **`merge`**. As a maintainer, send `dx merge <Discussion URL>` or ask to review the Discussion in chat. For example, send `审核一下 <Discussion URL>`. `dx review` is an alias. Select the templates on the private checklist, wait for it to save, and confirm that you want to continue in your own language. This confirmation authorizes DesignX to validate the accepted templates, repair their classification or `SKILL.en.md` when needed, and publish the templates that pass to `main` in `AIXIO/DesignX`. DesignX records the decisions and verified updates in the private review Dataset. [Merge Skill](DX-hf-command/commands/merge/SKILL.md) · [DesignX Discussions](https://huggingface.co/datasets/AIXIO/DesignX/discussions)
- **`SyncLocalFromOfficial`**. Ask to bring official updates into your workspace and any existing personal `DesignX-dev`. It syncs the catalog and search index, preserves author changes, and merges matching template IDs into one entry. [Skill instructions](DX-hf-command/SyncLocalFromOfficial/SKILL.md)
- **`SyncForkFromLocal`**. Use for an author request spanning these steps, such as `给我合并到主线上 <DesignX checkout path>`. It routes personal synchronization and publication through to official review. [Skill instructions](DX-hf-command/SyncForkFromLocal/SKILL.md)
- **`designx-dataset-release`**. Use when you want to initialize, maintain, or publish an author library. It reuses existing workspace records and loads a source catalog for a library that needs initialization. [Skill instructions](DX-hf-command/designx-dataset-release/SKILL.md)

## Worked example

Make a **Riverside Coffee Festival** poster using a reference from your own files. Use a separate DesignX checkout if you want an isolated example library. Choose a portrait poster with room for a headline and event details. Attach it or give your agent its file path, then send these prompts in order.

To try the existing library first, run `python dx search "coffee festival" --aspect-ratio portrait --limit 3`. This example needs no reference file. Use the following steps to archive your own design.

When using the CLI directly, supply your own search terms. For example, `python dx search "coffee festival" --variant "festival del café" --variant "coffee fair" --type Poster --aspect-ratio portrait --limit 3 --no-previews` ranks matches without downloading previews. You can pass up to five variants. Matching multiple translations never gives the same template extra points. [JSON and MCP examples](skills/designx/references/clients.md#multilingual-search)

**1. Archive the reference.**

> Follow `classify-design-figure/SKILL.md` to archive my reference poster in this DesignX checkout. Reuse the root library records and run `./dx clone` if initialization is needed. Follow `rewrite-reverse-image-prompt/SKILL.md` to write the template instructions in English. Return the template ID and path.

You should get a catalog entry and a folder under the checkout's `items/poster/` containing `SKILL.en.md`, `metadata.json`, and the original reference in `assets/`.

**2. Find a template for the new brief.**

> Search this checkout for “coffee festival” posters with a 4:5 aspect ratio. Keep the following copy for the final design. Use “Riverside Coffee Festival”, “18 September, 10 AM–4 PM”, “Riverside Market Hall” and “Reserve your free ticket.” Show the available candidates with previews and explain which layout best fits the copy. Wait for my selection.

Run `python dx search "coffee festival" --type Poster --aspect-ratio 4:5`. DesignX shows 4:5 matches first. If there are too few, it can suggest nearby portrait layouts. Check `relaxed_filters` and the template’s original `aspect_ratios` before adapting it to a 4:5 poster. Add `--strict` to require exact filters. Quote paths containing spaces, for example `--directory "D:\Riverside 试用"`.

With four recommended templates, options 1–4 select a template, option 5 searches again, and option 6 creates an original poster. Every new search for this brief excludes all previously displayed templates. Only template selections update your preferences.

**3. Confirm the template and generate the poster.**

> Use option 1. Record this selection and generate one 4:5 portrait poster. Keep the headline, date, venue, and call to action exactly as written.

The agent records the confirmed choice and uses the selected template's `SKILL.en.md` with the brief to generate the new poster. The generation step follows your provider preferences, including any approved Aixio fallback. [Generation workflow](classify-design-figure/SKILL.md#template-guided-image-generation)

To bring this template into a separate author library, give your agent the archived template folder and the destination workspace and ask it to import the template. Send `dx push` in chat to publish the complete template package to your personal Dataset. Send `dx submit` when you want all eligible additions reviewed by the official project.

## Template library commands

### Add templates locally

For prepared files, run these commands from the checkout root. Use the first command for one template or the second for a [batch manifest](classify-design-figure/SKILL.md#add-multiple-templates).

```sh
python dx add --asset poster.png --record candidate.json --english-skill SKILL.en.md
python dx add --batch jobs.json
```

Both commands save the templates and update the catalog, search index and author log together. Use `--directory PATH` to select a different local library. Identical reference images in the same order reuse the existing template. The older `archive_template.py --library PATH` entry point also records additions automatically. Remove any separate log append from existing scripts. Publishing remains a separate step. [Candidate format](classify-design-figure/references/archive-schema.md)

### Sync and publish

The two public Datasets publish the catalog, indexes and template assets. Maintainers keep review decisions and verified official updates in a private `DesignX-Review` Dataset under the official Dataset's namespace. The defaults are `AIXIO/DesignX-Review` on Hugging Face and `xiabin/DesignX-Review` on ModelScope. Local workspaces and personal Datasets keep their own author `operations.json`. [Hugging Face review store](DX-hf-command/commands/merge/SKILL.md#private-review-dataset) · [ModelScope review store](DX-ms-command/commands/merge/SKILL.md#private-review-dataset)

If your workspace already contains valid `catalog.json`, `search-index.sqlite3`, and `operations.json`, sign in on the [selected platform](#choose-a-template-platform) and run `./dx push` to publish it directly. The command creates the personal Dataset when needed. To start from the official snapshot, run `./dx clone` for a local library or `./dx fork` for a personal Dataset. Each initializes a new author log from that snapshot. Use `./dx fork --name my-dataset` to choose a different Dataset name.

Run `./dx sync-local` to merge official catalog and index updates into the local workspace. Run `./dx sync-upstream` to do the same for an existing personal Dataset. Both support `--dry-run`. To update both in the agent conversation, ask your agent to run SyncLocalFromOfficial. Run `./dx pull` to merge your personal Dataset’s three records into the workspace. Run `./dx push` to package and publish templates from the checkout, or pass an archived workspace or prepared package such as `./dx push ./staging`. You can also send `dx push` in chat. The default personal Dataset is the configured repository or `<username>/DesignX-dev`. From any working directory, pass the absolute path to `dx` to the checkout’s Python interpreter. Send `dx submit` and `dx merge` in the agent conversation. [Command reference](DX-hf-command/commands/references/dx-commands.md)

- **Setup and sync** cover `dx init`, `dx fork`, `dx sync-local`, `dx sync-upstream`, `dx clone`, `dx fetch`, and `dx pull`. A default clone reuses existing root records and initializes missing records from one pinned source.
- **Publish your library** with `dx push`. [Publishing instructions](DX-hf-command/commands/references/dx-commands.md#publish-an-author-library)
- **Official contributions and releases** cover `dx submit`, `dx merge`, `dx revert`, and `dx release`. The `dx review` alias starts the `dx merge` workflow. [Review and merge](DX-hf-command/commands/merge/SKILL.md)
- **Template lookup** uses `dx search "coffee" --type Poster --limit 3` to rank the selected catalog and cache a preview of every page of each result. Add `--no-previews` for ranking alone. Check `warnings` before interpreting an empty result. An outdated index can limit metadata search to local files. Repeat `--exclude ID` for each template already shown to [request another batch](classify-design-figure/SKILL.md#recommend-again). [Template retrieval](classify-design-figure/SKILL.md#retrieve)
- **Personalized recommendations** use `python dx recommend --input reviewed.json` after the agent checks the previews. Pass [the brief and reviewed candidates](classify-design-figure/references/personalized-ranking.md#example-input). Use `--request-only` to skip history or `--half-life-days 30` for a shorter memory in this round. The default half-life is 90 days.
- **Confirmed preferences** use `python dx preferences record` with only the displayed round’s `selection` object and the user's confirmed template. Run `python dx preferences read` for lifetime counts. [Preference examples](skills/designx/references/clients.md#local-preference-ranking)
- **Automatic broadening** keeps up to 40 initial matches. When fewer than 10 relevant, unseen templates qualify, search tries to fill the gap up to 10 or your lower `--limit`. Supply up to three related topics in order, as in `dx search "lemon soda" --broader "sparkling beverage" --broader beverage`. These fallbacks run only as needed and cannot be combined with `--strict`. [Search options for clients](skills/designx/references/clients.md#multilingual-search)
- **Full template retrieval**. Run `python dx retrieve TEMPLATE_ID` or pass the result's `skill_path`. Use `--directory PATH` for another workspace and `--local-only` for offline use. Read the returned `directory` for the verified template. Existing local edits are preserved.

## Connect a template library

Each template ID occurs once in the selected `catalog.json` and once in its matching `search-index.sqlite3`. Both use the last component of `items/<type>/<template-id>` as the ID. Copies of the same ID may live in different locations across repositories. If an older catalog lists several paths for an ID, search keeps its highest-ranked match before applying the result limit.

Search results include a page count in `pages` when known and ordered local image paths in `previews` when available. After ranking, previews and selected templates use local files and caches first, then the configured personal Dev Dataset if present, then the official Dataset. Each lookup uses the same template ID in that repository's own browse index. A missing entry, failed download or invalid package lets the next source supply the complete set.

The [Hugging Face layout](DX-hf-command/designx-dataset-release/references/file-formats.md#published-bundle-layout) keeps up to 4,000 template positions per numbered shard. Dev and official shard numbers are independent. Local searches use `catalog.json` and `search-index.sqlite3`. Retrieval looks up each ID in a separate [repository manifest](DX-hf-command/designx-dataset-release/references/file-formats.md#repository-shard-manifest) such as `AIXIO-DesignX-shards.json` or `alice-DesignX-dev-shards.json`. Each file identifies its Dataset with `repo_id`. The root browse row points to the ZIP and first WebP, including the shard prefix when present. Older multi-image releases may need a one-time ZIP download to generate all pages. If retrieval fails, the match stays in the ranking with a `preview_error`.

Use `dx clone` to initialize missing library records and `dx sync-local` to request updated official data. [Retrieval instructions](classify-design-figure/SKILL.md#retrieve) · [DesignX Dataset](https://huggingface.co/datasets/AIXIO/DesignX)

To clone the official `AIXIO/DesignX` records, run `./dx clone` from the DesignX root. To copy the three records from your own Hugging Face Dataset to the same destination, use `--source`. The ModelScope equivalent is `python dx --platform ms clone --source https://www.modelscope.cn/datasets/YOUR-ACCOUNT/YOUR-DATASET`.

```bash
python -m pip install huggingface_hub
./dx clone --source https://huggingface.co/datasets/YOUR-ACCOUNT/YOUR-DATASET
```

The clone command preserves the source files byte for byte and records their pinned revision separately in `.designx/catalog-source.json`. For remote assets, use the recorded source and any per-template overrides in the catalog. [Author asset access](DX-hf-command/designx-dataset-release/references/protocol.md#template-access)

## License

The `imagegen/` directory includes an [Apache 2.0 license](imagegen/LICENSE.txt). DesignX currently has no repository-wide license.

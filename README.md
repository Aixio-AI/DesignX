<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/DesignX-lockup-dark.svg">
    <img src="./docs/assets/DesignX-lockup.svg" alt="DesignX" width="320">
  </picture>
</h1>

<p align="center">
  <a href="https://github.com/Aixio-AI/DesignX"><img src="./docs/assets/designx-agent-skill-badge.svg" alt="DesignX Agent Skill"></a>
  <a href="https://github.com/Aixio-AI/DesignX/stargazers"><img src="https://img.shields.io/github/stars/Aixio-AI/DesignX?style=flat&label=GitHub%20Stars" alt="GitHub stars"></a>
  <a href="https://github.com/Aixio-AI/DesignX"><img src="https://img.shields.io/badge/GitHub-DesignX-181717?style=flat&logo=github&logoColor=white" alt="GitHub"></a>
  <a href="https://huggingface.co/datasets/AIXIO/DesignX"><img src="https://img.shields.io/badge/Hugging%20Face-Templates-FFD21E?style=flat&logo=huggingface&logoColor=black" alt="Hugging Face templates"></a>
  <a href="https://huggingface.co/spaces/AIXIO/DesignX-Image-Decomposition"><img src="https://img.shields.io/badge/Online%20Demo-Image%20Decomposition-FFD21E?style=flat&logo=huggingface&logoColor=black" alt="Online Demo"></a>
  <a href="https://huggingface.co/spaces/AIXIO/DesignX-Template-Gallery"><img src="https://img.shields.io/badge/Online%20Template-Gallery-FFD21E?style=flat&logo=huggingface&logoColor=black" alt="Online Template Gallery"></a>
  <a href="https://huggingface.co/datasets/AIXIO/DesignX-Visual-Design-benchmark"><img src="https://img.shields.io/badge/Visual%20Design-Benchmark-orange?style=flat&logo=huggingface" alt="Visual Design benchmark"></a>
  <a href="https://huggingface.co/datasets/AIXIO/DesignX-Decomposition-benchmark"><img src="https://img.shields.io/badge/Decomposition-Benchmark-orange?style=flat&logo=huggingface" alt="Decomposition benchmark"></a>
  <a href="https://arxiv.org/abs/2612.43775"><img src="https://img.shields.io/badge/Technical%20Report-arXiv-B31B1B?style=flat&logo=arxiv" alt="Technical Report"></a>
  <a href="https://aixio.app/"><img src="./docs/assets/aixio-online-mcp-badge.svg" alt="Aixio Online MCP"></a>
  <a href="https://zj-binxia.github.io/designx-project-page/#latest-cases"><img src="https://img.shields.io/badge/Example-Cases-4c6ef5?style=flat" alt="Example cases"></a>
</p>

<h3 align="center">Coding and Generation for Recommendation-Based Visual Design</h3>

<p align="center">
  <strong>Preview layouts for posters, infographics and slides. Pick one for your AI agent to adapt.</strong>
</p>

<p align="center">
  <a href="https://huggingface.co/datasets/AIXIO/DesignX"><strong>36,306 templates</strong></a> · 163 design types · 46,104 reference images · 1,560 multi-page templates
</p>

<p align="center">
  English · <a href="./README_CN.md">简体中文</a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> · <a href="#examples">Examples</a> · <a href="#command-line">CLI</a> · <a href="#faq">FAQ</a> · <a href="#documentation">Documentation</a>
</p>

<p align="center">
  <img src="./docs/assets/templates/iced-latte.webp" width="24%" alt="Iced latte poster with overlapping type and product photography">
  <img src="./docs/assets/templates/electric-assembly.webp" width="24%" alt="Electric Assembly poster with bold blue type on folded paper">
  <img src="./docs/assets/templates/adoption.webp" width="24%" alt="Meet Love Adopt poster with five illustrated cats">
  <img src="./docs/assets/templates/ocean-friends.webp" width="24%" alt="Ocean Friends educational poster with watercolor illustrations">
  <br>
  <img src="./docs/assets/templates/keynote.webp" width="32%" alt="Keynote 2026 cover with a luminous abstract ribbon">
  <img src="./docs/assets/templates/tennis.webp" width="32%" alt="Tennis lesson cover with an illustrated player at the net">
  <img src="./docs/assets/templates/nature.webp" width="32%" alt="Nature in Harmony cover with an aerial landscape photograph">
</p>

<p align="center">
  <sub>Four posters and three deck covers from the <a href="https://huggingface.co/datasets/AIXIO/DesignX">DesignX catalog</a>. Browse on <a href="https://www.modelscope.cn/datasets/AIXIO/DesignX-MS">ModelScope</a> or <a href="#template-ids">copy a template ID</a>.</sub>
</p>

**DesignX is an AI design skill (Agent Skill) with a searchable online library of tens of thousands of high-quality templates across many formats, including presentations, posters, diagrams, resumes and e-commerce product pages.** Describe the purpose and context of your design in chat and provide your materials. Your agent searches the library for suitable layouts and shows a page-by-page preview. After you choose a template, DesignX uses its composition, typography and color palette as a reference to redesign your content.

You can also save your own reference images as templates. DesignX records the choices you confirm locally on your machine and gradually learns your preferences for different scenarios. For example, it can learn that you prefer bold headlines for event posters and more whitespace for reports.

## Quick start

### In chat

Use an agent that can read files and run local commands, such as Codex or Claude Code. Install **Python 3.11+ and Git** on the machine running the agent. Paste this into a conversation to start with previews.

```text
Use https://github.com/Aixio-AI/DesignX to find 2:3 posters for an iced latte launch.
Show me the layouts first. I’ll choose one before you generate the poster.
```

The agent [checks for an existing library](skills/designx/SKILL.md#locate-the-checkout) first. If it needs to [install DesignX](skills/designx/SKILL.md#first-installation), it proposes a folder, usually `~/DesignX`, and asks before downloading or saving settings. You can choose another location. After registration, start a new chat with “Use DesignX”.

Search works without an image generator. **To render a design**, use your agent’s image tool or [configure an image provider](imagegen/references/providers.md). A text-only chat can turn references you provide into a prompt.

<a id="install-the-skill"></a>

<a id="personal-setup-for-your-client"></a>

### Manual installation

Skip the first two lines if you are already in a DesignX checkout. In the commands below, `python` means Python 3.11 or later. Use `py -3` on Windows or `python3` on macOS and Linux if needed.

```sh
git clone https://github.com/Aixio-AI/DesignX.git
cd DesignX
python skills/designx/scripts/install.py --checkout .
```

The [installer](skills/designx/scripts/install.py) registers the current folder in `~/.designx/config.json`. The default Skill directory is `~/.agents/skills/`. Open a new chat and try the prompt above, or [initialize the catalog yourself](#command-line).

<details>
<summary><strong>Claude Code, Gemini CLI, Kimi CLI and shared libraries</strong></summary>

Append the option for your client to the installer command. Repeat `--client` to share one library across clients.

| Client | Option | Skill directory |
| --- | --- | --- |
| Codex and compatible clients | `--client codex` | `~/.agents/skills` |
| Claude Code | `--client claude-code` | `~/.claude/skills` |
| Gemini CLI | `--client gemini-cli` | `~/.gemini/skills` |
| Kimi CLI | `--client kimi-cli` | `~/.kimi/skills` |

```sh
python skills/designx/scripts/install.py --checkout . --client codex --client claude-code
```

Use `--skills-dir "PATH"` for a custom directory or `--library-only` to save the checkout without registering a Skill. If you already have a checkout, register that folder to reuse its templates. [Client setup guide](skills/designx/references/clients.md#register-one-shared-library)

</details>

<a id="project-installation-and-other-clients"></a>

<details>
<summary><strong>Install the Skill for a single project with GitHub CLI</strong></summary>

Run this in the Git project where you want to use the Skill. Replace `codex` with `claude-code`, `gemini-cli` or another [supported agent](https://cli.github.com/manual/gh_skill_install) as needed.

```sh
gh skill install Aixio-AI/DesignX designx --agent codex --scope project
```

GitHub CLI copies the Skill entry point. Give your agent the path to the full DesignX checkout for the scripts and library.

</details>

## Examples

<a id="worked-example"></a>

### Make the iced latte poster

**1. Find a layout.** Send the quick-start prompt. DesignX normally suggests ten templates, with fewer when matches are scarce. Each suggestion includes its ID, previews and a reason to choose it.

**2. Pick a template.** To use the first poster in the gallery, paste its ID directly. An exact ID works even when the order of recommendations changes.

```text
Use DesignX template tpl-3a981c635e0512d11cbe for a 2:3 poster.
Keep the overlapping rows of type and the drink in the foreground.
Replace the pink background with pale mint. Repeat “LATTE” behind the glass.
Add “Cold Brew Bar” and “Saturday only · $4” along the bottom.
```

If none of the previews fit, ask for **another batch** to exclude templates already shown, or **an original design** to work from the brief after the catalog search. Only confirming a template updates your preferences.

**3. Refine the result.** Try “Move the price above the glass and keep everything else as it is.”

### Template IDs

| Gallery preview | Template ID | What to reuse |
| --- | --- | --- |
| Iced Latte | `tpl-3a981c635e0512d11cbe` | Repeated lettering behind a product photo |
| Electric Assembly | `tpl-dafff64dc9f0a6b62a40` | A folded headline and a numbered program |
| Meet. Love. Adopt. | `tpl-6bf3265f2fc9590f34fc` | A short call to action above a group illustration |
| Ocean Friends | `tpl-53c84b5e730027dd9afb` | Watercolor illustrations framing short facts |
| Keynote 2026 · 6 slides | `tpl-5191d05acbe90d418366` | A dark launch deck with a luminous cover |
| Tennis · 11 slides | `tpl-460827c943e10b2cf167` | An illustrated lesson for beginners |
| Nature in Harmony · 9 slides | `tpl-7406c78aca635dc6b922` | Landscape photography with restrained typography |

### From slides to a narrated video

> Use DesignX template `tpl-460827c943e10b2cf167` to make a 16:9 lesson on tennis scoring for beginners. Walk through one game from 0–0 to deuce. Then make a 60-second video and reveal each score as the narrator says it.

[Code2Video](code2video/SKILL.md) can also start from an existing PPTX. It reuses editable objects, times animations and slide changes to the recorded narration, and exports an MP4. This requires a speech source and a video exporter. The included [Windows workflow](code2video/references/powerpoint.md) uses desktop PowerPoint.

> [!NOTE]
> A slide rendered as a single image starts out flat. [DesignX Image Decomposition](skills/designx/SKILL.md#offer-design-vectorization-after-delivery) can recover editable text and simple shapes in a PPTX. Photos remain images. For automatic splitting, Aixio needs approval to upload the pages and may charge credits. You can also upload the images yourself on [Hugging Face](https://huggingface.co/spaces/AIXIO/DesignX-Image-Decomposition) or [ModelScope](https://www.modelscope.cn/studios/AIXIO/DesignX-Image-Decomposition).

<a id="find-or-archive-a-template"></a>
<a id="add-templates-locally"></a>

### Build a personal library

> Save these three pages as one DesignX template. Keep the page order, write reusable layout instructions and give me the template ID. Keep it local.

The agent [archives the reference](classify-design-figure/SKILL.md#archive-and-maintain) with its original images, `metadata.json` and `SKILL.en.md`. Next time, use the ID or describe the design. To see how a reference becomes reusable instructions, read the [flyer example](rewrite-reverse-image-prompt/references/example-flyer.md).

<a id="getting-started"></a>
<a id="template-library-commands"></a>

## Command line

Run these commands from the DesignX folder. Create a virtual environment once, then use its Python for the remaining steps.

<details>
<summary><strong>Windows · PowerShell</strong></summary>

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If activation is unavailable, replace `python` below with `.\.venv\Scripts\python.exe`.

</details>

<details>
<summary><strong>macOS and Linux</strong></summary>

```sh
python3 -m venv .venv
. .venv/bin/activate
```

You can also use `.venv/bin/python` directly.

</details>

### Choose a template platform

```sh
python dx doctor --detect
```

Look for `platform` in the result. On a fresh machine, DesignX checks the public catalog and search index on Hugging Face first, then tries ModelScope if needed. Choose one row and run both commands for that platform.

| Platform | Install dependencies | Initialize the library |
| --- | --- | --- |
| `hf` · [Hugging Face](https://huggingface.co/datasets/AIXIO/DesignX) | `python -m pip install Pillow huggingface_hub` | `python dx --platform hf clone` |
| `ms` · [ModelScope](https://www.modelscope.cn/datasets/AIXIO/DesignX-MS) | `python -m pip install Pillow "modelscope-hub>=0.7.3"` | `python dx --platform ms clone` |

`git clone` gets the code. `dx clone` initializes the catalog, search index and local operation log, reusing valid records. DesignX downloads previews and full template packages on demand. To use both platforms, keep [separate workspaces](skills/designx/SKILL.md#choose-the-dataset-platform).

<a id="connect-a-template-library"></a>

<details>
<summary><strong>Use an existing personal dataset</strong></summary>

Sign in if needed. Replace `YOUR-ACCOUNT` and select a new directory to keep this library separate from your main workspace.

```sh
python dx --platform hf clone --source YOUR-ACCOUNT/DesignX-dev --directory ../DesignX-dev
python dx search "iced latte" --directory ../DesignX-dev --no-previews
```

For ModelScope, use `--platform ms` on the clone command. Pass the same `--directory` on later library commands. [Hugging Face clone options](DX-hf-command/commands/clone/SKILL.md) · [ModelScope clone options](DX-ms-command/commands/clone/SKILL.md)

</details>

### Search and retrieve

```sh
python dx search "iced latte" --type Poster --aspect-ratio 2:3 --limit 3 --no-previews
```

Look for `skill_path` in the JSON results. Its final segment is the template ID. Omit `--no-previews` to cache page images. For exact ratios, add `--strict`. Otherwise, `relaxed_filters` tells you when DesignX included a nearby format.

```sh
python dx retrieve tpl-3a981c635e0512d11cbe
```

Open `SKILL.en.md` in the returned `directory` to inspect the design instructions. The CLI retrieves the reference. Your agent and its image tool render the new design.

<details>
<summary><strong>Advanced search, local archiving and integrations</strong></summary>

| Task | Command |
| --- | --- |
| Search in two languages | `python dx search "iced latte" --variant "冰拿铁" --type Poster --no-previews` |
| Expand a short list | `python dx search "iced latte" --broader "iced coffee" --broader coffee` |
| Skip a previous result | `python dx search "iced latte" --exclude tpl-3a981c635e0512d11cbe` |
| Archive [prepared files](classify-design-figure/references/archive-schema.md) | `python dx add --asset poster.png --record candidate.json --english-skill SKILL.en.md` |
| Archive a [batch](classify-design-figure/SKILL.md#add-multiple-templates) | `python dx add --batch jobs.json` |
| Create or verify the private directory before writing recommendation files (default `.designx-state/`) | `python dx preferences init-state` |
| Rank [reviewed candidates](classify-design-figure/references/personalized-ranking.md#example-input) | `python dx recommend --input .designx-state/reviewed.json` |
| Inspect product poster preferences | `python dx preferences read --type Poster --scenario "Brand & Marketing Communication" --purpose "Product Promotion"` |
| Export JSON tool definitions | `python dx tools` |
| Start a local [MCP server](skills/designx/references/clients.md#optional-mcp-server) after installing `mcp>=1.12,<2` | `python dx mcp --directory .` |

The [JSON and MCP adapters](skills/designx/references/clients.md) expose four read-only tools for diagnostics, Skill instructions, local search and local template inspection. A host with the appropriate permissions handles downloads, rendering and writes.

</details>

## Updates and contributions

### Check for updates

Send `dx update` **in chat** to preview changes to the Skills, your local catalog and any existing personal dataset. With local execution, the Skill also checks on the first use after each 15-day interval. You choose which updates to apply. [Update settings](designx-update/SKILL.md)

To preview only the changes from the official catalog in your terminal, run `python dx sync-local --dry-run`. Omit `--dry-run` to apply them while preserving local additions and operation history.

<a id="sync-and-publish"></a>

<details>
<summary><strong>Publish a personal library or submit templates for review</strong></summary>

**New datasets created by `dx fork` or a first `dx push` are public by default.** Sign in to the selected platform and check the destination and files before publishing. For a private library, see [private publication on Hugging Face](DX-hf-command/commands/push/SKILL.md). Packaging requires `pyarrow`, `PyYAML` and Pillow. ModelScope writes also require Git LFS.

| Task | Where to run it | Action |
| --- | --- | --- |
| Start a personal dataset from the official catalog | Terminal | `python dx --platform hf fork` or `python dx --platform ms fork` |
| Merge records from your personal dataset into the workspace | Terminal | `python dx pull` |
| Preview official updates to an existing personal dataset | Terminal | `python dx --platform hf sync-upstream --dry-run` or use `--platform ms` |
| Publish your templates to your personal dataset, typically `<account>/DesignX-dev` | Agent chat | `dx push` |
| Submit eligible additions for official review | Agent chat | `dx submit` |
| Review a submission as a maintainer | Agent chat | `dx merge <submission URL>` |

For an existing local library, `dx push` can create the personal dataset on first publication. Follow the [remote write workflow](skills/designx/SKILL.md#remote-write-authorization) for the selected platform. Submissions use a [Hugging Face Discussion](DX-hf-command/commands/submit/SKILL.md) or a [ModelScope Issue](DX-ms-command/commands/submit/SKILL.md).

</details>

## FAQ

**Can I chat in one language and design in another?**

Yes. For example, ask in English for a poster that says “冰拿铁上新”. The agent [searches in both languages](classify-design-figure/SKILL.md#multilingual-template-search) and keeps the wording you specified for the artwork.

<a id="connect-aixio-when-a-model-is-missing"></a>

**What if my client can’t generate the image I need?**

If a required tool is missing, DesignX can offer [Aixio](aixio-fallback/SKILL.md) for one task or as an ongoing fallback. You decide whether to connect. Generation may use credits. You can check your local setting with `python -B aixio-fallback/scripts/fallback.py status`.

**Can I work offline?**

With an initialized library, use `python dx doctor` for local diagnostics, `dx search` with `--no-previews` for ranking and `dx retrieve` with `--local-only` for downloaded templates. `DESIGNX_OFFLINE=1` disables automatic platform probes. Rendering depends on your image provider.

**What if the catalog is unreachable?**

In a new workspace with no platform assigned, run `python dx doctor --refresh` after changing networks. For an existing library, check the configured source and the search result’s `warnings`. A `preview_error` means a match was found but its preview could not be retrieved.

### Where DesignX stores data

| Location | Contents |
| --- | --- |
| `~/.designx/config.json` and `~/.designx/environment.json` | Saved checkout and detected platform |
| `catalog.json`, `search-index.sqlite3` and `operations.json` | Catalog, search index and local author history in the workspace |
| `items/` and `.designx-cache/` | Retrieved or archived templates, cached previews and packages |
| `.designx-state/preferences.sqlite3` | Private record of confirmed choices, excluded from published templates |

In a typical round of ten, the first six recommendations are based on the current request alone. Recent choices can influence the other four. Ask to ignore history for a round or [inspect how ranking works](classify-design-figure/references/personalized-ranking.md).

<a id="how-to-use-the-skills"></a>

## Documentation

| Topic | Guides |
| --- | --- |
| Agent setup | [DesignX Skill](skills/designx/SKILL.md) · [Clients, JSON and MCP](skills/designx/references/clients.md) |
| Templates | [Search and selection](classify-design-figure/SKILL.md) · [Write prompts](rewrite-reverse-image-prompt/SKILL.md) · [Remove a local template](classify-design-figure/remove-template/SKILL.md) · [Preferences](summarize-design-preferences/SKILL.md) |
| Images and video | [Image generation and editing](imagegen/SKILL.md) · [Optional Aixio connection](aixio-fallback/SKILL.md) · [Code2Video](code2video/SKILL.md) |
| Dataset commands | [Hugging Face](DX-hf-command/commands/references/dx-commands.md) · [ModelScope](DX-ms-command/commands/references/dx-commands.md) |
| Maintenance | [Hugging Face releases](DX-hf-command/designx-dataset-release/SKILL.md) · [ModelScope releases](DX-ms-command/designx-dataset-release/SKILL.md) |

## License

The `imagegen/` directory includes an [Apache 2.0 license](imagegen/LICENSE.txt). DesignX currently has no repository-wide license.

## Contact & Collaboration

Looking to collaborate, integrate DesignX into your workflow, or ask a question?

- 💬 **Questions & sharing** — [GitHub Issues](https://github.com/Aixio-AI/DesignX/issues)
- 🐛 **Bug reports & feature requests** — [GitHub Issues](https://github.com/Aixio-AI/DesignX/issues)

## Star History

<p align="center">
  <a href="https://www.star-history.com/#Aixio-AI/DesignX&Date">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=Aixio-AI/DesignX&type=Date&theme=dark">
      <img src="https://api.star-history.com/svg?repos=Aixio-AI/DesignX&type=Date" alt="Star History Chart for Aixio-AI/DesignX" width="700">
    </picture>
  </a>
</p>

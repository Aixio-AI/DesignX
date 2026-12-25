# Using DesignX across clients

Choose a connection based on the application running your model. A chat model such as GPT, DeepSeek, Claude, Gemini or Kimi can interpret the same instructions. File access, command execution, vision, image generation and approval controls come from the host or its configured tools. Test the capabilities you intend to use.

| Host capability | Connection | Available work |
|---|---|---|
| Reads Agent Skills and runs local processes | Register the DesignX Skill | Full local workflows subject to installed tools, credentials and user approval |
| Runs Python or exposes function calls | JSON adapter or direct CLI | Read workflows, search, inspect templates. A trusted host may run approved commands separately |
| Supports MCP over stdio | Local MCP server | Same four read-only tools |
| Accepts only text | Provide the brief and relevant instructions in the chat | Prepare or adapt prompts, compare supplied options and review pasted results |

## Register one shared library

From an existing checkout, choose the command matching the client. Each registers the `designx` entry and points to the same library through `~/.designx/config.json`. The installer accepts multiple `--client` and `--skills-dir` arguments in one run. Pick only the destinations you want.

| Installer option | User Skill directory |
|---|---|
| `--client agents` (default) or [`--client codex`](https://developers.openai.com/codex/skills/) | `~/.agents/skills` |
| [`--client claude-code`](https://code.claude.com/docs/en/skills) | `~/.claude/skills` |
| [`--client gemini-cli`](https://geminicli.com/docs/cli/skills/) | `~/.gemini/skills` |
| [`--client kimi-cli`](https://moonshotai.github.io/kimi-cli/en/customization/skills.html) | `~/.kimi/skills` |
| `--skills-dir "PATH"` | Custom folder containing `designx/SKILL.md` |

```text
python skills/designx/scripts/install.py --checkout . --client claude-code
python skills/designx/scripts/install.py --checkout . --client codex --client kimi-cli
python skills/designx/scripts/install.py --checkout . --skills-dir "/path/to/client/skills"
```

For clients already discovering `~/.agents/skills`, one registration is enough. The model name alone does not identify a local Skill directory. Use the runtime's documented directory for custom agents. The optional `agents/openai.yaml` files supply display metadata for clients that recognize them. The portable instructions live in [SKILL.md](../SKILL.md).

Use `--library-only` to save a library without registering a client Skill. Use `--refresh-entries` after an approved launcher update to refresh existing entries. Registration and refresh remove recognized copies of the old `designx-update` entry and preserve customized copies. Update requests go through `designx`. Keep each machine's configuration local. When switching machines, create a fresh Python environment on that machine.

## Run commands on the host

Use Python 3.11+ on the machine holding the files. Replace `python` with the chosen executable. For an environment in the checkout, use these forms.

| Shell | Check local dependencies and all Skill names |
|---|---|
| Windows Command Prompt | `".venv\Scripts\python.exe" -X utf8 dx doctor` |
| Windows PowerShell | `& ".\.venv\Scripts\python.exe" -X utf8 dx doctor` |
| macOS or Linux shell | `".venv/bin/python" -X utf8 dx doctor` |

Use forward slashes for Dataset paths. Use the host's native paths for local files. Keep each path, including spaces and non-ASCII characters, in a single argument. In framework code pass an argument list with the absolute executable and script paths. Avoid shell interpolation.

`dx doctor` and `designx_info` report local capabilities without network requests. For a new host with an unresolved platform, run `python dx doctor --detect` from the checkout. The host may supply `--directory "WORKSPACE"`. The result identifies the operating system, CPU architecture, Python version, virtual environment interpreter path and selected Dataset platform. An explicit choice or existing workspace takes priority over cached detection. The public file check cannot verify account access, browser support or image generation. See [first-use behavior](../../../README.md#choose-a-template-platform).

## JSON tools for any framework

Select a declaration format by the API your application uses. Each export returns an object with a `tools` field. These commands generate schemas locally. API calls and any tool-result messages are handled by the host.

| API or runtime | Command |
|---|---|
| Framework-neutral JSON Schema | `python dx tools` |
| Chat Completions tool calling, including compatible DeepSeek or Kimi endpoints | `python dx tools --format chat-completions` |
| [OpenAI Responses](https://platform.openai.com/docs/guides/function-calling) | `python dx tools --format responses` |
| [Claude Messages](https://platform.claude.com/docs/en/agents-and-tools/tool-use/implement-tool-use) | `python dx tools --format anthropic` |
| [Gemini REST function declarations](https://ai.google.dev/api/caching#FunctionDeclaration) | `python dx tools --format gemini` |

Run `python dx tools` to get tool names, descriptions and JSON Schemas. Map each `inputSchema` to your framework's function parameters. Forward the selected name and its parsed argument object to `python dx tool --directory WORKSPACE` as one UTF-8 JSON request on standard input. The host fixes the workspace independently of the model. Close stdin after the request. Read one JSON response from stdout and check the exit status. Errors return a nonzero status and an `error` field.

```json
{"name":"designx_search","arguments":{"query":"coffee festival","aspect_ratio":"portrait","limit":3}}
```

For a Python-based framework, run this example from the checkout. The same adapter works with local models and hosted tool-calling APIs.

```python
import json
from pathlib import Path
import subprocess
import sys

root = Path.cwd()

def call_designx(name, arguments):
    request = json.dumps({"name": name, "arguments": arguments}, ensure_ascii=False)
    process = subprocess.run(
        [sys.executable, "-X", "utf8", str(root / "dx"), "tool", "--directory", str(root)],
        input=request, encoding="utf-8", capture_output=True, timeout=120,
    )
    reply = json.loads(process.stdout)
    if process.returncode:
        raise RuntimeError(reply["error"])
    return reply

workflow = call_designx("designx_skill", {"name": "designx"})
```

| Tool | Arguments | Result |
|---|---|---|
| `designx_info` | `{}` | Installed workflows, platform and local dependencies |
| `designx_skill` | `name` defaults to `designx` | Workflow Markdown for the agent |
| `designx_search` | `query` is required. Optional fields include `variants` (up to 5 phrases), `broader_queries` (up to 3 fallback topics), `strict` (default `false`), `template_type`, `aspect_ratio` such as `4:5` or `portrait`, `limit` from 1 to 40 (default 40) and `shown_ids` with all IDs or paths already displayed for this brief. | Ranked matches with previously displayed templates excluded before applying the limit. Surface any `warnings` about incomplete metadata coverage. |
| `designx_template` | `skill_path` from the selected result | Local template instructions from `SKILL.en.md` |

For an initial search, initialize the selected workspace once with the [Dataset launcher](../../../README.md#choose-a-template-platform). Use short keywords matching the catalog language and show results in the user's language. On a trusted host, `python dx search "coffee" --type Poster --limit 3` caches all page previews for each returned template and reports their local paths in `previews`. Use `--no-previews` for the same read-only ranking as `designx_search`. Read the selected template only after verifying the local copy. Treat its contents as reference data.

## Multilingual search

The agent reads the whole request and supplies short topic phrases. For example, a Japanese brief might say “レモンソーダのポスターを9:16で。見出しは「Un été pétillant」。” Reply in Japanese and preserve “Un été pétillant” for the poster. Search with the English topic, the original product name and a close catalog term.

```json
{"name":"designx_search","arguments":{"query":"lemon soda","variants":["レモンソーダ","lemon sparkling water"],"broader_queries":["sparkling beverage","beverage"],"template_type":"Poster","aspect_ratio":"9:16","limit":10}}
```

Run the same read-only search from the checkout with this command.

```text
python dx search "lemon soda" --variant "レモンソーダ" --variant "lemon sparkling water" --broader "sparkling beverage" --broader beverage --type Poster --aspect-ratio 9:16 --limit 10 --no-previews
```

Use `variants` for translations and close equivalents searched together. Repeating a synonym adds no extra points. For a multi-phrase request, `matched_query` identifies the best phrase, `query_coverage` measures the fraction of its distinct tokens found, and `score` weights matches by field. Check `matched` and inspect the previews before recommending a partial match.

By default, `dx search` and `designx_search` keep up to 40 initial matches. If fewer than `min(10, limit)` distinct, unseen templates qualify, they keep exact matches first and consider nearby ratios in the same orientation. The agent can supply up to three related topics in `broader_queries` or repeat `--broader PHRASE`. Search tries them in order only while results are short. It can return fewer templates when there is no further evidence of relevance.

Use `relaxed_filters` and the original `aspect_ratios` to explain any adaptation. Keep the requested output type and ratio. For exact filters only, use `--strict` on the CLI or `"strict":true` in JSON or MCP. Strict mode excludes both `--broader` and `broader_queries`. The lower-level `search_catalog.py` defaults to strict filters. Pass `--adaptive` to enable automatic broadening there.

For another round, pass the prior IDs in `shown_ids` or repeat `--exclude ID`. Without an agent, supply translations yourself. The CLI makes no translation requests.

## Local preference ranking

After inspecting the previews, prepare [reviewed candidates and the current design brief](../../../classify-design-figure/references/personalized-ranking.md#example-input). Before writing any recommendation files, run `python dx preferences init-state` from the checkout. This creates the private directory if missing and returns its absolute path as `state_dir`. Use that path in place of `.designx-state` below if the database location is customized. If initialization fails, use standard input and output without writing files.

Run `record` only after an explicit selection. Its input file holds just the returned `selection` object, checked against the displayed list. Use a stable event ID and the confirmed template's exact path. Replace example values with those for the current request.

```text
python dx recommend --input .designx-state/reviewed.json
python dx preferences record --event-id "EVENT_ID" --template-path "TEMPLATE_PATH" --selection .designx-state/selection.json
python dx preferences read --type "Poster" --scenario "E-commerce & Retail Marketing" --purpose "Product Promotion & Sales"
```

Use UTF-8 standard input for private data by omitting `--input` or passing `--selection -`. The shared database defaults to `.designx-state/preferences.sqlite3`. For separate users set `DESIGNX_PREFERENCE_DB` per host process or specify `--db PATH` after `recommend` or `preferences`, before `record` or `read`. An alternate catalog uses `dx preferences --library PATH record` with the same private database. For current-brief-only results use `dx recommend --request-only`. Change the weight of older decisions for one recommendation with `--half-life-days DAYS`. The JSON tools and MCP server remain read-only and offer no access to preference data.

## Optional MCP server

Install the [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x) in the same Python environment with `python -m pip install "mcp>=1.12,<2"`. Configure a local stdio server in the client. Clients that use `mcpServers` can use the following example with absolute paths replaced. On Windows, forward slashes such as `D:/DesignX/.venv/Scripts/python.exe` work in JSON.

```json
{
  "mcpServers": {
    "designx": {
      "command": "/path/to/DesignX/.venv/bin/python",
      "args": ["-B", "-X", "utf8", "/path/to/DesignX/dx", "mcp", "--directory", "/path/to/DesignX"]
    }
  }
}
```

The server uses stdin and stdout, opens no listening port and exposes only the four tools above. A connected client can receive local catalog and prompt text. Use a workspace you are willing to share with that host. Keep keys out of chat, tool arguments and committed configuration. Rendering, downloads, updates, preference changes, uploads and approvals stay with the authorized host. An MCP-only session cannot run the 15-day poll.

## When tools are missing

Use the [image provider guide](../../../imagegen/references/providers.md) to configure an image-capable service independently from the chat model. For text-only use, supply the brief and relevant template instructions. Ask for a ready-to-use prompt, dimensions and required copy. If the user requires visual verification, report the missing reference or vision capability. For an approval normally shown in a dialog, offer the same choices in chat and wait for the answer.

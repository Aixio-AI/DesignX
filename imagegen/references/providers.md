# Configure image generation APIs

The Skill uses the current platform's image tool when it is available. Configure an API profile if you want a fallback or want the Skill to always use a provider of your choice.

## Use any conversation model or framework

Install Pillow in the active Python environment with `python -m pip install Pillow` for live API responses. The adapters check the returned image before saving it. A failed decode leaves an existing output file unchanged, even with `--force`. ModelScope retains the original file for a matching format and applies EXIF orientation when converting formats.

GPT, DeepSeek, Claude, Gemini, Kimi and other assistants can supply the prompt and orchestrate tools. Select an image-capable renderer separately. A host can expose its own image tool or wrap the CLI as a function. A text-only framework can receive the finished prompt and reference instructions for rendering elsewhere.

Run examples from the DesignX root. `python` represents Python 3.11+ in the chosen environment. On Windows use `.\.venv\Scripts\python.exe` or an available Python launcher such as `py -3`. On macOS and Linux use `.venv/bin/python` or `python3`. Commands below fit on one line for PowerShell, cmd and POSIX shells. In a framework, pass arguments separately without a shell. The script accepts absolute paths, including paths with spaces. Use UTF-8 input files and capture UTF-8 output.

```python
from pathlib import Path
import json
import subprocess
import sys

# Run in the selected environment with the DesignX root as the working directory.
cli = [sys.executable, "-X", "utf8", str(Path("imagegen/scripts/image_api.py").resolve())]
status = json.loads(subprocess.check_output([*cli, "status"], encoding="utf-8"))
if "generate" in status["supported_commands"]:
    subprocess.run([*cli, "generate", "--prompt", "深圳湾日落", "--out", "poster.png",
                    "--dry-run"], check=True)
```

`status` describes the bundled adapter's operations. Confirm that the selected model supports them. Use `--dry-run` to check arguments offline. For an approved live request omit that flag, check the exit code, then inspect the output at `--out`. Use a new filename for each result. Keep inputs within the user's chosen provider and destination.

## Use Aixio when a model is missing

Use [aixio-fallback](../../aixio-fallback/SKILL.md) for the optional hosted MCP connection. Browser sign-in keeps its credentials with the host. Leave the image API profile unchanged. The fallback checks the specific operation on each request and can remember the user's choice. A host with a working image generator might still need a video model or editable layers.

## Save a profile

Place the JSON profile at `~/.config/designx/imagegen.json` (or `$XDG_CONFIG_HOME/designx/imagegen.json` if `XDG_CONFIG_HOME` is set). On Windows the home-relative path is typically `%USERPROFILE%\.config\designx\imagegen.json`. `DESIGNX_IMAGEGEN_CONFIG` selects a different profile for the current environment. A per-call `--config "path/to/profile.json"` before the command takes precedence. Use forward slashes in JSON paths on all systems, or escape Windows backslashes.

```json
{
  "provider": "gemini",
  "model": "gemini-nano-banana-3",
  "api_key_file": "gemini.key",
  "prefer_api": true
}
```

- `provider` selects the image API. Bundled adapters are `gemini`, `modelscope`, `openai` and `compatible`.
- `model` pins the provider's model. A supported `--model` argument overrides it for one call.
- `api_key_file` points to a plain-text file containing only the key. Relative paths are resolved from the JSON profile. Keep the file private and outside Git. If the user asks to keep using a supplied key file, save a profile that references the file rather than copying its contents. The `api_key` field also accepts an inline key in an existing private JSON profile. Use `api_key_env` to name a credential variable. Configure one of these fields, or omit them to use the provider's default variable.
- `prefer_api: true` makes the configured API the default even when a platform tool is available. Omit it or use `false` to keep the API as a fallback. A choice made for the current request takes precedence.

Ask for a local file path or an environment variable when credentials are missing. Use credentials only for the selected provider and endpoint. Run `status` to inspect the configuration without displaying the key.

```text
python -X utf8 imagegen/scripts/image_api.py status
```

## Compatible image endpoints and local servers

Use this profile for a user-selected endpoint that accepts an Images API request with an arbitrary provider model ID. Replace the example values with those of the chosen renderer.

```json
{
  "provider": "compatible",
  "base_url": "https://images.example.org/v1",
  "model": "organization/image-model",
  "api_key_env": "MY_IMAGE_KEY"
}
```

The adapter needs `python -m pip install httpx Pillow` for live calls. Set an explicit HTTPS base URL including its version path. For a local server use a loopback address such as `http://127.0.0.1:8080/v1`. Omit all credential fields only for an anonymous loopback server. No chat key is selected automatically. The adapter sends a bearer token only when configured and rejects redirects.

| Command | Request | Result |
| --- | --- | --- |
| `generate` | JSON POST to `/images/generations` | One inline image in `data[0].b64_json` |
| `edit` | Multipart POST to `/images/edits` with one `image` | One inline image in `data[0].b64_json` |

Both operations send `model`, `prompt`, `response_format=b64_json` and optionally `size`. Match the output extension to the server's PNG, JPEG or WebP data. No returned URLs are fetched. Use a native tool or SDK for endpoints with other schemas, asynchronous jobs, masks or multiple references.

```text
python -X utf8 imagegen/scripts/image_api.py generate --prompt "A ceramic teapot" --out teapot.png --dry-run
python -X utf8 imagegen/scripts/image_api.py edit --prompt-file "edit brief.txt" --image input.png --out edit.png --dry-run
```

## Gemini Developer API

Use `provider: "gemini"` with a key file or `GEMINI_API_KEY` / `GOOGLE_API_KEY`. The adapter supports text-to-image generation and image editing with local input files. Nano Banana 3 supports native transparent PNG with `--background transparent`, along with `--aspect-ratio` and `--image-size` controls. Check the model's supported options before overriding it. [Google image generation documentation](https://aistudio.google.com/docs/image-generation) · [Gemini Nano Banana 3](https://aistudio.google.com/docs/models/gemini-nano-banana-3)

```text
python -X utf8 imagegen/scripts/image_api.py generate --prompt "A ceramic teapot on a linen tablecloth" --out output/imagegen/teapot.png

python -X utf8 imagegen/scripts/image_api.py edit --image input.png --out output/imagegen/teapot-edited.png --prompt "Change only the teapot color to dark green. Preserve the composition."
```

## ModelScope API-Inference

Use `provider: "modelscope"` with an image generation model that supports API-Inference on ModelScope China and a key file or `MODELSCOPE_API_KEY` / `MODELSCOPE_TOKEN`. The adapter defaults to `Qwen/Qwen-Image`, submits text-to-image jobs and waits for the resulting image. For image editing, use a native editing tool or a provider that exposes the required editing operation. [Qwen-Image on ModelScope](https://www.modelscope.cn/models/Qwen/Qwen-Image) · [ModelScope API-Inference example](https://www.modelscope.cn/models/MusePublic/Qwen-image/summary)

```text
python -X utf8 imagegen/scripts/image_api.py generate --model Qwen/Qwen-Image --prompt "A ceramic teapot on linen" --out output/imagegen/teapot.png
```

## OpenAI GPT Image API

Use `provider: "openai"` with a key file or `OPENAI_API_KEY`. The existing adapter supports generation, editing, and JSONL batch generation. Install the `openai` Python package for live calls. For a user-selected GPT Image-compatible gateway, set `base_url` in the profile to its API base URL, including the version path if required. Provide the gateway's credential explicitly with `api_key_file`, `api_key_env`, or `api_key`. Its model IDs and responses must match the GPT Image adapter's supported contract. [OpenAI CLI reference](cli.md) · [GPT Image parameters](image-api.md) · [Network troubleshooting](codex-network.md)

## Another image API

For an API with a different contract, use the provider's own documented image tool or SDK. Ask for the provider, selected model, endpoint, and credential-file path when needed. Save the provider and its settings in the same profile when the user wants it as their default. Read secrets inside the calling process and keep them out of command-line arguments, logs, and project files. Verify the API supports the requested operation before sending prompts or image inputs.

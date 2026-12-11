# Configure image generation APIs

The Skill uses the current platform's image tool when it is available. Configure an API profile if you want a fallback or want the Skill to always use a provider of your choice.

## Save a profile

Place the JSON profile at `~/.config/designx/imagegen.json` (or `$XDG_CONFIG_HOME/designx/imagegen.json` if `XDG_CONFIG_HOME` is set). `DESIGNX_IMAGEGEN_CONFIG` selects a different profile for the current environment. A per-call `--config /path/to/profile.json` takes precedence.

```json
{
  "provider": "gemini",
  "model": "gemini-nano-banana-3",
  "api_key_file": "/path/to/gemini.key",
  "prefer_api": true
}
```

- `provider` selects the API. `gemini`, `modelscope`, and `openai` have bundled adapters.
- `model` pins the provider's model. A supported `--model` argument overrides it for one call.
- `api_key_file` points to a plain-text file containing only the key. Relative paths are resolved from the JSON profile. Keep the file private and outside Git. If the user asks to keep using a supplied key file, save a profile that references the file rather than copying its contents. The `api_key` field also accepts an inline key in an existing private JSON profile. Use `api_key_env` to name a credential variable. Configure one of these fields, or omit them to use the provider's default variable.
- `prefer_api: true` makes the configured API the default even when a platform tool is available. Omit it or use `false` to keep the API as a fallback. A choice made for the current request takes precedence.

Ask for a local file path or an environment variable when credentials are missing. Use credentials only for the selected provider and endpoint. Run `status` to inspect the configuration without displaying the key.

```bash
python3 imagegen/scripts/image_api.py status
```

Run these examples from the DesignX checkout root. Add `--dry-run` to validate arguments without calling the API.

## Gemini Developer API

Use `provider: "gemini"` with a key file or `GEMINI_API_KEY` / `GOOGLE_API_KEY`. The adapter supports text-to-image generation and image editing with local input files. Nano Banana 3 supports native transparent PNG with `--background transparent`, along with `--aspect-ratio` and `--image-size` controls. Check the model's supported options before overriding it. [Google image generation documentation](https://aistudio.google.com/docs/image-generation) · [Gemini Nano Banana 3](https://aistudio.google.com/docs/models/gemini-nano-banana-3)

```bash
python3 imagegen/scripts/image_api.py generate \
  --prompt "A ceramic teapot on a linen tablecloth" --out output/imagegen/teapot.png

python3 imagegen/scripts/image_api.py edit \
  --image input.png --out output/imagegen/teapot-edited.png \
  --prompt "Change only the teapot color to dark green. Preserve the composition."
```

## ModelScope API-Inference

Use `provider: "modelscope"` with an image generation model that supports API-Inference on ModelScope China and a key file or `MODELSCOPE_API_KEY` / `MODELSCOPE_TOKEN`. The adapter defaults to `Qwen/Qwen-Image`, submits text-to-image jobs and waits for the resulting image. For image editing, use a native editing tool or a provider that exposes the required editing operation. [Qwen-Image on ModelScope](https://www.modelscope.cn/models/Qwen/Qwen-Image) · [ModelScope API-Inference example](https://www.modelscope.cn/models/MusePublic/Qwen-image/summary)

```bash
python3 imagegen/scripts/image_api.py generate \
  --model Qwen/Qwen-Image --prompt "A ceramic teapot on linen" \
  --out output/imagegen/teapot.png
```

## OpenAI GPT Image API

Use `provider: "openai"` with a key file or `OPENAI_API_KEY`. The existing adapter supports generation, editing, and JSONL batch generation. Install the `openai` Python package for live calls. For a user-selected GPT Image-compatible gateway, set `base_url` in the profile to its API base URL, including the version path if required. Provide the gateway's credential explicitly with `api_key_file`, `api_key_env`, or `api_key`. Its model IDs and responses must match the GPT Image adapter's supported contract. [OpenAI CLI reference](cli.md) · [GPT Image parameters](image-api.md) · [Network troubleshooting](codex-network.md)

## Another image API

For an API with a different contract, use the provider's own documented image tool or SDK. Ask for the provider, selected model, endpoint, and credential-file path when needed. Save the provider and its settings in the same profile when the user wants it as their default. Read secrets inside the calling process and keep them out of command-line arguments, logs, and project files. Verify the API supports the requested operation before sending prompts or image inputs.

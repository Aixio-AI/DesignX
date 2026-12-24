# OpenAI GPT Image CLI reference

> DesignX copy. The quick-start path below points to the CLI bundled with this library.

Read this reference when the skill selects the GPT Image adapter in `scripts/image_gen.py`. Use the provider selection rules in [`SKILL.md`](../SKILL.md) for single images and batches.

## What this CLI does
- `generate`: generate a new image from a prompt
- `edit`: edit one or more existing images
- `generate-batch`: run many generation jobs from a JSONL file

Real API calls require **network access** + `OPENAI_API_KEY`. `--dry-run` does not.

## CLI path

Run from the DesignX library root with the selected Python 3.11+ interpreter. Replace `python` with `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS and Linux. For an external working directory, pass the absolute script path. Hosts that invoke functions can send the listed arguments as an array. For saved profiles and other image providers, use the [provider launcher](providers.md).

Install dependencies with the same interpreter using `python -m pip install openai Pillow` or your environment's package manager.

## Quick start

Dry-run (no API call; no network required; does not require the `openai` package):

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "Test" --out output/imagegen/test.png --dry-run
```

Notes:
- One-off dry-runs print the API payload and the computed output path(s).
- Repo-local finals should live under `output/imagegen/`.

Generate (requires `OPENAI_API_KEY` + network):

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "A cozy alpine cabin at dawn" --size 1024x1024 --out output/imagegen/alpine-cabin.png
```

Edit:

```text
python -X utf8 imagegen/scripts/image_gen.py edit --image input.png --prompt "Replace only the background with a warm sunset" --out output/imagegen/sunset-edit.png
```

## Running the adapter directly

Use the bundled CLI (`python -X utf8 imagegen/scripts/image_gen.py ...`) after activating the correct environment. Direct examples use the OpenAI SDK's API environment variables.

## Defaults
- Model: `gpt-image-2`
- Supported model family for this CLI: GPT Image models (`gpt-image-*`)
- Size: `auto`
- Quality: `medium`
- Output format: `png`
- Default one-off output path: `output/imagegen/output.png`
- Background: unspecified unless `--background` is set

## gpt-image-2 size and model guidance

`gpt-image-2` is the default model when using this adapter without a model override.

- Use `--quality low` for fast drafts, thumbnails, and quick iterations.
- Use `--quality medium`, `--quality high`, or `--quality auto` for final assets, dense text, diagrams, identity-sensitive edits, and high-resolution outputs.
- Square images are typically fastest. Use `--size 1024x1024` for quick square drafts.
- If the user asks for 4K-style output, use `--size 3840x2160` for landscape or `--size 2160x3840` for portrait.
- Do not pass `--input-fidelity` with `gpt-image-2`; this model always uses high fidelity for image inputs.
- `--background transparent` is supported by `gpt-image-1.5`. If the user selected another model, ask before changing it.

Popular `gpt-image-2` sizes:
- `1024x1024`
- `1536x1024`
- `1024x1536`
- `2048x2048`
- `2048x1152`
- `3840x2160`
- `2160x3840`
- `auto`

`gpt-image-2` size constraints:
- max edge `<= 3840px`
- both edges multiples of `16px`
- long edge to short edge ratio `<= 3:1`
- total pixels between `655,360` and `8,294,400`
- outputs above `2560x1440` total pixels are experimental

Fast draft:

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "A product thumbnail of a matte ceramic mug on a stone surface" --quality low --size 1024x1024 --out output/imagegen/mug-draft.png
```

Final 2K landscape:

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "A polished landing-page hero image of a matte ceramic mug on a stone surface" --quality high --size 2048x1152 --out output/imagegen/mug-hero.png
```

4K landscape:

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "A detailed architectural visualization at golden hour" --size 3840x2160 --quality high --out output/imagegen/architecture-4k.png
```

Generate a native transparent PNG with `gpt-image-1.5`:

```text
python -X utf8 imagegen/scripts/image_gen.py generate --model gpt-image-1.5 --prompt "A clean product cutout on a transparent background" --background transparent --output-format png --out output/imagegen/product-cutout.png
```

## Quality, input fidelity, and masks
These flags apply to the GPT Image adapter. Other providers expose their own controls.

- `--quality` works for `generate`, `edit`, and `generate-batch`: `low|medium|high|auto`
- `--input-fidelity` is **edit-only** and validated as `low|high`; it is not supported for `gpt-image-2`
- `--mask` is **edit-only**

Example:

```text
python -X utf8 imagegen/scripts/image_gen.py edit --model gpt-image-1.5 --image input.png --prompt "Change only the background" --quality high --input-fidelity high --out output/imagegen/background-edit.png
```

Mask notes:
- For multi-image edits, pass repeated `--image` flags. Their order is meaningful, so describe each image by index and role in the prompt.
- The CLI accepts a single `--mask`.
- Image and mask must be the same size and format and each under 50MB.
- Masks must include an alpha channel.
- If multiple input images are provided, the mask applies to the first image.
- Masking is prompt-guided; do not promise exact pixel-perfect mask boundaries.
- Use a PNG mask when possible; the script treats mask handling as best-effort and does not perform full preflight validation beyond file checks/warnings.
- In the edit prompt, repeat invariants (`change only the background; keep the subject unchanged`) to reduce drift.

## Output handling
- Use `tmp/imagegen/` for temporary JSONL inputs or scratch files.
- Use `output/imagegen/` for final outputs.
- Reruns fail if a target file already exists unless you pass `--force`.
- `--out-dir` changes one-off naming to `image_1.<ext>`, `image_2.<ext>`, and so on.
- Downscaled copies use the default suffix `-web` unless you override it.

## Common recipes

Generate with augmentation fields:

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "A minimal hero image of a ceramic coffee mug" --use-case "product-mockup" --style "clean product photography" --composition "wide product shot with usable negative space for page copy" --constraints "no logos, no text" --out output/imagegen/mug-hero.png
```

Generate + also write a downscaled copy for fast web loading:

```text
python -X utf8 imagegen/scripts/image_gen.py generate --prompt "A cozy alpine cabin at dawn" --size 1024x1024 --downscale-max-dim 1024 --out output/imagegen/alpine-cabin.png
```

Generate multiple prompts concurrently (async batch):

Save these two lines as a UTF-8 file at `tmp/imagegen/prompts.jsonl`.

```jsonl
{"prompt":"Cavernous hangar interior with a compact shuttle parked near the center","use_case":"stylized-concept","composition":"wide-angle, low-angle","lighting":"volumetric light rays through drifting fog","constraints":"no logos or trademarks; no watermark","size":"1536x1024"}
{"prompt":"Gray wolf in profile in a snowy forest","use_case":"photorealistic-natural","composition":"eye-level","constraints":"no logos or trademarks; no watermark","size":"1024x1024"}
```

```text
python -X utf8 imagegen/scripts/image_gen.py generate-batch --input tmp/imagegen/prompts.jsonl --out-dir output/imagegen/batch --concurrency 5
```

Notes:
- `generate-batch` requires `--out-dir`.
- Use `--concurrency` to control parallelism (default `5`).
- Per-job overrides are supported in JSONL (for example `size`, `quality`, `background`, `output_format`, `output_compression`, `moderation`, `n`, `model`, `out`, and prompt-augmentation fields).
- Each row overrides the shared defaults before validation. A bad row reports its input line and stops the batch before any API request. Dry runs and live calls omit `output_compression` on PNG rows and keep it for JPEG and WebP.
- `--n` generates multiple variants for a single prompt; `generate-batch` is for many different prompts.
- In batch mode, per-job `out` is treated as a filename under `--out-dir`.
- For many requested deliverable assets, provide one prompt/job per distinct asset and use semantic filenames when possible.

## CLI notes
- Supported sizes depend on the model. `gpt-image-2` supports flexible constrained sizes; older GPT Image models support `1024x1024`, `1536x1024`, `1024x1536`, or `auto`.
- True transparent CLI outputs require `output_format` to be `png` or `webp` and are not supported by `gpt-image-2`.
- `--prompt-file`, `--output-compression`, `--moderation`, `--max-attempts`, `--fail-fast`, `--force`, and `--no-augment` are supported.
- This CLI is intended for GPT Image models. Do not assume older non-GPT image-model behavior applies here.

## See also
- [GPT Image API parameters](image-api.md)
- [Prompt examples](sample-prompts.md)
- [API network and sandbox notes](codex-network.md)
- [Provider selection and transparent image workflow](../SKILL.md)

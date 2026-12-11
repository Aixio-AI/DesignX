---
name: "imagegen"
description: "Generate or edit raster images when the task benefits from AI-created bitmap visuals such as photos, illustrations, textures, sprites, mockups, or transparent-background cutouts. Use when the user wants to create a brand-new image, transform an existing image, or derive visual variants from references, and the output should be a bitmap asset rather than repo-native code or vector. Do not use when the task is better handled by editing existing SVG/vector/code-native assets, extending an established icon or logo system, or building the visual directly in HTML/CSS/canvas."
---

# Image Generation Skill

Generates or edits images for the current project (for example website assets, game assets, UI mockups, product mockups, wireframes, logo design, photorealistic images, or infographics).

For a new design requested with DesignX, complete the [DesignX template retrieval and selection workflow](../skills/designx/SKILL.md#retrieve-a-template-before-generating) before using the generation steps below.

When the user also asks to add the generated result to a DesignX library, pass it to [classify-design-figure](../classify-design-figure/SKILL.md#archive-and-maintain) for local archiving and operation logging.

## Choose the image provider

1. Apply the user's choice for this request first. If they specify an API, a provider, a model, or the platform's built-in tool, use that choice when it supports the task.
2. When the request leaves the provider open and the runtime has this checkout, run `python3 scripts/image_api.py status` from the `imagegen` directory to check for a saved API preference. Use only user-owned profiles. Use a configured profile with `prefer_api: true` before platform tools, including when its credential needs to be fixed. Read [API setup and provider examples](references/providers.md) when an API is selected or needed.
3. Otherwise use an image tool that the current platform exposes and that supports the requested operation. In Codex this is typically `image_gen`. In a Google environment with native image generation, use its Nano Banana capability. In ModelScope or another host, use its callable image capability when available. Check the tools in the actual session. A text or vision-input model alone does not generate images.
4. If no platform tool can do the requested operation or access to it is unavailable, use the user's configured API. When no API has been configured, ask for the preferred provider and a local key file or an environment variable. Also ask for the model or endpoint if the provider needs them. If the available profile cannot handle the task, identify the missing capability or credential and ask for a compatible API. Apply any saved or current API choice until the user changes it.

Keep generation and edits on the selected route, including retries and variants. A provider refusal or policy block is not a reason to switch routes. When a call may already have submitted a job, reconcile its result before issuing another request.

## Workflow

1. For a new image, identify the purpose, size or aspect ratio, exact text, and each reference's role. For an edit, identify the target, the requested change, and what must be preserved. Inputs supplied only for style, composition, mood, or subject reference can guide a new image. Pass them using the selected provider's supported inputs.
2. Adapt the prompt using [prompting guidance](references/prompting.md) and [sample prompts](references/sample-prompts.md) when helpful. Use the chosen image tool or API to produce the raster asset.
3. For Codex `image_gen`, follow the available tool's rules for local files and conversation images. Inspect any local image with `view_image` before editing. Pass a local file path when the tool supports it. For the returned image, copy the selected file to the requested or project destination if needed.
4. For multiple distinct assets, use distinct prompts. Generate each through the chosen route, or submit them as separate jobs when that API supports batch generation.
5. For transparent output, request alpha through the selected tool's documented control. Preserve alpha for edits unless the user asks to change it. Verify actual transparency in the delivered pixels. If the provider lacks native alpha, use local background removal when it meets the brief and verify the cutout. Read the provider reference for supported controls.
6. Inspect each result for the brief's composition, text, and edit constraints. Iterate with targeted changes. Use the user's destination when specified, save project assets in the project, and render preview-only results inline when supported. Use a new versioned filename for edits unless the user requests replacement. Report the provider or tool and the saved path for project assets.

## Prompt augmentation

Reformat user prompts into a structured, production-oriented spec. Make the user's goal clearer and more actionable, but do not blindly add detail.

Treat this as prompt-shaping guidance, not a closed schema. Use only the lines that help, and add a short extra labeled line when it materially improves clarity.

### Specificity policy

Use the user's prompt specificity to decide how much augmentation is appropriate:

- If the prompt is already specific and detailed, preserve that specificity and only normalize/structure it.
- If the prompt is generic, you may add tasteful augmentation when it will materially improve the result.

Allowed augmentations:
- composition or framing hints
- polish level or intended-use hints
- practical layout guidance
- reasonable scene concreteness that supports the stated request

Not allowed augmentations:
- extra characters or objects that are not implied by the request
- brand names, slogans, palettes, or narrative beats that are not implied
- arbitrary side-specific placement unless the surrounding layout supports it

## Use-case taxonomy (exact slugs)

Classify each request into one of these buckets and keep the slug consistent across prompts and references.

Generate:
- photorealistic-natural — candid/editorial lifestyle scenes with real texture and natural lighting.
- product-mockup — product/packaging shots, catalog imagery, merch concepts.
- ui-mockup — app/web interface mockups and wireframes; specify the desired fidelity.
- infographic-diagram — diagrams/infographics with structured layout and text.
- scientific-educational — classroom explainers, scientific diagrams, and learning visuals with required labels and accuracy constraints.
- ads-marketing — campaign concepts and ad creatives with audience, brand position, scene, and exact tagline/copy.
- productivity-visual — slide, chart, workflow, and data-heavy business visuals.
- logo-brand — logo/mark exploration, vector-friendly.
- illustration-story — comics, children’s book art, narrative scenes.
- stylized-concept — style-driven concept art, 3D/stylized renders.
- historical-scene — period-accurate/world-knowledge scenes.

Edit:
- text-localization — translate/replace in-image text, preserve layout.
- identity-preserve — try-on, person-in-scene; lock face/body/pose.
- precise-object-edit — remove/replace a specific element (including interior swaps).
- lighting-weather — time-of-day/season/atmosphere changes only.
- background-extraction — transparent background / clean cutout. Request and verify actual transparency.
- style-transfer — apply reference style while changing subject/scene.
- compositing — multi-image insert/merge with matched lighting/perspective.
- sketch-to-render — drawing/line art to photoreal render.

## Shared prompt schema

Use the following labeled spec as prompt scaffolding for any image provider:

```text
Use case: <taxonomy slug>
Asset type: <where the asset will be used>
Primary request: <user's main prompt>
Input images: <Image 1: role; Image 2: role> (optional)
Scene/backdrop: <environment>
Subject: <main subject>
Style/medium: <photo/illustration/3D/etc>
Composition/framing: <wide/close/top-down; placement>
Lighting/mood: <lighting + mood>
Color palette: <palette notes>
Materials/textures: <surface details>
Text (verbatim): "<exact text>"
Constraints: <must keep/must avoid>
Avoid: <negative constraints>
```

Notes:
- `Asset type` and `Input images` describe the brief and each image input.
- `Scene/backdrop` describes the visual setting. Use the provider’s separate background control for output transparency when supported.
- Check the chosen provider for execution controls such as quality, masks, output format, and resolution.

Augmentation rules:
- Keep it short.
- Add only the details needed to improve the prompt materially.
- For edits, explicitly list invariants (`change only X; keep Y unchanged`).
- If any critical detail is missing and blocks success, ask a question; otherwise proceed.

## Examples

### Generation example (hero image)
```text
Use case: product-mockup
Asset type: landing page hero
Primary request: a minimal hero image of a ceramic coffee mug
Style/medium: clean product photography
Composition/framing: wide composition with usable negative space for page copy if needed
Lighting/mood: soft studio lighting
Constraints: no logos, no text, no watermark
```

### Edit example (invariants)
```text
Use case: precise-object-edit
Asset type: product photo background replacement
Primary request: replace only the background with a warm sunset gradient
Constraints: change only the background; keep the product and its edges unchanged; no text; no watermark
```

## Prompting best practices
- Structure prompt as scene/backdrop -> subject -> details -> constraints.
- Include intended use (ad, UI mock, infographic) to set the mode and polish level.
- Use camera/composition language for photorealism.
- Only use SVG/vector stand-ins when the user explicitly asked for vector output or a non-image placeholder.
- Quote exact text and specify typography + placement.
- For tricky words, spell them letter-by-letter and require verbatim rendering.
- For multi-image inputs, reference images by index and describe how they should be used.
- For edits, repeat invariants every iteration to reduce drift.
- Iterate with single-change follow-ups.
- If the prompt is generic, add only the extra detail that will materially help.
- If the prompt is already detailed, normalize it instead of expanding it.

More principles shared by all providers: `references/prompting.md`.
Copy/paste specs shared by all providers: `references/sample-prompts.md`.

## Guidance by asset type
Asset-type templates (website assets, game assets, wireframes, logo) are consolidated in `references/sample-prompts.md`.

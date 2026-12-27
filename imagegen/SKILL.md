---
name: "imagegen"
description: "Generate or edit raster images when the task benefits from AI-created bitmap visuals such as photos, illustrations, textures, sprites, mockups, or transparent-background cutouts. Use when the user wants to create a brand-new image, transform an existing image, or derive visual variants from references, and the output should be a bitmap asset rather than repo-native code or vector. Do not use when the task is better handled by editing existing SVG/vector/code-native assets, extending an established icon or logo system, or building the visual directly in HTML/CSS/canvas."
---

# Image Generation Skill

For every reply, use the user's requested reply language or their current [conversation language](../skills/designx/SKILL.md#conversation-language). Carry it into provider setup and Aixio handoffs, including consent prompts, cost estimates and error explanations. Follow the language requested for visible image text and preserve any exact wording the user supplies.

Generates or edits images for the current project (for example website assets, game assets, UI mockups, product mockups, wireframes, logo design, photorealistic images, or infographics).

For new DesignX designs, complete [catalog search and template selection](../skills/designx/SKILL.md#retrieve-a-template-before-generating) before rendering. Retrieve an exact template directly if the user already selected it. After a catalog search, [generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief) only if the user expressly chose the original-design route. Exclude rejected materials from original generation inputs.

When the user also asks to add the generated result to a DesignX library, pass it to [classify-design-figure](../classify-design-figure/SKILL.md#archive-and-maintain) for local archiving and operation logging.

## Adapt to the current host

This workflow can be read as ordinary Markdown by GPT, DeepSeek, Claude, Gemini, Kimi or another model. Check which file, vision, execution and image tools the host provides. The conversation model and the image renderer can be different. A model name, a chat API or the ability to inspect images alone does not establish image generation support.

- Check [provider selection](#choose-the-image-provider) before using a native tool, framework function or MCP renderer. Follow its actual argument schema and attachment format. If local file access is unavailable, use supplied attachments or host file handles.
- Hosts that can run commands can use [the image adapters](references/providers.md). Run from the DesignX root with Python 3.11+ or use an absolute script path. Replace `python` with the selected interpreter, such as `.\.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS and Linux. Use argument arrays for paths with spaces and a UTF-8 prompt file for long or multiline text.
- If no renderer is available after the fallback decision, deliver a ready-to-use prompt, the exact visible text, output dimensions, input roles and edit constraints. Identify any missing files or capabilities. Describe this as a prompt awaiting rendering. Claim a finished image or a visual check only when the relevant operation actually succeeded.

## Choose the image provider

1. Honor the user's provider, exact model and privacy constraints. For explicit Aixio use, open [aixio-fallback](../aixio-fallback/SKILL.md). For other pinned providers, stay with the selected provider. A request for a prompt alone needs no renderer.
2. For an open choice, check whether a permitted non-Aixio host tool supports this task, including the named model, references and edit controls. With commands, inspect `python -X utf8 imagegen/scripts/image_api.py status` and use the [routing helper](../aixio-fallback/SKILL.md#decide-whether-to-offer-aixio). For example, run `python -B aixio-fallback/scripts/fallback.py route edit --host missing` if no host tool can edit the image. Configuration alone cannot prove service availability.
3. Honor a capable [configured API](references/providers.md) with `prefer_api: true`, then a capable host tool, then the other supported configured API. If a route is unavailable before submission, reassess the remaining options. Pass `--api-unavailable` for an unusable adapter. Never switch on a policy refusal or an uncertain submission. Reconcile outstanding jobs before retrying.
4. When no permitted route can perform the operation, follow [aixio-fallback](../aixio-fallback/SKILL.md) before returning a prompt. Use `designx_skill` with name `aixio-fallback` on read-only hosts. Offer setup once for `offer_aixio`, check an existing opt-in for `check_aixio` and skip the offer for `brief_only`. Without command access, apply the same order using known tools and explicit preferences. Respect a decline and local-only requests.

## Workflow

1. For a new image, identify the purpose, size or aspect ratio, exact text, and each reference's role. For an edit, identify the target, the requested change, and what must be preserved. Inputs supplied only for style, composition, mood, or subject reference can guide a new image. Pass them using the selected provider's supported inputs.
2. For recognizable subjects, apply [Named subjects](#named-subjects) before rendering. Adapt the prompt using [prompting guidance](references/prompting.md) and [sample prompts](references/sample-prompts.md) when helpful. Use the chosen image tool or API to produce the raster asset.
3. Inspect supplied references using available vision tools before editing. If inspection is unavailable, work from the user's description and disclose that limitation. Pass original attachments or supported references to the editor. Copy the selected result to the requested destination when the host supports file writes.
4. For multiple distinct assets, use distinct prompts. Generate each through the chosen route, or submit them as separate jobs when that API supports batch generation.
5. For transparent output, request alpha through the selected tool's documented control. Preserve alpha for edits unless the user asks to change it. Verify actual transparency in the delivered pixels. If the provider lacks native alpha, use local background removal when it meets the brief and verify the cutout. Read the provider reference for supported controls.
6. Inspect each result for the brief's composition, text, and edit constraints. Iterate with targeted changes. Use the user's destination when specified, save project assets in the project, and render preview-only results inline when supported. Use a new versioned filename for edits unless the user requests replacement. Report the provider or tool and the saved path for project assets.
7. For the whole delivery, give the estimated Aixio splitting time above the [three numbered choices for layer splitting](../skills/designx/SKILL.md#offer-design-vectorization-after-delivery) once in the user's conversation language. Use the localized option 1 wording without pricing. Follow the linked workflow for manual upload links, including showing both links when neither can be verified. Treat no reply as a decline. For option 1 or a direct conversion request, [repeat the estimate before work and show timed stage updates](../skills/designx/SKILL.md#show-progress-for-direct-aixio-layer-splitting) for the approved batch.

## Named subjects

When the brief calls for a specific building, landmark, object, product model, person or fictional character to appear, **use its name and describe what makes it recognizable**. Resolve the intended location, edition, era or story arc from context. Keep the name in the subject description even if the template uses a generic role. Print it in the artwork only when the brief calls for a label or other visible copy.

- **Describe directly** when the appearance is clear. Pair the precise name with a few distinctive visible features. For example, “Naruto Uzumaki in Part I, with spiky blond hair, three whisker marks on each cheek, a Leaf forehead protector and an orange jacket with dark blue shoulders.” Preserve any changes the user requested.
- **Look up the appearance** when details are uncertain, a specific version matters or the user requests research. Follow [brief research](../classify-design-figure/SKILL.md#research-the-brief) and respect browsing limits. Inspect relevant images, then describe the features you verified. Use an actual reference image when authorized and supported, specifying its role and what to preserve. If no image was passed, describe the subject in words without claiming an attachment.
- **Keep identities consistent.** In group scenes, pair each name with its own features, action and position. Repeat those features in each relevant standalone prompt across slides or images. Change them when the story or brief changes the version. Check the rendered subjects against those details and any verified references.

If a name could identify different subjects and context cannot resolve a material difference, ask one focused question. See [examples by subject](references/prompting.md#named-subject-examples).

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
Subject: <main subject, including name, version and distinctive visible features when applicable>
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
- For a finished priced menu, verify the amount and currency for each item and size before rendering. Keep confirmed entries and ask only for missing prices. Reserve placeholders for explicitly approved mockups. Leave prices off when the user requests an unpriced menu.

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

---
name: rewrite-reverse-image-prompt
description: Turn reference images into standalone T2I prompts with substantially rewritten copy and tasteful visual refinement. Preserve meaning and recognizable art direction while improving layout, typography, color harmony, and rendering. Change numerical content to plausible alternatives and replace source identities and logos with consistent fictional ones. For Chinese templates without a requested language, choose English or Chinese with equal probability. Output one independent prompt per image or page; honor explicit requests for faithful visual reconstruction.
---

# Rewrite Reverse Image Prompt

For every reply, use the user's requested reply language or their current [conversation language](../skills/designx/SKILL.md#conversation-language). This includes delivery notes and limitations. The display-language and prompt-language rules below apply only to the deliverables.

Create a standalone T2I specification that preserves what each image communicates, substantially rewrites its visible messages, and improves its visual execution. Default to moderate, purposeful refinement within the source's recognizable art direction.

When called during archival, return the prepared prompt to the calling workflow. If a standalone prompt-writing request also includes archiving, pass the finished template to [classify-design-figure](../classify-design-figure/SKILL.md#archive-and-maintain) for local archiving and operation logging.

## Host capabilities

Follow [the host capability rules](../skills/designx/SKILL.md#host-capabilities). Use native vision or a host-provided vision tool to inspect the images. A text-only model can draft from a supplied description or verified visual report. Identify that scope and avoid claiming to have seen pixels or verified fonts, colors or text. If essential visual details are missing, request them or a suitable vision tool. A prompt deliverable requires no image-generation service.

When local commands are available, use the checkout's Python interpreter from this Skill directory. Pass arguments separately and read UTF-8 JSON. For example, `python scripts/inspect_images.py --compact "INPUT_IMAGE"` uses Pillow to measure the display-oriented raster.

## Required invariants

Preserve all of the following unless the user explicitly changes them:

- subject, industry, topic, audience, communication goal, and narrative role;
- qualitative meaning, claims, relationships, workflow order, categories, units, ranking, trend direction, and chart logic; replace content-bearing numerical values and dates with different plausible values while retaining these relationships;
- canvas dimensions and aspect ratio, subject category and depicted event, icon meaning, semantic reading order, and information roles;
- recognizable art direction: the main visual anchors, dominant color family, characteristic motifs, and overall mood. Exact spacing, type sizes, color values, lighting, and decorative density are adjustable under the visual-refinement rules below.

Change all visible prose and labels:

- headline, subtitle, eyebrow, section title, body copy, captions, annotations, callouts, button labels, table headers, legend labels, chart labels, footnotes, footer copy, and navigation text;
- wording must be substantially different, not a one-word synonym swap;
- branded, identity-bearing, or unexplained Latin abbreviations such as `MT` must change and must not survive verbatim;
- meaning, certainty, tone, tense, and scope must remain equivalent;
- use the original text footprint as a starting point, then adjust line breaks and local spacing for legibility without dropping meaning or changing information priority.

Change content-bearing numbers to new plausible values. Keep their original notation and units when useful: `28 ms` may become `31 ms`, `58%` may become `61%`, and `Q2 2024` may become another plausible quarter and year. Preserve scale, sign, relative ordering, trend direction, comparison logic, and chart-to-label mapping. Update chart geometry to match the new values. Structural numbering such as ordered steps or table row indices may remain when changing it would damage navigation or sequence meaning.

## Visual refinement

Use **moderate refinement by default**; a separate request to beautify is not required. Improve the source where there is a concrete benefit to readability, balance, or finish. If it is already well resolved, make only useful refinements rather than forcing visible change.

- **Layout and hierarchy:** improve alignment, margins, whitespace, grouping, focal emphasis, and text/image separation. Adjust local positions and proportions while retaining the main visual anchors and semantic reading order.
- **Typography:** improve font pairing, weight contrast, tracking, line spacing, and wrapping for the selected display language. Give complete copy room to breathe instead of squeezing it into an unsuitable source text box.
- **Color and contrast:** harmonize shades, tune brightness and saturation, and strengthen text/background contrast within the dominant color family. Preserve semantic color meanings.
- **Rendering and materials:** refine cutout edges, lighting consistency, shadow softness, depth, texture, and material highlights while retaining the source's medium and subject.
- **Decoration:** rebalance, simplify, or remove redundant flourishes; add restrained non-semantic detail only when it fits the existing visual vocabulary. Preserve distinctive motifs that carry the concept.

Choose a small set of improvements that solve visible problems. Beautification is not a reason to add clutter, generic effects, unrelated objects, new branding, or unsupported claims. Do not delete meaningful content, obscure labels, alter chart scales to look more dramatic, or switch the scene or design genre.

Honor explicit visual requests:
- **Faithful reconstruction / no beautification:** preserve layout, palette, typography treatment, lighting, and decoration as closely as the rewritten text permits; make only changes needed for readable replacements.
- **Stronger redesign or a requested style:** follow the user's direction for visual scope while retaining semantic constraints unless the user also requests content changes.

The visual mode does not change the copy, number, identity, or language rules. For related pages, apply consistent typography, color, and rendering choices while retaining each page's role.

Describe the finished design concretely in each prompt: final regions, spacing, type hierarchy, palette, light, and materials. Do not leave the generator only instructions such as "make it prettier," "upgrade the reference," or "keep everything unchanged but improve the layout."

## Language coin flip for Chinese templates

Detect a Chinese template when Chinese is the dominant language of meaningful visible copy. If the user explicitly requests an output language, obey it and skip random selection. Otherwise:

1. Run `python scripts/choose_language.py` once for the entire logical template or deck, or use one unbiased random bit supplied by the host. Map 0 to `chinese` and 1 to `english`. If neither is available, ask for the user's language choice. Save the decision with the deck for retries.
2. If the result is `english`, rewrite and translate every page's visible copy into natural English while preserving meaning.
3. If the result is `chinese`, rewrite every page in substantially different Chinese.
4. Apply the one result consistently to every page. Never flip separately per page or text block.
5. State the selected display language in the short delivery note.

The two results must each have exactly 50% selection probability. Do not choose based on subjective preference. A single unrelated Chinese image counts as one logical template and receives one flip.

When English is selected, translation alone is insufficient: the English must be an original, meaning-equivalent rewrite rather than a literal line-by-line rendering. Keep proper numerical meaning and comparable visual hierarchy; reflow the text when the selected language needs different proportions.

## Abbreviation handling

Do not expand common abbreviations merely for the sake of rewriting. Handle them by role:

- Branded, corporate, product, platform, organization, or ambiguous uppercase abbreviation → the corresponding newly invented fictional name, or a new short form derived from it when space is tight.
- Persona or alias abbreviation → the corresponding new fictional alias.
- Standard conceptual acronym such as `KPI` → may remain unchanged when it is the clearest compact expression.
- Unit, currency, date, or quarter abbreviation such as `ms`, `USD`, or `Q2` → may remain in the same abbreviated format; change the associated numeric value instead.
- Contact or domain abbreviation → the corresponding fictional contact placeholder described below.

Treat an unexplained short uppercase token such as `MT` as an identity. Its replacement must differ from all source identity tokens and must not introduce a known real identity. Use the full fictional name if a short form would collide. Do not alter formulas, scientific symbols, or established technical acronyms when doing so would reduce clarity or change meaning.

## Fictional names and contacts

Choose names freely without asking the user to supply them. Invent a fresh name for each company, brand, organization, named product/platform, person, speaker, customer, or case-study alias. The names must be fictional, must not name real entities, and must differ from every name visible in the source images. Do not use a fixed replacement brand or the repository/project name.

- Create new word or character combinations that suit the selected display language, role, and approximate text footprint. Do not choose names from real brands, organizations, products, or people.
- Do not retain a source name through translation, transliteration, changed casing, punctuation, or a one-character variation. Compare the new name and any short form against all source names, including names in embedded images.
- Keep one internal source-to-fictional-name mapping for the whole logical template or deck. Repeated references use the same replacement; distinct entities retain distinct names and roles.
- Use the same chosen spelling in copy, logos, initials, captions, and contact placeholders. Do not rename an entity independently on each page.
- Leave ordinary generic nouns such as `customer`, `team`, `organization`, `user`, and `market` generic.

For name collision checks and detailed replacements, follow [references/rewrite-contract.md](references/rewrite-contract.md#identity-normalization).

Replace visible websites, URLs, domains, email addresses, phone numbers, social handles, and physical addresses with `https://<fictional-name-slug>.invalid`, substituting a lowercase ASCII slug derived from the chosen fictional identity. A combined footer becomes `<fictional name> | https://<fictional-name-slug>.invalid`. These are authoring patterns: fill them with the actual chosen fictional name and slug in every final prompt. Never leave angle-bracket placeholders unresolved. If there is no named identity, invent a contact slug without adding an unnecessary visible brand.

Rewrite contact sentences so the placeholder URL reads naturally. Do not use working contact details or invent phone numbers, physical addresses, or social handles that might belong to real people.

## QR code treatment

Treat QR codes as visual design elements by default. When a source contains one, retain its compositional region, comparable size, background, and clear padding, with local refinements allowed by the visual mode. Instruct the image model to draw an arbitrary QR-style matrix with recognizable finder squares. Generate the pattern directly; do not omit it, leave an empty box, or substitute a written placeholder label. If no QR code exists, do not add one unless requested.

No scan functionality, encoded content, or destination is required. Do not decode the source code, assign a real or `.invalid` URL to the generated pattern, crop and paste the original pixels, or require a separate QR-generation or overlay step. The fictional-contact rules apply to human-readable contact text, not to this decorative pattern. Rewrite any adjacent caption by its communication role without claiming the generated code has been verified to work.

An explicit user request for a scannable code or exact QR preservation overrides this default; honor that requirement separately and verify functionality before claiming it. A general request for faithful visual reconstruction alone does not require a functional or pixel-identical QR code.

## Logo replacement

Inspect the complete image for logos, including small corner marks, header lockups, footer logos, seals, sponsor marks, product marks, signage, packaging, device screens, clothing, and images embedded inside a poster or slide.

When a logo exists, replace it reasonably according to its role:

- Primary wordmark or brand lockup → the corresponding fictional name in an original clean wordmark treatment.
- Small icon-only logo → an original simple geometric symbol for the corresponding fictional identity, with a strong silhouette.
- Badge, seal, partner, or sponsor logo → an original badge or compact mark for the corresponding fictional identity that serves the same visual function.
- Repeated instances of one source logo → use the same replacement mark consistently throughout that image or coherent template.

Keep the logo in its corresponding compositional region with comparable visual weight. Refine its size, spacing, alignment, and contrast as part of the surrounding layout; in faithful mode, preserve the approximate original slot. Adapt the replacement mark's color for legibility within the selected palette. Do not copy distinctive old-logo geometry, mascot, monogram, trademark shape, or proprietary emblem.

If the source contains no logo, do not add one merely to brand the output. If removing a dense or intricate mark leaves more faithful balance than inserting a new one, use a compact wordmark of the chosen fictional name rather than inventing a complex symbol.

## Standalone rule

Every final prompt must remain executable after its source image is deleted. Do not write `like the reference`, `same as Image 1`, `keep the original`, `same as the previous page`, or any equivalent unresolved visual pointer in any language.

For multiple images, output one complete prompt per image in source order. Repeat all relevant shared palette, typography, layout, and rendering rules inside every prompt. Never require a master prompt, previous prompt, or shared block.

## Workflow

### 1. Inspect every source

When the input is an archived DesignX template, read `metadata.json` and inspect its `reference_assets` under the template's `assets/` directory in the listed order.

Inspect the pixels at the highest useful resolution. Do not rely only on filenames, OCR, metadata, or the user's summary.

**For multi-page presentations, read every page before rewriting any page.** This applies to PPT/PPTX files, PDF decks, and ordered slide images. Confirm the total page count and source order, render document pages when needed, and visually inspect every page with its text, charts, captions, and footnotes legible. A cover, selected sample pages, text extraction alone, or unreadable contact-sheet thumbnails do not satisfy this requirement.

Keep an internal coverage record for every page: inspection status, narrative role, main messages, entities, recurring data, and visual structure. Complete this record for the entire deck before drafting any rewritten copy or page prompt. If a page is missing or unreadable, resolve its input or rendering issue first; identify any unresolved page precisely and do not silently skip it or begin rewriting the rest as though the full deck had been read.

After inspecting all pages, establish the deck's narrative, one display language under the language rule, consistent identity replacements, replacements for recurring facts and values, and shared visual choices. Preserve distinct page roles and intentional layout variations. Repeated facts must retain consistent replacements across pages, including matching chart geometry. Parallel inspection is allowed, but consolidate all page findings and these shared decisions before any agent starts page rewriting.

For local raster files, run `scripts/inspect_images.py` when exact dimensions, aspect ratios, or palette estimates improve reconstruction. Confirm all semantic roles visually.

For every image, inventory four layers:

1. **Meaning:** topic, thesis, claims, facts, numbers, entities, and relationships.
2. **Copy:** every distinct visible text span and its hierarchy, tone, footprint, and language.
3. **Composition:** canvas, regions, anchors, scale, alignment, camera, reading order, and whitespace.
4. **Visual system:** color roles, type traits, iconography, charts, shapes, light, material, texture, and finish.

Identify the visual anchors to retain and any concrete weaknesses to address. Select refinements under the chosen visual mode before drafting; use the measured geometry and palette as evidence, not immutable specifications. For example, weak text contrast or crowded spacing warrants adjustment, while an intentional asymmetry need not be corrected.

### 2. Build an internal rewrite ledger

Before writing the T2I prompt, make an internal row for every visible text span:

```text
role | original meaning | original numbers | replacement numbers | identity abbreviations | standard abbreviations | logo slot and replacement | rewritten copy | footprint target | source-to-fictional identity/contact mapping
```

Do not expose the ledger unless the user asks. Use it to prevent omissions and semantic drift.

For a deck, build one ledger covering all inspected pages before rewriting the first page, and use the shared decisions from Step 1 throughout the subsequent page-by-page rewrite.

Read [references/rewrite-contract.md](references/rewrite-contract.md) before rewriting or validating text.

### 3. Rewrite by role

Use the explicit language request or the Chinese-template coin-flip result. For non-Chinese sources without an explicit language request, rewrite in the source language. Preserve the communication function:

- headline remains a headline and keeps the same core proposition;
- subtitle preserves its supporting angle;
- body copy preserves all material facts and causal relationships;
- labels remain unambiguous for their corresponding icon, bar, node, row, or column;
- CTA preserves the intended action;
- footnotes preserve qualification and source meaning, except identity/contact normalization.

Use a similar line count as a starting point. Within the same display language, a ±20% word/character count is a useful footprint target, not a reason to sacrifice meaning or readability. Across languages, judge visual fit rather than comparing raw counts. Rework syntax, clause order, verbs, and nouns; then tune wrapping, type scale, and local layout under the chosen visual mode. Never remove qualifications or shrink body copy into illegible fine print just to fit.

### 4. Write one complete prompt per image

Use production English for prompt instructions unless the target model or user requests another language. Keep rewritten visible copy in its required display language.

Use only applicable fields:

```text
Use case: <artifact category>
Asset type: <deliverable, exact dimensions, aspect ratio>
Primary request: <complete objective preserving topic and meaning, with the selected visual-refinement scope>
Scene/backdrop: <environment or background>
Subject/content: <same subjects, facts, data, and relationships>
Style/medium: <rendering language>
Composition/framing: <final regions, retained visual anchors, scale, camera, alignment, and whitespace after any refinement>
Lighting/mood: <source, direction, softness, atmosphere>
Color palette: <final hex values mapped to roles, with harmonious shades and readable contrast>
Typography: <final font classes, hierarchy, weight, size, alignment, line spacing, and wrapping suited to the display language>
Materials/textures: <surface and finish>
Graphics/data: <preserve icon meanings, chart and diagram logic, units, trends, and ranking; refine styling and decoration where appropriate; use newly chosen plausible values and matching geometry>
Brand/logo treatment: <for every visible logo, specify an original wordmark or symbol for its chosen fictional identity plus its position, size, orientation, color, and contrast; omit when no logo exists>
QR treatment: <when present, specify the position, size, background, and padding of a model-generated QR-style pattern; arbitrary matrix, no encoded destination or scan requirement by default>
Rewritten text (verbatim):
  "<every rewritten text span in reading order>"
Identity/contact replacements: <list the actual fictional names, permitted new short forms, and .invalid contact URLs used on this page; repeat relevant choices consistently across pages>
Constraints: preserve topic, qualitative meaning, units, scale, trends, ranking, semantic reading order, and the visual anchors specified above; follow the selected visual mode and final layout; change content-bearing numbers; replace identity abbreviations such as MT with the chosen fictional name or its distinct new short form; common abbreviations may remain compact; render rewritten text once and verbatim; add no text.
Avoid: original phrasing, original identity abbreviations such as MT, original or real-world names, near-copy names, original brand marks, working or original contact details, implausible values, reversed trends, inconsistent chart geometry, omitted labels, extra text, illegible characters, overcrowding, decorative effects that impair readability, unrelated visual motifs, watermark.
```

Name sections `Prompt 01 — <filename or page role>`, `Prompt 02 — ...`, and so on. Each prompt must contain its own complete rewritten copy and Avoid block.

### 5. Validate meaning, rewriting, and visual quality

Run all three audits before delivery.

For multi-page input, first verify that every page was inspected before any rewriting began, the coverage record matches the full source page count and order, and the output contains one standalone prompt for every page. Check recurring facts, identity replacements, and shared visual choices across the completed set.

**Meaning audit**

- Same theme, thesis, qualitative claims, qualifiers, units, entities' roles, scale, ranking, trend direction, and relationships.
- Numerical values and dates are different but plausible; charts and comparisons agree with them.
- No new kind of claim, benefit, warning, metric, or action.
- Fictional identity/contact substitution preserves each entity’s role and relationships; distinct entities are not merged.

**Rewrite audit**

- Every visible text span is represented.
- Every prose span is substantially rephrased.
- No original company, brand, URL, email, telephone, address, handle, logo, or persona alias remains.
- Every visible logo slot is either replaced by a consistent original mark for its corresponding fictional identity or intentionally omitted when insertion would harm fidelity; no source-logo geometry remains.
- Every invented name differs from all source names and avoids known real entities; the same source identity maps consistently to one new name throughout the deck.
- No original brand, identity abbreviation, or unexplained short name such as `MT` remains. Standard acronyms and unit/date abbreviations may remain.
- A Chinese source uses the single language result chosen for the whole logical template, with no accidental bilingual mixture.
- Rewritten copy retains its information role and fits the final layout legibly; any reflow respects the selected visual mode.
- Every page prompt is independent of the source and other prompts.
- Every source QR code remains represented as a model-generated visual pattern, without an empty placeholder, assigned URL, scan requirement, or original-image overlay unless the user explicitly requests a different QR treatment.

**Visual-quality audit**

- Refinements have a clear purpose and preserve the required art direction, subject, semantic relationships, and key motifs, unless the user explicitly requests a different visual direction.
- Text is legible, hierarchy is clear, spacing is balanced, and decorations do not compete with the message.
- Local layout changes preserve complete content and meaningful reading order; no text/object collisions or disconnected labels are specified.
- Final positions, color roles, type hierarchy, lighting, and materials are explicit, with no instruction to preserve a property exactly while also changing it.
- Faithful mode respects its tighter visual scope; related pages use a consistent treatment.

## Output

Deliver:

1. one short statement of how many prompts were created and, for a Chinese template, which language the 50/50 selection produced; briefly name the main visual refinements when applied;
2. one numbered, standalone T2I prompt per image/page in source order;
3. a concise limitation only if T2I text rendering, exact logos, identity, or numerical graphics materially threaten fidelity.

Do not output only a shared master prompt. Do not include original-to-rewrite comparison tables unless requested.

## Fidelity boundaries

- For text-heavy graphics, specify every rewritten string verbatim, but disclose that T2I may misspell or reflow it. Recommend a separate text-overlay pass when exact typesetting matters.
- For charts, replace content-bearing values while preserving units, scale, ordering, trend, and label mapping; redraw geometry consistently. Do not claim T2I guarantees numerical accuracy.
- For photography or illustration, keep the same depicted event and subject category; do not replace the scene merely to accommodate new copy.
- For branded visuals, retain the logo's compositional role and comparable visual weight, refining its placement within the selected visual mode. Use an original context-appropriate wordmark or simple mark for the chosen fictional name rather than imitating the old logo.

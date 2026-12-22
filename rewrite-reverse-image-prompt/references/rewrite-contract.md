# Meaning-preserving visual copy rewrite contract

Use this reference for meaning-preserving copy rewriting, visual refinement, and the final audit. Apply the visual mode defined in [SKILL.md](../SKILL.md#visual-refinement).

This contract applies only to one-off rewritten prompts. For a reusable DesignX template, follow [the template authoring workflow](../SKILL.md) instead.

## Contents

- [Priority order](#priority-order)
- [Protected and rewritten elements](#protected-and-rewritten-elements)
- [Rewrite quality](#rewrite-quality)
- [Identity normalization](#identity-normalization)
- [Logo replacement](#logo-replacement)
- [Abbreviation rewrite](#abbreviation-rewrite)
- [Chinese-template language selection](#chinese-template-language-selection)
- [Layout-aware rewriting](#layout-aware-rewriting)
- [Validation examples](#validation-examples)
- [Failure conditions](#failure-conditions)

## Priority order

Resolve conflicts in this order:

1. Preserve factual and semantic truth.
2. Replace content-bearing numbers and dates while preserving units, scale, categories, ordering, trends, and relationships.
3. Apply fictional identity/contact replacements, keeping names distinct from real entities and all source names.
4. Replace identity abbreviations and rewrite every remaining prose span substantially; common technical abbreviations may remain.
5. Apply the single 50/50 language decision to an entire Chinese template.
6. Preserve information roles and the visual anchors required by the selected mode, then improve legibility, balance, and finish. Treat approximate text footprint as a guide rather than a fixed box.

Never shorten away a material claim merely to fit. Rewrite it compactly or give it more room through permitted local layout adjustments.

## Protected and rewritten elements

### Protect

- unit and currency meaning, approximate scale, and sign; exact content-bearing values are intentionally replaceable;
- chart-to-label mappings, workflow order, rankings, trend direction, comparisons, and causal claims;
- negation, modality, confidence, scope, audience, and call-to-action intent;
- topic and depicted subject matter;
- standard technical terms that have no safe semantic substitute.

### Rewrite

- all headlines, subtitles, sentences, descriptions, captions, labels, CTA wording, navigation text, and footer prose;
- sentence structure, verb choice, noun phrasing, clause order, and rhetorical framing;
- branded and identifying text according to the normalization table.

Choose different plausible values for metrics, percentages, dates, prices, quantities, and durations. Preserve their units and structural relationship, then update chart geometry and surrounding statements to agree. Ordered step numbers and navigation indices may remain when they express structure rather than content. Punctuation, standard acronyms, and short functional words may remain when useful.

## Rewrite quality

A rewrite must meet all four tests:

- **Equivalent:** a careful reader draws the same conclusion.
- **Substantial:** it is not a near-copy with two synonyms replaced.
- **Complete:** no meaningful qualifier or relationship disappears.
- **Layout-aware:** it retains its information role and fits legibly in the final layout; line breaks and local proportions may change under the selected visual mode.

Good transformations include changing syntax, voice, clause order, and framing while retaining facts.

Example:

```text
Original meaning: Financial organizations face hundreds of high-risk events monthly but often lack real-time detection.
Rewrite: Each month brings financial firms hundreds of elevated-risk incidents, while live detection remains unavailable to many.
```

Do not improve, soften, intensify, fact-check, or editorialize the source claim unless the user separately asks. This restriction concerns meaning; it does not prevent improving visual presentation.

## Identity normalization

Invent names freely; no fixed replacement name is required. Names must be fictional and different from every name in the source. Use one internal mapping across the whole logical template, retaining distinct entities and consistent repeated references.

| Detected item | Replacement |
|---|---|
| Company, brand, organization, named product/platform | A freshly coined fictional name appropriate to its role and display language |
| Persona, speaker, customer, or case alias | A freshly coined fictional personal alias, distinct from brand names and source aliases |
| Website, URL, domain | `https://<fictional-name-slug>.invalid` |
| Email, phone, social handle, address, contact line | The same fictional placeholder URL, with surrounding copy adjusted naturally |
| Combined brand/contact footer | The chosen fictional name followed by its fictional placeholder URL |
| Original logo | An original wordmark or simple symbol for the corresponding fictional identity |
| QR code | A model-generated QR-style visual pattern under [QR code treatment](../SKILL.md#qr-code-treatment); no encoded URL or scan requirement by default |

The URL pattern applies to human-readable contact text, not decorative QR patterns. It is an instruction, not literal output: replace the bracketed slug with a lowercase ASCII slug derived from the fictional name. Fill in every name and URL in the final prompts. Do not use an existing brand, the repository name, or a real contact destination as a default replacement.

### Name collision checks

- Coin new word or character combinations instead of selecting real names. Reject candidates that name known real companies, brands, organizations, products, or people.
- Compare candidates and short forms with the full source-name inventory. A source name with only case, punctuation, a single character, translation, or transliteration changed does not qualify.
- When web lookup is available, check each candidate with an exact-name search and reject it if results identify a real entity using that name. Choose another invented name when a collision is found. Absence of search results is not proof of worldwide uniqueness; never claim that it is. If lookup is unavailable, use newly coined names and do not claim external verification.
- Reuse one replacement for repeated instances of the same entity, including its full name, initials, logo, and contact line. Keep unrelated entities distinct.

Do not preserve a source name inside headings, body copy, charts, citations, watermarks, mockups, or image-within-image regions. Replace named factual subjects with fictional counterparts that preserve their role and relationships, without presenting the rewritten case as a verified account of real entities. Keep ordinary generic nouns unchanged as categories.

## Logo replacement

Treat a logo as a visual component, not only as text. Inspect corner marks, header/footer lockups, badges, sponsor rows, product labels, packaging, signs, clothing, screens, and embedded images.

Preserve:

- the logo's compositional role, corresponding region, and comparable visual weight;
- legibility and relationship to adjacent brand copy;
- consistent reuse when the same logo appears more than once.

In moderate refinement, tune size, spacing, alignment, and contrast to improve the surrounding layout. In faithful mode, also preserve the approximate bounding box, anchor position, orientation, and color treatment.

Replace:

- wordmarks with an original wordmark spelling the corresponding fictional name;
- icon-only marks with a simple original geometric symbol for the corresponding fictional identity;
- seals, sponsors, or badges with a compact original badge for the corresponding fictional identity serving the same compositional role.

Never trace or describe distinctive source-logo geometry. Do not add a logo to a source that has none. Prefer a simple wordmark over an elaborate invented emblem when the slot is small or ambiguous.

## Abbreviation rewrite

Replace identity-bearing abbreviations, but do not mechanically expand established technical notation.

| Source category | Rewrite rule | Example |
|---|---|---|
| Brand/company/product initials | Use its fictional name or a distinct new short form | `MT` → the chosen fictional brand name |
| Persona initials or short alias | Use its fictional alias | `XM` → the chosen fictional personal alias |
| Generic concept acronym | May remain compact | `KPI` → `KPI` |
| Time/unit abbreviation | Keep format, change value | `28 ms` → `31 ms` |
| Quarter/date abbreviation | Keep format, change date | `Q2 2024` → `Q3 2025` |
| Currency abbreviation | Keep format, change amount | `USD 50` → `USD 65` |
| URL/contact short form | Use a fictional placeholder URL | `abc.co` → `https://<fictional-name-slug>.invalid` with the actual invented slug filled in |

When the abbreviation is ambiguous and uppercase, treat it as a named identity and replace it with its corresponding fictional name or a new short form that passes the same collision checks. Standard technical acronyms, unit notation, currency codes, date notation, formulas, and scientific symbols may remain when semantically appropriate.

## Chinese-template language selection

Treat a related multi-page deck as one logical template. When Chinese dominates its meaningful text and the user has not selected a language, follow the [single language choice](../SKILL.md#language-coin-flip-for-chinese-templates) for the deck.

- `english`: translate and substantially rewrite all pages in English;
- `chinese`: substantially rewrite all pages in Chinese.

Do not flip per page. Do not mix languages except consistent fictional brand spellings and placeholder URLs. Choose persona aliases in the selected display language. The choice must be random with equal probability, not selected according to content quality or convenience.

English output must preserve the source proposition rather than translate mechanically. Adjust sentence structure and phrasing while retaining every fact. Reflow the copy for the selected language while preserving information hierarchy and a comparable visual presence.

## Layout-aware rewriting

Record the original line count, information role, and approximate footprint for each text block as a starting point. Use the selected visual mode to determine how much the final layout can change.

- Headlines: retain emphasis and tone; refine wrapping, font pairing, and spacing for clear hierarchy.
- Body copy: within the same language, use ±20% word/character count as a starting target. For translation, evaluate visual fit rather than raw counts. Keep every meaningful qualification and content group.
- Labels: stay concise; preserve singular/plural and category distinctions.
- Buttons/CTA: use a different verb phrase with the same action and similar length.
- Tables/charts: maintain label uniqueness and value mapping.
- Footers: use the chosen fictional name and its `.invalid` placeholder URL when they contain identity/contact information.

When complete copy is too long, rewrite compactly first, then adjust line breaks, spacing, type scale, or local panel proportions within the selected visual mode. Preserve readable body sizes, semantic reading order, and clear label-to-object associations. Faithful mode permits only the adjustments needed to accommodate the rewritten text; moderate refinement permits purposeful layout improvements.

## Validation examples

### Headline

```text
Source: Proactive investment today builds stronger defenses and reduces future losses.
Valid: Investing early strengthens protection and limits the losses ahead.
Invalid: Better fraud prevention.  # loses time relationship and outcome detail
```

### Metric label

```text
Source: 58% faster case resolution
Valid: cases closed 61% more quickly
Invalid: investigations are 12% slower  # reverses direction and changes concept
```

### Brand and contact

```text
Source: ExampleCo | example.com | +1 555 0100
Valid approach: coin a new brand name, check it against source and real identities, and pair it with a filled-in .invalid URL.
Invalid: ExampleCo Studio | example.com  # near-copy name and original working contact remain
```

### Persona

```text
Source: 小美的增长方案
Valid approach: replace 小美 with a freshly coined Chinese alias and rewrite the phrase as “[new alias]的增长路径”; fill in the actual alias before delivery.
Invalid: 小美的扩张计划  # old alias remains
```

### Visual refinement

A crowded gold-and-ivory information poster can gain clearer type hierarchy, more space between rows, stronger body-text contrast, fewer competing sparkles, and more coherent metallic highlights while retaining its book-and-pen imagery and full message. In faithful mode, restrict visual changes to fitting readable rewritten copy.

Deleting a reminder to create whitespace, changing its meaning to shorten it, replacing the scene with an unrelated design, or adding decorative effects over the body text does not qualify as refinement.

## Failure conditions

Reject and revise when any of these occur:

- any page of a presentation is rewritten before all pages have been read and visually inspected under [the full-deck inspection rule](../SKILL.md#1-inspect-every-source), including when parallel workers start rewriting before all inspection findings and shared decisions are consolidated;
- a missing or unreadable page is silently skipped, or recurring facts receive inconsistent replacements across pages;
- theme, industry, subject, claim type, unit, scale, ranking, trend direction, or workflow changes;
- any prose block is copied unchanged without a technical necessity;
- any original brand or identity abbreviation such as `MT` remains unchanged;
- content-bearing numbers are copied unchanged instead of being replaced;
- replacement values are implausible, reverse the conclusion, break ordering, or disagree with chart geometry;
- rewrite is only superficial synonym replacement;
- original identity, address, contact, URL, or persona alias remains;
- a source logo remains, distinctive source-logo geometry is imitated, repeated replacement marks are inconsistent, or a new logo is added where none existed;
- a replacement uses a known real name, a near-copy of a source name, or an unresolved name/contact placeholder;
- one source identity changes names between pages, or distinct source entities collapse into one identity;
- working contact information, phone numbers, physical addresses, or social handles are invented;
- a source QR code is omitted or left blank, assigned a URL, required to scan, or scheduled for original-pixel overlay instead of model generation without an explicit user request for a different QR treatment;
- copy loses its information role, omits meaning to fit, or becomes illegible in the final layout;
- visual changes exceed the selected mode, obscure semantic relationships, or discard required visual anchors without user direction;
- the prompt contains conflicting instructions to lock and change the same visual property, or requests vague beautification without specifying the final design;
- a prompt refers to the source image, master prompt, or another page;
- a multi-page input produces fewer complete prompts than pages.
- a Chinese multi-page template is flipped per page, mixes target languages, or skips the 50/50 selector without an explicit user override.

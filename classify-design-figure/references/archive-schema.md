# Seven-level array-tree catalog schema

## Candidate JSON

Create one candidate per visual. This complete example reuses the vocabulary from the catalog example below. For a new library, copy its `_meta` into an otherwise empty catalog. The sample template path illustrates the tree after archiving.

```json
{
  "type": "Poster",
  "scenario": "E-commerce & Retail Marketing",
  "purpose": "Product Promotion & Sales",
  "domain": "Consumer Electronics",
  "subject": "Apple iPhone",
  "visual_styles": ["Modern"],
  "color_palettes": ["Blue", "Monochrome"],
  "subtype": "product_poster",
  "domain_path": [],
  "subject_path": [],
  "secondary_purposes": ["Product Feature Introduction"],
  "content_keywords": ["apple_iphone", "product_cutout", "feature_callouts"],
  "content": "An Apple iPhone product poster pairs a device hero with feature callouts.",
  "structure": {
    "forms": ["hero_layout", "stacked_sections"],
    "direction": "top_to_bottom",
    "panels": "single_page",
    "components": ["headline", "device_hero", "feature_callouts"]
  },
  "style": ["photorealistic", "high_contrast"],
  "vocabulary_decisions": [
    {"facet": "type", "term": "Poster", "action": "reuse", "canonical": "Poster"},
    {"facet": "scenario", "term": "E-commerce & Retail Marketing", "action": "reuse", "canonical": "E-commerce & Retail Marketing"},
    {"facet": "purpose", "term": "Product Promotion & Sales", "action": "reuse", "canonical": "Product Promotion & Sales"},
    {"facet": "purpose", "term": "Product Feature Introduction", "action": "reuse", "canonical": "Product Feature Introduction"},
    {"facet": "domain", "term": "Consumer Electronics", "action": "reuse", "canonical": "Consumer Electronics"},
    {"facet": "subject", "term": "Apple iPhone", "action": "reuse", "canonical": "Apple iPhone"},
    {"facet": "visual_style", "term": "Modern", "action": "reuse", "canonical": "Modern"},
    {"facet": "color_palette", "term": "Blue", "action": "reuse", "canonical": "Blue"},
    {"facet": "color_palette", "term": "Monochrome", "action": "reuse", "canonical": "Monochrome"},
    {"facet": "content_keywords", "term": "apple_iphone", "action": "reuse", "canonical": "apple_iphone"},
    {"facet": "content_keywords", "term": "product_cutout", "action": "reuse", "canonical": "product_cutout"},
    {"facet": "content_keywords", "term": "feature_callouts", "action": "reuse", "canonical": "feature_callouts"},
    {"facet": "structure", "term": "hero_layout", "action": "reuse", "canonical": "hero_layout"},
    {"facet": "structure", "term": "stacked_sections", "action": "reuse", "canonical": "stacked_sections"},
    {"facet": "style", "term": "photorealistic", "action": "reuse", "canonical": "photorealistic"},
    {"facet": "style", "term": "high_contrast", "action": "reuse", "canonical": "high_contrast"}
  ]
}
```

Require `type`, `scenario`, `purpose`, `domain`, `subject`, `visual_styles`, `color_palettes`, `content_keywords`, `content`, `structure`, `style`, and complete `vocabulary_decisions`. `visual_styles` contains 1–2 labels; `color_palettes` contains 1–3. Detailed tags use English `snake_case` and must not contain pinyin.

Use `"generation_ready": false` for reference-only templates. An English Skill containing only a placeholder such as `TODO` or `TBD` is automatically marked this way. Supply complete design instructions and verify the template before enabling generation.

For Web/Mobile UI, `subject` is a reusable service or functional category such as `Kafka Consulting Services`, `Customer Feedback Software`, or `Payment Card Issuing Platform`. Do not store the source company, brand, client, or site name in `subject` or `subject_path`; keep it only in `content` as provenance.

Use `domain_path` for broader Domain ancestry and `subject_path` for a broader Subject family. When a refined Subject such as `Apple iPhone — Product Comparison` is used, store `Apple iPhone` in `subject_path`.

For Web UI and Mobile UI records, Subject must name the product, service, workflow, or functional category. Company, client, site, and brand names may remain in `content` as provenance but must not be used as Subject or as a capacity-splitting suffix.

For a Python-rendered chart, also include `rendering_method: "python"` and a validated `python_plot` object containing `chart_type`, `visual_intent`, positive `width` and `height`, and optional aspect/source/library fields. Preserve code and example data through `--code` and `--example-data`.

## Catalog JSON

Use `_meta` as the only reserved root key. Every other root key is a Type. Catalog schema version is `5.0`.

```json
{
  "_meta": {
    "schema_version": "5.0",
    "classifier_skill_path": "../classify-design-figure",
    "hierarchy": [
      {"key": "type", "label": "Type", "label_zh": "设计形式"},
      {"key": "scenario", "label": "Scenario", "label_zh": "使用场景"},
      {"key": "purpose", "label": "Purpose", "label_zh": "传播目的"},
      {"key": "domain", "label": "Domain", "label_zh": "内容领域"},
      {"key": "subject", "label": "Subject", "label_zh": "具体对象或细分主题"},
      {"key": "visual_style", "label": "Visual Style", "label_zh": "视觉风格"},
      {"key": "color_palette", "label": "Color Palette", "label_zh": "主色体系"}
    ],
    "vocabulary": {
      "type": ["Poster"],
      "scenario": ["E-commerce & Retail Marketing"],
      "purpose": ["Product Promotion & Sales", "Product Feature Introduction"],
      "domain": ["Consumer Electronics"],
      "subject": ["Apple iPhone", "Smartphone"],
      "visual_style": ["Modern"],
      "color_palette": ["Blue", "Monochrome"],
      "content_keywords": ["apple_iphone", "product_cutout", "feature_callouts"],
      "structure": ["hero_layout", "stacked_sections"],
      "style": ["photorealistic", "high_contrast"]
    },
    "aliases": {
      "subject": {"苹果手机": "Apple iPhone", "手机": "Smartphone"}
    }
  },
  "Poster": [
    {
      "E-commerce & Retail Marketing": [
        {
          "Product Promotion & Sales": [
            {
              "Consumer Electronics": [
                {
                  "Apple iPhone": [
                    {
                      "Modern": [
                        {"Blue": ["items/poster/tpl-0123456789abcdef0123"]}
                      ]
                    }
                  ]
                }
              ]
            }
          ]
        }
      ]
    }
  ]
}
```

Interpret arrays positionally:

`Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette → Skill paths`

Each non-leaf array element is a single-key object. A Color Palette value is an array containing only relative Template Skill paths. Store each path exactly once. A leaf may contain at most 10 paths; refine Subject before inserting an eleventh path.

Do not add `tree`, `records`, `types`, `scenarios`, `purposes`, `domains`, `subjects`, or `skills` wrapper keys.

## Per-Skill metadata.json

New and migrated metadata uses schema version `1.2`:

```json
{
  "schema_version": "1.2",
  "id": "tpl-0123456789abcdef0123",
  "sha256": "...",
  "sha256_schema": "designx-assets-v1",
  "reference_assets": ["reference.png"],
  "type": "Poster",
  "scenario": "E-commerce & Retail Marketing",
  "purpose": "Product Promotion & Sales",
  "domain": "Consumer Electronics",
  "subject": "Apple iPhone — Product Comparison",
  "subject_path": ["Apple iPhone"],
  "visual_styles": ["Modern"],
  "color_palettes": ["Blue", "Monochrome"],
  "subtype": "product_poster",
  "domain_path": [],
  "secondary_purposes": [],
  "content_keywords": ["apple_iphone", "product_comparison"],
  "content": "An Apple iPhone product-comparison poster.",
  "structure": {"forms": ["hero_layout"], "direction": "top_to_bottom", "panels": "single_page"},
  "style": ["photorealistic", "high_contrast"]
}
```

The first `visual_styles` and `color_palettes` values supply their primary tree levels. Secondary values stay searchable metadata. Store each template's reference images in one `assets/` directory. Keep the original page order in `reference_assets`, with paths relative to `assets/`. Use relative `assets/` links in the template Skill.

`sha256` is the SHA-256 digest of the canonical JSON object containing `schema: "designx-assets-v1"` and `images`, an array of each reference file's SHA-256 in `reference_assets` order. Canonical JSON uses UTF-8, sorted object keys, and compact separators. Filenames are excluded so the archive can match renamed references.

## Subject refinement audit

When a leaf would exceed 10 paths:

1. Inspect every member's metadata and preserved references when text is insufficient.
2. Split the Subject into meaningful siblings and assign each path exactly once.
3. Put the broader Subject in `subject_path`.
4. Rebuild the catalog and verify the maximum leaf size is 10.
5. Reject `Reference Set`, sequence-number buckets, hashes, and any other non-semantic partition. If meaningful evidence cannot resolve a group, report it for review rather than manufacturing a label.

Migration and retagging must create a recoverable backup plus a JSONL before/after audit.

## Image geometry extension (metadata 1.2)

Geometry is supplemental searchable metadata; it does not add a level to the seven-level catalog.
The archiver populates these fields from every preserved image, respecting EXIF orientation:

```json
{
  "aspect_ratios": ["2:5"],
  "aspect_ratio_keywords": ["aspect_ratio_2_5", "portrait"],
  "image_geometry": [
    {"asset": "reference.jpg", "width": 800, "height": 2000,
     "aspect_ratio": "2:5", "orientation": "portrait"}
  ]
}
```

Use exact reduced **width:height** ratios. `image_geometry` follows `reference_assets` order
one-to-one. `aspect_ratios` lists unique ratios in first-appearance order. Keywords include
`aspect_ratio_<width>_<height>`, present orientations (`portrait`, `landscape`, `square`),
and `mixed_aspect_ratios` when there is more than one exact ratio. Keep these separate
from semantic `content_keywords`; never replace per-page geometry with a cover-only value.

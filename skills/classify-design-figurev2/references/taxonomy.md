# Human-readable seven-level taxonomy

Use this exact order:

`Type → Scenario → Purpose → Domain → Subject → Visual Style → Color Palette → Skill paths`

Reuse a suitable sibling label before creating one. Keep every hierarchy label concise, explicit, human-readable English in Title Case. Never use pinyin, opaque abbreviations, or labels such as `Personal` and `General` when a clearer phrase is available.

## 1. Type — visual form

Type answers “What artifact is this?” Examples: `Poster`, `Illustration`, `Presentation`, `Banner`, `Web UI`, `Mobile UI`, `Dashboard`, `Infographic`, `Video Thumbnail`, `Social Media Graphic`, `Document`, `Postcard`, `Advertisement`, `Data Visualization`, `Map`, `Logo`, `Packaging`, and `Photograph`.

Do not encode the use context in Type. Use `Poster`, not `E-commerce Poster`.

## 2. Scenario — use context

Scenario answers “Where and in what communication context is it used?” Prefer complete phrases:

- `E-commerce & Retail Marketing`
- `Brand & Marketing Communication`
- `Social Media Publishing`
- `Education & Campus Communication`
- `Holiday & Seasonal Communication`
- `Recruitment & Employer Branding`
- `Corporate & Workplace Communication`
- `Public Information & Civic Communication`
- `Event & Celebration Communication`
- `Academic Research Communication`
- `Travel & Destination Marketing`
- `Real Estate Marketing & Sales`
- `Nonprofit & Public-interest Communication`

Do not use the ambiguous label `Personal`. Use `Lifestyle & Personal Communication`, `Event & Celebration Communication`, or `Holiday & Seasonal Communication` according to the actual job.

For `Data Visualization`, Scenario may remain the chart family because that is its primary retrieval context: `Line Chart`, `Bar Chart`, `Heatmap`, `Scatter Plot`, `Radar Chart`, `Pie & Donut Chart`, `Network Graph`, or `3D Plot`.

## 3. Purpose — communication job

Purpose answers “What concrete job does this design perform?” Preserve useful platform and intent detail. Examples:

- `E-commerce Product Main Image`, `Product Promotion & Sales`, `Product Feature Introduction`
- `Price & Discount Promotion`, `Seasonal Sales Campaign`, `Live-commerce Promotion`
- `Xiaohongshu Content Cover`, `Xiaohongshu Content Page`, `WeChat Article Graphic`
- `School Opening Promotion`, `Back-to-School Guide`, `School Opening Announcement`
- `Holiday Greeting & Celebration`, `Seasonal Greeting & Cultural Promotion`
- `Job Vacancy Promotion`, `Campus Recruitment Promotion`
- `Public Notice & Announcement`, `Achievement Announcement & Recognition`
- `Teaching & Learning Material`, `Educational Knowledge Summary`, `Data Analysis & Reporting`

Avoid compressed labels such as `Greeting`, `Promotion`, or `Storytelling` when the audience cannot infer the actual job.

## 4. Domain — stable broad field

Domain answers “Which durable industry, knowledge field, or content family owns this design?” Domain must be broader and more stable than Subject.

Examples:

- `Consumer Electronics`, `Home Appliances`, `Beauty & Personal Care`
- `Fashion & Accessories`, `Food & Beverage`, `Home & Living`
- `Education & Campus`, `Careers & Employment`, `Medicine & Healthcare`
- `Holidays & Celebrations`, `Traditional Culture & Seasonal Events`
- `Computer Science & Artificial Intelligence`, `Engineering & Technology`

Do not put `Smartphone`, `Laptop Computer`, `Apple iPhone`, or `Back-to-School Season` in Domain; those belong in Subject.

## 5. Subject — concrete object or detailed topic

Subject answers “What exactly is shown or discussed?” It is the main fine-grained retrieval level.

- Under `Consumer Electronics`: `Smartphone`, `Apple iPhone`, `Laptop Computer`, `Headphones`, `Digital Camera`.
- Under `Home Appliances`: `Refrigerator`, `Washing Machine`, `Coffee Machine`.
- Under `Education & Campus`: `Back-to-School Season`, `Graduation Season`, `Exam Preparation`.
- Under `Holidays & Celebrations`: `Chinese New Year`, `Mid-Autumn Festival`, `Valentine's Day`.
- Under academic Domains: `Computer Vision`, `Medical Imaging`, `AI Agents`.

Use an identifiable product family or named platform product when it materially changes retrieval. Avoid transient model numbers and marketing copy.

### UI product and service subjects

For `Web UI` and `Mobile UI`, classify Subject by what the interface provides, not who owns it. Company, client, site, and brand names are provenance and belong in metadata `content`, not in the hierarchy.

- Use `Kafka Consulting Services`, not `Business Service — OSO`.
- Use `Email Marketing Software`, not `SaaS Product — Mail Brand`.
- Use `Design Collaboration Platform`, not `Website — Design Company`.
- Use `Online Accounting Software`, not a vendor name.

Derive the category from visible hero copy, navigation, feature headings, page title, URL semantics, industry keywords, and related responsive screens. Broad tags such as `business`, `saas`, `product`, `website`, and `inspiration` are insufficient on their own. When capacity requires more detail, refine by capability, audience, workflow, delivery model, or service specialization. Never refine by company name, brand name, style, color, layout, sequence number, or hash.

For a multi-page website source, classify the service once from the strongest landing-page or OCR evidence, then reuse that service category for its pricing, authentication, about, and error screens. A page type is Purpose evidence, not a substitute for the service Subject. If OCR is imperfect, prefer a conservative functional category such as `Business Operations Software` over guessing a company-specific label.

### Leaf capacity and subject refinement

A final Color Palette leaf may contain at most 10 Template Skill paths. Before adding an eleventh path, refine Subject for every template in that oversized leaf using a meaningful semantic qualifier, for example:

- `Apple iPhone — Product Comparison`
- `Apple iPhone — Feature Showcase`
- `Back-to-School Season — Student Guide`
- `Back-to-School Season — School Announcement`

Store the unsuffixed family in metadata `subject_path`, so searching for `Apple iPhone` can retrieve all detailed children. Never append `Reference Set`, sequence numbers, hashes, or unexplained shards. Continue with real distinctions from the source title, keyword list, audience, occasion, depicted object, offer mechanic, or visual composition; if those are insufficient, stop and report the unresolved group instead of inventing a bucket.

## 6. Visual Style — design language

Store one primary and optionally one strongly evidenced secondary label in `visual_styles`. Common labels include `Modern`, `Editorial`, `Cinematic`, `Luxury`, `Minimal`, `Classic`, `Playful`, `Academic`, `Corporate`, `Futuristic`, `Retro`, `Hand-drawn`, `Flat Vector`, `Photorealistic`, `3D`, and `Typographic`.

Choose the style from the full composition, not one decorative element.

## 7. Color Palette — dominant palette system

Store one primary and up to two secondary labels in `color_palettes`. Common labels include `Blue`, `Red`, `Green`, `Gold`, `Monochrome`, `Purple`, `Pink`, `Orange`, `Brown`, `Yellow`, `Cyan`, `Teal`, `Beige`, `Pastel`, `Earth Tone`, and `Multicolor`.

Judge dominant area and emphasis. Ignore minor accents.

## Detailed metadata tags

Keep fine-grained tags out of the central tree and normalize them as English `snake_case`:

- `content_keywords`: 3–8 drawable or semantic concepts, such as `apple_iphone`, `product_comparison`, `back_to_school_season`, or `student_guide`.
- `structure.forms`: composition tags such as `hero_layout`, `modular_blocks`, `multi_panel`, or `timeline`.
- `style`: rendering and density tags such as `photorealistic`, `flat_vector`, `high_contrast`, or `dark_background`.

## Disambiguation examples

- `Poster → E-commerce & Retail Marketing → Product Promotion & Sales → Consumer Electronics → Apple iPhone → Modern → Blue`
- `Poster → Education & Campus Communication → School Opening Promotion → Education & Campus → Back-to-School Season → Playful → Blue`
- `Illustration → Academic Research Communication → Method Introduction → Computer Science & Artificial Intelligence → Computer Vision → Academic → Blue`
- `Data Visualization → Heatmap → Data Analysis & Reporting → Medicine & Health Sciences → Medical Imaging → Academic → Blue`

The old path `Poster → Personal → Holiday Greeting → Back to School` is invalid: `Personal` is ambiguous, `Holiday Greeting` misstates the job, and `Back to School` is not a Domain.

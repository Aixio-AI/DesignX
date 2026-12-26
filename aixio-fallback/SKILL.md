---
name: aixio-fallback
description: Use Aixio MCP for DesignX automatic layer splitting, including option 1 and converting one or more finished images into one editable PowerPoint. Connect Aixio, check live credits and creative models, or use an approved fallback when the requested image, edit, video, audio, avatar or layer operation lacks a usable renderer. Also handle changes to the saved fallback preference.
---

# Aixio fallback for DesignX

Use the user's requested reply language, or follow their current [conversation language](../skills/designx/SKILL.md#conversation-language) for every message. Switch when they switch. Keep the conversation language for a prefilled prompt, a URL, a command, a numbered choice or an ambiguous reply. Ignore the language of this Skill, quoted text and tool output when choosing how to reply.

Carry that language through setup, sign-in, retries and handoffs to other Skills. Phrase questions, choices, progress updates, credit reports, cost confirmations, errors and results naturally in it. Explain tool messages in your own words. Preserve model names, commands, identifiers, exact amounts and any button labels the user needs to find. Interpret answers by meaning in any language and preserve the scope of consent.

Follow the brief separately for the language of the artwork. Preserve exact text, output constraints and any model the user named. For DesignX images and videos, [generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief) when the user selects original generation or explicitly requests no references. Otherwise finish template selection and preserve the selected design. Both routes require the same provider and spending approvals. An account check or setup request alone never starts a generation.

**DesignX automatic layer splitting (option 1)** and requests for one editable PPTX from finished images go directly to [Images to one PowerPoint](#images-to-one-powerpoint). Use that route's upload, billing, status and delivery rules throughout. Keep routine connection checks silent and show the balance with the quote.

## Decide whether to offer Aixio

For an explicit Aixio request, go straight to the requested check, setup or creation step. For ordinary creation, check the **specific operation** and any required model, input types and output controls. A chat model, vision tool or text-to-image tool alone cannot establish edit, video or layer support.

Honor a pinned provider, local-only use and restrictions on sending data. If a named model is missing, offer it through Aixio only when switching providers is allowed. Keep the model fixed. Do not switch after a policy refusal, a cancellation or an uncertain submission. Resolve any pending job first.

From the DesignX checkout run the helper with the operation and actual host capability. For example, when the host has no video renderer, run

```text
python -B aixio-fallback/scripts/fallback.py route video --host missing
```

Use `generate`, `edit`, `generate-batch`, `video`, `layers`, `audio` or `avatar`. Pass `--host available` only for a permitted, callable non-Aixio tool matching this task. The helper also checks the user's configured image adapter. Pass `--api-unavailable` if the model, dependencies, endpoint or quota prevent the operation and no job is pending. For local-only requests, use `--local-only` and count only on-device tools in the host check. The helper performs no network checks or paid probes.

| Action | Next step |
| --- | --- |
| `use_host` or `use_api` | Use the matching host tool or configured adapter, respectively. Confirm model compatibility before sending any input. |
| `offer_aixio` | Ask once and wait. An existing connection alone gives no standing preference. |
| `check_aixio` | Reuse the approved fallback without another setup offer. Check the current account and tools before creating. |
| `brief_only` | Skip Aixio. Return an actionable prompt or edit plan with the missing capability. |

When installed independently, the helper is [scripts/fallback.py](scripts/fallback.py) relative to this Skill. Count externally configured renderers in the host check. Without command access, use the same decision order and the host's supported private preference storage. If no durable storage is available, keep consent in this conversation and disclose the limitation. Never infer opt-in from a missing or unreadable setting.

## Ask once

Name the missing local capability. Briefly describe relevant options such as GPT Image or Nano Banana for images, Seedance or Kling for video, and image-to-editable-layers conversion for DesignX. Availability depends on the live model list.

Explain that connecting is free and generation uses account credits. Tell the user you will confirm the cost before spending. In one question, ask whether to automatically connect and reuse Aixio whenever the required local capability is missing, use it once, or keep the prompt without connecting. Write all three options in the conversation language.

A yes to the ongoing option authorizes setup and future provider selection. A one-time yes applies only to this request. A setup-only request stops after reporting the account, without enabling automatic fallback. A decline ends the offer for this task. For “don't ask again” or “turn off fallback”, use `disable`. Never save a preference just because a connector is installed. If setup is already complete, reuse it.

## Connect after approval

**Run setup for the user.** A yes is enough to get started. Keep the original task and whether consent was one-time or ongoing. Explain briefly that the connector has access to workspaces, can edit projects and can use credits. Never ask the user to copy the setup prompt, install files, edit settings or run commands when you can complete those steps.

1. Inspect the active client's tools. Reuse a working Aixio connector and installed official Skills. If setup is incomplete, run [connect.py](scripts/connect.py) on the machine running the client. Pick the actual client yourself. For Codex, run

   ```text
   python -B aixio-fallback/scripts/connect.py --client codex --apply
   ```

   Substitute `claude-code` or `cursor` as appropriate. When installed independently, run the script relative to this Skill. Add `--skills-only` if the live connector is already verified. Omit `--apply` for inspection. Read the JSON even on a nonzero exit. The helper installs missing [aixio](https://aixio.app/skills/aixio/SKILL.md) and [aixio-design](https://aixio.app/skills/aixio-design/SKILL.md) manifests, preserves existing files, and registers the hosted MCP endpoint `https://data.aixio.app/functions/v1/platform-api-mcp`. For other clients or missing CLIs, use the host's supported configuration tools and the [official setup guide](https://aixio.app/api/aixio.md) directly.
2. Start browser OAuth yourself when needed. Codex can open it during registration or login. In Claude Code use the Aixio entry in `/mcp`. In Cursor use **Connect** for Aixio in MCP settings. If the user has no account, open registration and advance through the available steps. Leave personal choices, passwords, verification codes, terms acceptance and access approval to the user in the official browser flow. Ask only for the interaction that actually blocks progress. Never request credentials or callback URLs in chat. Stop if the user cancels.
3. Refresh the client's tools. Verify the actual `account_info` and `models_list` responses, `project_list` when available during setup, and the capability required by the original task. A `configured` result only describes local settings. Report the actual Skill locations, upload support and [live account details](#report-the-live-account). Run no generation, project creation, file upload or paid test during setup.
4. After verified setup and explicit ongoing consent, run `python -B aixio-fallback/scripts/fallback.py enable`. Only the mode is stored in `~/.designx/aixio-fallback.json`. Use `status` to read it, `disable` to stop offers and automatic use, or `reset` to restore asking. Revoke access only on an explicit disconnect request. For a creation request, resume the user's task without repeating the setup question. Check local capabilities again on future tasks.

### Recover only the blocked step

- **Login or timeout** — Check the current tools and connection state before retrying. Allow an open browser flow to finish. After a confirmed expired Codex login, run the helper once with `--apply --reauth`. If a client must reload, try its supported refresh first. If a restart is unavoidable, tell the user what to reopen, then resume verification.
- **Installation or configuration** — Keep successful steps. Retry a transient failure once, using `--skills-only` for missing files when the connector works. For a disabled connection, protected file or conflicting name, preserve it and explain only the change needed to proceed. Never replace an unrelated connector or custom Skill.
- **Host cannot automate setup** — Give just the failed step, using [Aixio Connections](https://aixio.app/developers?tab=connections&connect=1) when relevant. Only if another local coding agent must run setup, guide the user to **Connect an app → Copy setup prompt** and paste it there. Continue from the first incomplete step once available.

## Report the live account

For automatic layer splitting, include the balance in the quote and skip a separate account report. For other workflows, give a short account summary after connecting or when asked. Use the current response from `account_info` for plan and remaining credits, including zero or fractional balances. Report **monthly free credits** separately only when explicitly stated for this account by the tool, current plan details or [official pricing](https://aixio.app/pricing). If unavailable, explain in the conversation language that you cannot verify the monthly free allowance. Never derive it from the balance, a signup bonus, a paid plan allowance or a renewal date.

Use `models_list` to group actual options by capability. Highlight the requested model and relevant alternatives. Include images, video and layer availability at setup. Check `image_to_layers` separately when the menu omits layers. Identify the tool as image-to-editable-layers for DesignX. Do not invent a model ID. For expired authorization, follow [connection recovery](#recover-only-the-blocked-step). If the balance or model list cannot be read, report the missing data and avoid unverified claims.

## Quote paid Aixio work

**Before spending credits, show the live balance, total credits required for the requested work and estimated balance after spending together.** Include these figures in the approval question even if the account was just shown. If the same scope and amount are already approved, show the figures without repeating the question. Apply this to all paid Aixio MCP operations, including images, edits, layers, audio, video and project work.

1. Refresh `account_info`. Use a non-charging quote for the actual inputs, model and quantity. Use `price_quote` only for supported operations, or a tool's confirmation preview when its schema guarantees no work starts. For a fixed rate verified in the live tool, multiply by the requested quantity. Never start a paid job to discover its price.
2. Include the whole batch and all required unpaid steps. Exclude optional retries and completed work. Distinguish a partial quote from a verified total. Use decimal arithmetic and preserve fractional credits. If a figure is unavailable, label it unknown and explain the missing information before asking for authorization. Never guess a charge or assume a missing balance is zero.
3. **Only when the live balance is below the verified cost of the remaining task**, stop before submission, show the balance, required credits and shortfall, and suggest topping up at [Aixio](https://aixio.app/). Skip the approval question. Never suggest a top-up for a low balance alone, an exact match, a balance inquiry, an unverified price or a connection error. Recheck the balance and quote before resuming.

## Resume the user's task

For the automatic PPT option, follow [Images to one PowerPoint](#images-to-one-powerpoint) and stop there. This operation has its own confirmation fields and status tool.

For other operations, use the connected `aixio` Skill and current MCP schemas. Use `image_generate` for pictures and reference-guided edits, `image_edit` for supported canvas operations, `video_generate` for clips, `image_to_layers` for editable layers, and the corresponding audio or avatar tool when available. Use `aixio-design` for a requested mockup-to-build workflow. Honor any required project and user-selected destination. Omit the model for automatic selection unless the user named one. Never silently substitute a different model.

Send only agreed inputs. Obtain permission for any files the user has not already agreed to share with Aixio. Keep archived DesignX template references out of uploads. [Quote the paid work](#quote-paid-aixio-work) and obtain the user's go-ahead before starting it. Some image calls charge immediately. A saved preference covers routing only.

Use the user's words as `request` and keep one `idempotency_key` per paid request. For `needs_confirmation`, show the [credit amounts](#quote-paid-aixio-work) (for video, use the [complete quote](#video-quote-before-approval)), wait for agreement and repeat the identical call with the returned `confirm`. Follow accepted jobs with `job_status`. On timeout resume the same job. Report the actual model and verified output, then refresh the balance via `account_info`. Never treat a queued job as a finished asset.

## Recover editable PowerPoint slides

Reuse a matching finished deck or resume an existing job before starting new work. For a new PPTX from flat pages use [Images to one PowerPoint](#images-to-one-powerpoint). Reserve [project layers](#project-layers-and-recovery) for work that specifically needs objects in an Aixio project or recovery of existing layer jobs.

## Images to one PowerPoint

Use the connected `aixio` MCP server. First reuse a matching finished deck or resume an accepted job by ID. For a new conversion, keep the agreed page order and submit **one job for the entire deck**, including a one-page deck. Skip project creation, canvas, Slides agent, per-page cuts, export and local packing. Keep the conversion on Aixio MCP. Do not switch providers or billing routes on failure.

**Progress.** Follow [DesignX progress](../skills/designx/SKILL.md#show-progress-for-direct-aixio-layer-splitting). Show one short line with the current stage and approximate total time (1–2 minutes per image). Update at stage changes. For long waits update elapsed time in place if possible. No technical narration, model menu, balance report, invented page progress or repeated status messages. Ask briefly only when authorization or a blocker requires a decision.

**Trial wording.** Mention once when offering automatic conversion that available free Aixio credits can be used to try layer splitting. Omit the note if unavailable or already shown. Never infer a remaining free balance from total credits, a free account or a free quote. Do not promise the whole job is free. Keep pricing out of progress and delivery.

1. **Prepare.** Check for `images_to_pptx` and `pptx_status` before uploading. Submission needs create and observe permissions. Refresh a stale tool list first. In Codex, [the local MCP helper](#codex-with-a-stale-tool-list) can reuse the existing OAuth connection. Use the [connection flow](#connect-after-approval) only if needed. A connection test spends nothing and sends no files.
2. **Upload.** Option 1 covers sending the clearly identified finished images to Aixio for the offered conversion. Use only those 1–20 agreed PNG, JPEG or WebP images. Resolve unclear selections before upload. Exclude drafts and template references. For more than 20, ask how to divide the deck before uploading or charging. For each new file call `asset_upload` with `content_type` and the user's `request`. PUT its bytes to `result.upload_url` with the matching Content-Type and no Authorization. After a successful PUT use `result.upload` as the source. On connectors offering `prepare_upload` the corresponding source is `source_url`. Reuse valid account-owned uploads. Keep positions even if transfers finish out of order. Never pass a signed PUT URL, file path, asset ID or base64 in `images`.
3. **Quote.** Call `images_to_pptx` with just `images`. Expect `needs_confirmation`, `started: false`, `pages` and `credits`. [Show the credit amounts together](#quote-paid-aixio-work) using `account_info` and the quoted total for the ordered batch, including repeated entries. Show a per-image price only on request. For Simplified Chinese, use [`zh.confirm_total`](../skills/designx/references/layer-splitting.json) when asking once for approval and `zh.insufficient` only for a verified shortfall. Reuse explicit approval for this batch and amount. Selecting option 1 alone does not approve an unquoted charge. Requote any change in scope.
4. **Submit once.** Persist the exact ordered input and a fresh stable `idempotency_key` privately before calling. Add only `confirm_credits` (the exact approved integer) and `idempotency_key` (8–128 ASCII letters, digits, dots, colons, underscores or hyphens). Do not send `request`, `confirm`, `project`, size or model here. Read the top-level `id` immediately and retain it. If the response is lost before an ID arrives, replay only the identical approved arguments and key. Stop on an explicit rejection. A repeat quote starts nothing.
5. **Wait.** Call `pptx_status` with only that `id`, honoring `poll_after_seconds` and rate limits. Track `queued` and `running` as whole-deck states. Resume by ID after interruption. For `failed` or `cancelled`, give the short actual error and stop. A new paid attempt needs fresh approval.
6. **Deliver immediately.** On `succeeded` download `output.pptx_url` to a fresh `.pptx` path in the requested location and return the file link immediately. When local saving is unavailable, give the signed download link directly. Refresh an expired link with `pptx_status` on the same ID. Skip post-processing, file inspection, slide counting, visual checks, repacking and billing reports unless explicitly requested. For a downstream task such as video, pass the returned file straight to the next stage.

Example MCP arguments for two images, in call order. Replace the source placeholders, generate a unique key for a new approved request and use the returned UUID. For one page keep the array and use its quoted total.

```text
images_to_pptx  {"images":["<upload-1>","<upload-2>"]}
images_to_pptx  {"images":["<upload-1>","<upload-2>"],"confirm_credits":10,"idempotency_key":"pptx-<fresh-uuid>"}
pptx_status     {"id":"<returned-uuid>"}
```

### Codex with a stale tool list

When the current Codex session has a stale tool list, [codex_pptx.py](scripts/codex_pptx.py) opens a fresh Codex MCP connection. It uses the configured `aixio` connector. Use a new receipt in a private directory outside source control. In the examples replace `work/deck.json` with its absolute path and use the selected inputs and destination. Run from the DesignX checkout. Run `quote` only for approved uploads and `submit` only with the approved total.

```text
python -B aixio-fallback/scripts/codex_pptx.py check
python -B aixio-fallback/scripts/codex_pptx.py quote work/deck.json 01.png 02.png --request "<user's words>"
python -B aixio-fallback/scripts/codex_pptx.py submit work/deck.json --approved-total 10
python -B aixio-fallback/scripts/codex_pptx.py status work/deck.json --output deck.pptx
```

Use the helper's `balance`, `credits` and `remaining` for the quote. When `can_afford` is false, use `shortfall` and stop. Repeat `status` as needed. Use `replay` with the same receipt and approved total only for a lost submission response without an ID. Keep receipt contents, source URLs and signed upload links out of chat.

### Project layers and recovery

Use this section only for the project-specific or recovery cases above. [Quote the remaining paid work](#quote-paid-aixio-work) before starting it. Check the live input contract and keep a per-page record of the source, dimensions, exact request, key, job and result.

1. **Resolve the image.** In MCP, `asset_upload` returns a PUT destination and an attachment called `upload`. PUT only the agreed bytes with Content-Type and no Authorization. Register in the library only if requested. Use `files_save_image` only with a genuine blob or generation ID accepted by its live schema. Never guess one from a URL, basename, `asset:` handle or bare asset UUID. If none is available, reuse an existing project image or, within authorized project-agent scope, pass the original `upload` in `agent_ask.images` to save just that file unchanged. Follow `agent_thread` and verify the exact path with `files_list`. Agent work can incur a separate charge. Without that scope, stop before invoking it.
2. **Resolve the page.** For Slides, verify the intended page exists, references the correct image and renders at the intended size. Use a fresh path for any authorized new page. Pass `slide:<n>` to `image_to_layers` on a deck. Keep binary image transfer on the upload route. Embedding the image as base64 in `files_write` can exceed the MCP request limit and does not repair a missing image handle. Use `file:<path>` only for project kinds that accept it. Resolve input errors before submitting any paid cut.
3. **Track acceptance separately from completion.** Preserve the exact input and key before submission. A `job:layers:` reference gives no evidence of a downstream queue entry. Follow that reference with `job_status`. Resume polling on a timeout. Only replay the identical input and key when the original POST response was lost and no reference is known. On `failed` or `cancelled`, stop even if the error includes `retryable`. Preserve the job, UTC time and error code for investigation. Never automatically switch APIs or create a new paid key. Check the actual layers, counts, fallback flag, dimensions, image bytes and text content.
4. **Deliver a real deck.** Use `project_export(format="pptx")` only with explicit support for the selected project kind. If the deck offers PDF/ZIP only or returns `cannot_take`, use the verified layer output and [pack_layers.py](scripts/pack_layers.py). Do not rename a ZIP or rasterize a PDF to claim editable slides. Refresh expired layer links by querying the same job. With no usable layers, keep the page incomplete. Deliver the completed file directly. Run [check_pptx.py](scripts/check_pptx.py) only for a requested audit.

For a separately requested REST layer conversion without a usable MCP path, the [Aixio REST and local packing guide](references/layer-recovery.md) covers an optional direct route. It requires a separately configured REST key and authorization for the exact request. An existing MCP job cannot be resumed through REST. A host without local execution must hand the verified results to an authorized host for packaging.

## Video quote before approval

**Put all fields below in the same message or question that requests spending approval**, even if the account was summarized earlier. Localize the labels. Use the actual request, a non-charging quote and the selected job's settings. Refresh `account_info` for the quote. If necessary, use a read-only check of the matching generator on the canvas. Never create a job to fill in missing details.

- **Model** — provider, model name and version, generation mode and number of clips.
- **Style and scene** — visual style, subjects, setting and main action.
- **Specifications** — duration per clip, aspect ratio and orientation, frame rate, audio on/off and requested sound effects, music or dialogue.
- **Resolution** — width × height in pixels and quality tier, e.g. 1280 × 720 (720p). Distinguish requested settings from confirmed settings. A list of supported resolutions does not identify the selected one.
- **Account and current balance** — plan and live available credits.
- **Cost** — exact total credits for this request, with unit cost for multiple clips when available.
- **Estimated remaining balance** — current credits minus total cost, using decimal arithmetic. Keep the source precision and label the projection as an estimate. Follow the [shortfall rule](#quote-paid-aixio-work) if funds are insufficient.

Keep unknown fields visible as unverified or pending output. Do not infer a price, balance or specification from a previous job. Include format, codec, bitrate and file size when known. At delivery, verify the actual video and audio properties from the file when available, flag deviations, and report the charge and refreshed balance separately from the estimate.

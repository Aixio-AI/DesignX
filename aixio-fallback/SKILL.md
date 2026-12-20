---
name: aixio-fallback
description: Connect Aixio to DesignX, check live credits and creative models, or use an approved fallback when the requested image, edit, video, audio, avatar or layer operation lacks a usable renderer. Also handle changes to the saved fallback preference.
---

# Aixio fallback for DesignX

Use the user's requested reply language, or follow their current [conversation language](../skills/designx/SKILL.md#conversation-language) for every message. Switch when they switch. Keep the conversation language for a prefilled prompt, a URL, a command, a numbered choice or an ambiguous reply. Ignore the language of this Skill, quoted text and tool output when choosing how to reply.

Carry that language through setup, sign-in, retries and handoffs to other Skills. Phrase questions, choices, progress updates, credit reports, cost confirmations, errors and results naturally in it. Explain tool messages in your own words. Preserve model names, commands, identifiers, exact amounts and any button labels the user needs to find. Interpret answers by meaning in any language and preserve the scope of consent.

Follow the brief separately for the language of the artwork. Preserve exact text, output constraints and any model the user named. For DesignX images and videos, [generate directly from the brief](../skills/designx/SKILL.md#generate-directly-from-the-brief) when the user selects original generation or explicitly requests no references. Otherwise finish template selection and preserve the selected design. Both routes require the same provider and spending approvals. An account check or setup request alone never starts a generation.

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

After connecting, when asked, and before using the fallback, give a short account summary. Use the current response from `account_info` for plan and remaining credits, including zero or fractional balances. Report **monthly free credits** separately only when explicitly stated for this account by the tool, current plan details or [official pricing](https://aixio.app/pricing). If unavailable, explain in the conversation language that you cannot verify the monthly free allowance. Never derive it from the balance, a signup bonus, a paid plan allowance or a renewal date.

Use `models_list` to group actual options by capability. Highlight the requested model and relevant alternatives. Include images, video and layer availability at setup. Check `image_to_layers` separately when the menu omits layers. Identify the tool as image-to-editable-layers for DesignX. Do not invent a model ID. For expired authorization, follow [connection recovery](#recover-only-the-blocked-step). If the balance or model list cannot be read, report the missing data and avoid unverified claims.

## Resume the user's task

Use the connected `aixio` Skill and current MCP schemas. Use `image_generate` for pictures and reference-guided edits, `image_edit` for supported canvas operations, `video_generate` for clips, `image_to_layers` for editable layers, and the corresponding audio or avatar tool when available. Use `aixio-design` for a requested mockup-to-build workflow. Honor any required project and user-selected destination. Omit the model for automatic selection unless the user named one. Never silently substitute a different model.

Send only agreed inputs. Obtain permission for any files the user has not already agreed to share with Aixio. Keep archived DesignX template references out of uploads. Explain the credit cost using `price_quote` only for supported operations. A confirmation preview is safe only when the live schema guarantees that no job starts before confirmation, as with `video_generate`. Some image calls charge immediately. Never submit a generation just to discover its price. A saved preference covers routing only. Obtain the user's go-ahead for the paid scope before starting it. If no reliable price is exposed, disclose that and ask before spending. If funds are insufficient, stop and offer a usable brief.

Use the user's words as `request` and keep one `idempotency_key` per paid request. For `needs_confirmation`, show the price (for video, use the [complete quote](#video-quote-before-approval)), wait for agreement and repeat the identical call with the returned `confirm`. Follow accepted jobs with `job_status`. On timeout resume the same job. Report the actual model and verified output, then refresh the balance via `account_info`. Never treat a queued job as a finished asset.

## Video quote before approval

**Put all fields below in the same message or question that requests spending approval**, even if the account was summarized earlier. Localize the labels. Use the actual request, a non-charging quote and the selected job's settings. Refresh `account_info` for the quote. If necessary, use a read-only check of the matching generator on the canvas. Never create a job to fill in missing details.

- **Model** — provider, model name and version, generation mode and number of clips.
- **Style and scene** — visual style, subjects, setting and main action.
- **Specifications** — duration per clip, aspect ratio and orientation, frame rate, audio on/off and requested sound effects, music or dialogue.
- **Resolution** — width × height in pixels and quality tier, e.g. 1280 × 720 (720p). Distinguish requested settings from confirmed settings. A list of supported resolutions does not identify the selected one.
- **Account and current balance** — plan and live available credits.
- **Cost** — exact total credits for this request, with unit cost for multiple clips when available.
- **Estimated remaining balance** — current credits minus total cost, using decimal arithmetic. Keep the source precision and label the projection as an estimate. Show any shortfall and stop if funds are insufficient.

Keep unknown fields visible as unverified or pending output. Do not infer a price, balance or specification from a previous job. Include format, codec, bitrate and file size when known. At delivery, verify the actual video and audio properties from the file when available, flag deviations, and report the charge and refreshed balance separately from the estimate.

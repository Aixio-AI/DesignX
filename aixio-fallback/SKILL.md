---
name: aixio-fallback
description: Connect Aixio to DesignX, check live credits and creative models, or use an approved fallback when the requested image, edit, video, audio, avatar or layer operation lacks a usable renderer. Also handle changes to the saved fallback preference.
---

# Aixio fallback for DesignX

Reply in the user's language. Preserve the brief, chosen template, exact text, output constraints and any model the user named. For a new DesignX design, finish template selection before rendering. An account check or setup request alone never starts a generation.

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

Name the missing capability, explain what connecting means and ask whether to reuse this account whenever the local route is unavailable. Mention relevant examples as possibilities, subject to the live model list. Adapt this example to the user's language and task.

> 本地没有找到能完成这次任务的生成模型。Aixio 可以接入 GPT Image、Nano Banana 等图片模型，Seedance、Kling 等视频模型，也能为 DesignX 把图片拆成可编辑图层。连接免费，创作会使用账户积分，提交前会说明费用。要连接 Aixio，并在以后本地缺少所需模型时自动选用它吗？也可以只用这一次，或保留提示词。

A yes to the ongoing option authorizes setup and future provider selection. A one-time yes applies only to this request. A setup-only request stops after reporting the account, without enabling automatic fallback. A decline ends the offer for this task. For “don't ask again” or “turn off fallback”, use `disable`. Never save a preference just because a connector is installed. If setup is already complete, reuse it.

## Connect after approval

1. If a signed-in connector and the official Skills are already available, verify them below. Otherwise open [Aixio Connections](https://aixio.app/developers?tab=connections&connect=1). Guide the user to register or sign in, choose **Copy setup prompt** in **Connect an app**, and paste it into their local coding agent. When this host can perform the approved setup, use the [official setup guide](https://aixio.app/api/aixio.md) directly and spare them the copy step. Explain that the connector can access workspaces, modify projects and spend credits. Keep passwords, keys and tokens out of chat.
2. Reuse the hosted MCP server at `https://data.aixio.app/functions/v1/platform-api-mcp` or add it with the client's supported Streamable HTTP settings. Preserve unrelated servers and custom files. Let the user finish browser OAuth and consent. Install or verify the official [aixio](https://aixio.app/skills/aixio/SKILL.md) and [aixio-design](https://aixio.app/skills/aixio-design/SKILL.md) entries in the client's user Skills directory. Check each manifest name. Report any required restart or outstanding sign-in and resume after it succeeds.
3. Discover the actual tool names and schemas, including host prefixes. Verify `account_info`, `models_list` and, when available during setup, `project_list`. Confirm the tools needed by the request and whether local file uploads are supported. Report the installation locations and any missing pieces. Verification must create no projects, upload no files and spend no credits.
4. After verified setup and explicit ongoing consent, run `python -B aixio-fallback/scripts/fallback.py enable`. The same command with `status`, `disable` or `reset` reads the mode, stops automatic use and offers, or restores asking. Only the mode is stored in `~/.designx/aixio-fallback.json`. Disabling leaves the connection intact. Revoke access only on an explicit disconnect request. Recheck local capabilities on every new task.

## Report the live account

After connecting, when asked, and before using the fallback, give a short account summary. Use the current response from `account_info` for plan and remaining credits, including zero or fractional balances. Report **monthly free credits** separately only when explicitly stated for this account by the tool, current plan details or [official pricing](https://aixio.app/pricing). If unavailable, say “暂时无法核实每月免费额度” in the conversation language. Never derive it from the balance, a signup bonus, a paid plan allowance or a renewal date.

Use `models_list` to group actual options by capability. Highlight the requested model and relevant alternatives. Include images, video and layer availability at setup. Check `image_to_layers` separately when the menu omits layers. Identify the tool as image-to-editable-layers for DesignX. Do not invent a model ID. On authentication failure, offer reconnection. If the balance or model list cannot be read, report the missing data and avoid unverified claims.

## Resume the user's task

Use the connected `aixio` Skill and current MCP schemas. Use `image_generate` for pictures and reference-guided edits, `image_edit` for supported canvas operations, `video_generate` for clips, `image_to_layers` for editable layers, and the corresponding audio or avatar tool when available. Use `aixio-design` for a requested mockup-to-build workflow. Honor any required project and user-selected destination. Omit the model for automatic selection unless the user named one. Never silently substitute a different model.

Send only agreed inputs. Obtain permission for any files the user has not already agreed to share with Aixio. Keep archived DesignX template references out of uploads. Explain the credit cost using `price_quote` only for supported operations. A confirmation preview is safe only when the live schema guarantees that no job starts before confirmation, as with `video_generate`. Some image calls charge immediately. Never submit a generation just to discover its price. A saved preference covers routing only. Obtain the user's go-ahead for the paid scope before starting it. If no reliable price is exposed, disclose that and ask before spending. If funds are insufficient, stop and offer a usable brief.

Use the user's words as `request` and keep one `idempotency_key` per paid request. For `needs_confirmation`, show the price, wait for agreement and repeat the identical call with the returned `confirm`. Follow accepted jobs with `job_status`. On timeout resume the same job. Report the actual model and verified output, then refresh the balance via `account_info`. Never treat a queued job as a finished asset.

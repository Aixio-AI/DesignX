---
name: commands
description: Run DesignX template library commands in the agent conversation. Use for dx init, add, fork, sync-local, sync-upstream, clone, fetch, pull, push, submit, review, merge, revert, release, and search.
---

# DesignX Template Library Commands

For every reply, use the user's requested reply language or their current [conversation language](../../skills/designx/SKILL.md#conversation-language). Recognize equivalent requests in any language. Explain tool results and errors in that language while preserving commands, identifiers and exact CLI menu labels. Follow the [host capabilities](../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Run Hugging Face commands with `python DX-hf-command/commands/dx <command>` or `python dx --platform hf <command>` from the checkout root. Keep the same platform for delegated tasks. For a ModelScope request use the [ModelScope commands](../../DX-ms-command/commands/SKILL.md) in their own workspace.

Use the selected host's file, process, network and authentication tools. A chat-only host can explain the workflow and provide commands or drafts. Report a change only after its result is verified. If an approval widget is missing, ask in ordinary chat and wait for a clear answer. Keep private inputs on the authorized host.

Run terminal examples from the DesignX root. Replace uppercase placeholders with their actual values. Pass paths as individual arguments. Use the active Python 3.11+ interpreter for `python`, for example `.venv\Scripts\python.exe` on Windows or `.venv/bin/python` on macOS and Linux. Prefer an argument list over a shell string, especially for paths with spaces or non-ASCII names. In PowerShell use `&` before a quoted executable path. In Command Prompt invoke the quoted path directly.

Resolve the DesignX checkout as the directory containing `DX-hf-command/`. Use its root for `catalog.json`, `search-index.sqlite3`, and `operations.json` by default. If the user explicitly supplies another author workspace, use that workspace's root. Use the checkout's Python environment and run its helpers on the same host as the workspace.

For `dx update` or a request to check or update DesignX in any language, use [designx-update](../../designx-update/SKILL.md). For template-only updates follow [SyncLocalFromOfficial](../SyncLocalFromOfficial/SKILL.md) directly, using the local scope for `dx sync-local` and the personal scope for `dx sync-upstream`. Get explicit approval for any personal Dataset write.

For `dx clone`, use the [clone Skill](clone/SKILL.md) to reuse valid local records and complete missing setup files, including the local author log. For `dx fork`, use the [fork Skill](fork/SKILL.md) to seed the user's public Hugging Face Dataset with the official catalog and index and an empty personal operation log. Use [dx pull](pull/SKILL.md) to merge the personal Dataset's three records into the local workspace.

Read the requested command in the [command reference](references/dx-commands.md). It covers [setup and sync](references/dx-commands.md#initialize-and-sync), [publishing an author library](references/dx-commands.md#publish-an-author-library), [official contributions and releases](references/dx-commands.md#contribute-and-maintain-the-official-library), and [template search](references/dx-commands.md#find-templates).

For local additions, follow the [archive workflow](../../classify-design-figure/SKILL.md#archive-and-maintain) and run `python dx add` from the checkout root. This shared command reads the selected workspace without a `--platform` flag. When the user asks to remove a template by its full ID, use the [template removal Skill](../../classify-design-figure/remove-template/SKILL.md). Both workflows leave the remote Dataset unchanged.

Authors can publish their work or submit it for review.

- `dx push` packages new and revised templates and publishes their ZIPs, previews, browse indexes, and library records to a personal Dataset. Start with the requested workspace. When its three author records are valid, publish that workspace directly, including creation of a missing personal Dataset. [Push Skill](push/SKILL.md)
- `dx submit` links the pinned personal Dataset root and lists all eligible new template IDs in one official DesignX Discussion for review. [Submit Skill](submit/SKILL.md)

For `dx merge`, its alias `dx review`, or a maintainer request such as `Review <Discussion URL>`, follow the [merge Skill](merge/SKILL.md) in chat for the specified Discussion or the submission already under review. The maintainer’s confirmation of the checklist choices authorizes recording the choices, validating the accepted templates, and publishing the templates that pass to `main` in `AIXIO/DesignX` in the same workflow. Use the [Dataset release Skill](../designx-dataset-release/SKILL.md) for shared catalog, synchronization, and publishing procedures when the command calls for them.

## Sign in to Hugging Face

When a workflow needs a Hugging Face account, check the existing CLI session with `hf auth whoami` on the host running DesignX. If sign-in is needed, open an interactive terminal on that host and run:

```text
hf auth login
```

Have the user sign in to the intended account on the [Hugging Face Access Tokens page](https://huggingface.co/settings/tokens). In the terminal, choose **Paste an access token** if the CLI offers a menu, then paste the access token into the hidden input. Use a token with access to the target Dataset and write permission for publishing. If an older CLI skips the prompt because it already has a saved token, rerun `hf auth login --force`.

Keep the token in the Hugging Face CLI credential store. Run `hf auth whoami` again to confirm the account before continuing. Public Hub reads can use anonymous access.

---
name: commands
description: Run DesignX template library commands in the agent conversation. Use for dx init, fork, sync-local, sync-upstream, clone, fetch, pull, add, remove, status, diff, commit, log, push, submit, review, merge, revert, release, and search.
---

# DesignX Template Library Commands

Resolve the DesignX checkout as the directory containing `DX-command/`. Identify the target library workspace separately from the checkout whenever the user supplies another project or workspace. Use the checkout's Python environment and run its helpers on the same host as the workspace.

For `dx clone`, use the [clone Skill](clone/SKILL.md) to download the official catalog and index and initialize a local author log. For `dx fork`, use the [fork Skill](fork/SKILL.md) to seed the user's public Hugging Face Dataset with the official catalog and index and an empty personal operation log. Use `./dx sync-local` for the local merge. When the user asks in chat to bring official updates into the workspace, follow [SyncLocalFromOfficial](../SyncLocalFromOfficial/SKILL.md), including its check for an existing personal Dataset. To update only the existing personal Dataset from official `main`, use [dx sync-upstream](sync-upstream/SKILL.md). Run these commands with the checkout's `./dx` executable. Use [dx pull](pull/SKILL.md) to merge the personal Dataset's three records into the local workspace.

Read the requested command in the [command reference](references/dx-commands.md). It covers [setup and sync](references/dx-commands.md#initialize-and-sync), [local edits and publication](references/dx-commands.md#edit-inspect-and-publish-an-author-library), [official contributions and releases](references/dx-commands.md#contribute-and-maintain-the-official-library), and [template search](references/dx-commands.md#find-templates).

For author commands in chat, use the Skill for the requested action:

- `dx add` is a chat shortcut for archiving a template with [classify-design-figure](../../classify-design-figure/SKILL.md#archive-and-maintain) in the author's local workspace.
- `dx push` packages new and revised templates and publishes their ZIPs, previews, browse indexes, and library records to a personal Dataset. Start with the requested workspace. When its three author records are valid, publish that workspace directly, including creation of a missing personal Dataset. [Push Skill](push/SKILL.md)
- `dx submit` publishes all eligible new author templates together to the personal Dataset and links their pinned revision in one official DesignX Discussion for review. [Submit Skill](submit/SKILL.md)

For `dx review`, use the [maintainer review Skill](../review-designx-submission/SKILL.md). For `dx merge` in chat, follow the [merge Skill](merge/SKILL.md) for the specified Discussion or the submission already under review. Use the [Dataset release Skill](../designx-dataset-release/SKILL.md) for shared catalog, synchronization, and publishing procedures when the command calls for them.

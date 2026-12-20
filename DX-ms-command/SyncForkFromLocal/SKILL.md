---
name: ms-sync-fork-from-local
description: ModelScope (魔搭). Route DesignX author requests to the dx commands that synchronize a personal Dataset, publish template files, or submit all eligible additions to the official library for review.
---

# SyncForkFromLocal

For every reply, use the user's requested reply language or their current [conversation language](../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Use the checkout containing this Skill as the default workspace. For publishing, first check `catalog.json`, `search-index.sqlite3`, and `operations.json` in the selected workspace root. A complete valid workspace goes directly to the personal Dataset workflow below. For a new library based on a Dataset, use [dx clone](../commands/clone/SKILL.md) to complete missing local records. For a request that only pulls or pushes the personal Dataset, run the corresponding command.

## Submit an Update to the Main DesignX Library

When a contributor asks in any language to submit local changes to the official library, follow these steps. If the contributor needs to sign in for the personal publication or submission, follow the [ModelScope access-token login](../commands/SKILL.md#sign-in-to-modelscope).

1. **Choose the personal Dataset.** Reuse a compatible personal Dataset or default to the contributor’s `DesignX-dev`. If an unsuitable Dataset occupies that name, preserve it and choose another personal destination. For a complete local workspace, `dx push` initializes a missing personal destination from those local files and the existing local templates. Use [`dx fork`](../commands/fork/SKILL.md) when the contributor wants a new library seeded from the official Dataset.
2. **Pull personal updates when the destination exists.** Run [`dx pull`](../commands/pull/SKILL.md) with the bare Dataset ID in `--repo` to check for and merge remote changes into the local workspace. Resolve any reported conflicts before publishing. For a missing destination and a valid local workspace, continue directly to the push.
3. **Push to the personal Dataset.** Run [`dx push`](../commands/push/SKILL.md) with `--path .` against the same Dataset root. Add the new templates to the personal catalog and their search entries to the SQLite index, then publish the merged records together with the ZIPs, previews and browse indexes. Keep the verified commit URL.
4. **Submit to the official project.** Run [`dx submit`](../commands/submit/SKILL.md) with the verified personal revision. It opens or reuses a single issue on `xiabin/DesignX` for all eligible additions. Use the pinned root URL and list the eligible template IDs in the opening post. Reuse the published files.

For a maintainer merging approved items from an existing issue, use [`dx merge`](../commands/merge/SKILL.md).

## Sync official updates to a personal Dataset

When the contributor asks to bring official updates into their personal fork, use [`dx sync-upstream`](../commands/sync-upstream/SKILL.md) to merge the catalog and search index from official `master` into the personal Dataset.

## ModelScope Dataset Upload Format

The complete catalog, ZIP, preview, operation log and browse-index schemas are in the [upload format](../commands/push/references/dataset-format.md).

## Choose Template Access on First Use

Use the workspace’s saved access preference for inherited assets. On first use, recommend online, on-demand retrieval. A full asset download can require about 1 TB. [Template access and local caching](../designx-dataset-release/references/protocol.md#template-access)

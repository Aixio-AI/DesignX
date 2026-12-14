---
name: ms-sync-upstream
description: ModelScope (魔搭). Use for dx sync-upstream or a request to bring new official DesignX records from xiabin/DesignX master into a personal DesignX-dev Dataset.
---

# dx sync-upstream

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Use the personal preview and explicit remote approval from SyncLocalFromOfficial when supplied. When invoked directly, preview the exact personal target and changes and wait for explicit approval. An update targets only an existing Dataset.

Run `python dx --platform ms sync-upstream` in the DesignX checkout using the contributor’s existing ModelScope login. It merges updates from `xiabin/DesignX` on `master` into the root of `<signed-in-user>/DesignX-dev` on `master`. It takes `catalog.json` and `search-index.sqlite3` from the public official Dataset. The fork’s author `operations.json` stays byte-for-byte unchanged. Official approval and merge history lives in the private review Dataset. Newly inherited templates point to their pinned asset source. Template bundles and previews are retrieved separately on demand. The official catalog and index can also be synchronized directly into the local workspace with `dx sync-local`. To bring a personal Dataset’s author records into the workspace, use `dx pull`. [Official-to-local workflow](../../SyncLocalFromOfficial/SKILL.md) · [Personal pull](../pull/SKILL.md)

If the contributor needs to sign in, follow the [ModelScope access-token login](../SKILL.md#sign-in-to-modelscope).

```text
python dx --platform ms sync-upstream --dry-run
```

After approval, use the exact personal repository and both full revisions from the preview.

```text
python dx --platform ms sync-upstream --repo "PERSONAL_REPO" --expected-upstream "OFFICIAL_SHA" --expected-head "PERSONAL_SHA"
```

For a missing personal Dataset, report it and skip the remote update. Creation through [dx push](../push/SKILL.md) or [dx fork](../fork/SKILL.md) requires a separate request. For an existing fork, the command pins both repositories and identifies the official revision previously integrated. For a legacy import whose baseline cannot be established automatically, supply the verified full official commit SHA with `--base-revision`.

The three-way merge uses the catalog and index at the last integrated official revision, the new official revision and the personal head. It preserves personal additions and reports incompatible template edits before publishing. The commit records the integrated official SHA and updates the changed public records at the expected personal branch head. Readback verifies the catalog, index and unchanged author log. A repeated sync with the same upstream revision is a no-op. If a branch changes, preview again and seek fresh approval. Return the two revisions, changed filenames and any conflicts from the command output.

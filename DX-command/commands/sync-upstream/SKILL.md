---
name: sync-upstream
description: Use for dx sync-upstream or a request to bring new official DesignX records from xiabs/DesignX main into a personal DesignX-dev Dataset.
---

# dx sync-upstream

Run `./dx sync-upstream` in the DesignX checkout using the contributor’s existing Hugging Face login. It merges updates from `xiabs/DesignX` on `main` into the root of `<signed-in-user>/DesignX-dev` on `main`. It takes `catalog.json` and `search-index.sqlite3` from the public official Dataset. The fork’s author `operations.json` stays byte-for-byte unchanged. Official approval and merge history lives in the private review Dataset. Newly inherited templates point to their pinned asset source. Template bundles and previews are retrieved separately on demand. The official catalog and index can also be synchronized directly into the local workspace with `dx sync-local`. To bring a personal Dataset’s author records into the workspace, use `dx pull`. [Official-to-local workflow](../../SyncLocalFromOfficial/SKILL.md) · [Personal pull](../pull/SKILL.md)

If the contributor needs to sign in, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face).

```bash
./dx sync-upstream
./dx sync-upstream --dry-run
./dx sync-upstream --repo my-account/my-design-library
```

For a missing personal Dataset, initialize it with [dx push](../push/SKILL.md) when the local workspace already has the three valid author records, or use [dx fork](../fork/SKILL.md) to seed it from official `main`. For an existing fork, the command pins both repositories and identifies the official revision previously integrated. For a legacy import whose baseline cannot be established automatically, supply the verified full official commit SHA with `--base-revision`.

The three-way merge uses the catalog and index at the last integrated official revision, the new official revision and the personal head. It preserves personal additions and reports incompatible template edits before publishing. The commit records the integrated official SHA and updates the changed public records at the expected personal branch head. Readback verifies the catalog, index and unchanged author log. A repeated sync with the same upstream revision is a no-op. If a concurrent writer moves the personal branch, rerun on the new head. Return the two revisions, changed filenames and any conflicts from the command output.

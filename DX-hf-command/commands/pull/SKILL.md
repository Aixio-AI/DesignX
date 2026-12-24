---
name: pull
description: Use for dx pull or a request to merge a personal DesignX Dataset’s catalog, operation log, and search index into a local workspace.
---

# dx pull

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Run `python dx --platform hf pull` from the DesignX checkout. It reads `catalog.json`, `operations.json`, and `search-index.sqlite3` from one commit of the personal Dataset and merges them into the local library. The default workspace is the checkout containing the command.

Use `--repo` for a specified Dataset ID or Dataset tree URL and `--directory` for another workspace. Otherwise the command uses the workspace’s confirmed `.designx/huggingface/repo.json` when present, then the signed-in account’s `<username>/DesignX-dev`. For a public personal Dataset, an explicit `--repo` also works anonymously. If a private Dataset or account lookup requires sign-in, follow the [Hugging Face access-token login](../SKILL.md#sign-in-to-hugging-face).

```text
python dx --platform hf pull
python dx --platform hf pull --repo alice/DesignX-dev --directory ./workspace
```

An empty workspace receives the three remote records. In an existing workspace, compare the logs against the common baseline. Match events by their stable `event_id`. For legacy copies without an ID, use the operation data and its occurrence in the template history. Keep the verified remote record for a shared event, including its recorded `timestamp` (operation time) and `published_at` (first publication to that destination). Keep unpublished local additions and their original times. An addition after a deletion is a separate event. Leave unknown legacy times absent.

Local-only batches follow new remote batches. The command merges template paths, classifications and index documents by template ID and verifies the search index against the final catalog bytes. A pending re-add after a remote deletion restores the local catalog path and search document, even when both match the old baseline. Before installing the merged files, check each affected template against its final operation.

For a source conflict, report the affected ID or field and both pinned repository paths and revisions. Compare the full ZIP contents, including the template path and instructions. Matching reference images alone do not establish that two revisions are interchangeable. If the archives agree, use the verified remote source in a staging copy of the local catalog, update the SQLite `catalog_sha256` header and retry the pull there. If they differ, preserve both copies until the contributor selects the revision to retain.

Report the personal source revision and the operation differences returned by the command. On a conflicting edit, deletion or incompatible history, report the affected record or template. The workspace keeps its previous records until a consistent merge succeeds. A successful pull records the remote commit in `.designx/sync-base.json`. Use [dx push](../push/SKILL.md) when the user asks to publish local template changes, their assets, and the resulting records to the personal Dataset.

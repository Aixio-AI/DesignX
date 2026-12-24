---
name: ms-pull
description: ModelScope. Use for dx pull or a request to merge a personal DesignX Dataset’s catalog, operation log, and search index into a local workspace.
---

# dx pull

For every reply, use the user's requested reply language or their current [conversation language](../../../skills/designx/SKILL.md#conversation-language). Follow the [host capabilities](../../../skills/designx/SKILL.md#host-capabilities) for execution and approvals.

Run `python dx --platform ms pull` from the DesignX checkout. It reads `catalog.json`, `operations.json`, and `search-index.sqlite3` from one commit of the personal Dataset and merges them into the local library. The default workspace is the checkout containing the command.

Use `--repo` for a specified Dataset ID or Dataset tree URL and `--directory` for another workspace. Otherwise the command uses the workspace’s confirmed `.designx/modelscope/repo.json` when present, then the signed-in account’s `<username>/DesignX-dev`. For a public personal Dataset, an explicit `--repo` also works anonymously. If a private Dataset or account lookup requires sign-in, follow the [ModelScope access-token login](../SKILL.md#sign-in-to-modelscope).

```text
python dx --platform ms pull
python dx --platform ms pull --repo alice/DesignX-dev --directory ./workspace
```

An empty workspace receives the three remote records. In an existing workspace, compare the logs against the common baseline. Match events by their stable `event_id`. For legacy copies without an ID, use the operation data and its occurrence in the template history. Keep the verified remote record for a shared event, including its recorded `timestamp` (operation time) and `published_at` (first publication to that destination). Keep unpublished local additions and their original times. An addition after a deletion is a separate event. Leave unknown legacy times absent.

Local-only batches follow new remote batches. The command merges template paths, classifications and index documents by template ID and verifies the search index against the final catalog bytes. A pending re-add after a remote deletion restores the local catalog path and search document, even when both match the old baseline. Before installing the merged files, check each affected template against its final operation.

When two revisions of the same source conflict for a template, the pull can reuse the remote pin if the catalog path, classification and search document agree and both complete archives have the same verified SHA-256. This check uses the official Dataset or the chosen personal Dataset at its selected folder. For each pinned revision the local cache under `.designx-cache/modelscope/<revision>/<folder>/` must contain `browse/templates.json` and `bundles/<template-id>.zip`. The check reads only those local files.

If either copy is missing, invalid or different, report the affected ID or field and both pinned sources. Preserve the workspace. Obtain the corresponding indexes and ZIPs from the pinned revisions before retrying. If the archives differ, keep both copies until the contributor selects the revision to retain.

Report the personal source revision and the operation differences returned by the command. On a conflicting edit, deletion or incompatible history, report the affected record or template. The workspace keeps its previous records until a consistent merge succeeds. A successful pull records the remote commit in `.designx/sync-base.json`. Use [dx push](../push/SKILL.md) when the user asks to publish local template changes, their assets, and the resulting records to the personal Dataset.

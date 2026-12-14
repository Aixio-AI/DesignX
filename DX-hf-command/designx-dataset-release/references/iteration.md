# AI Iteration and Handoff

## Run an Iteration

For a publication request with a valid local catalog, search index, and author log, push the current workspace with its already archived templates. Apply the iteration steps below when the user requests changes to the library. [Publishing a release](protocol.md#publishing-a-release)

1. **Open the working records.** Continue the author's existing catalog, search index, and operation history. To establish a new working copy, use the explicitly provided record or the selected Hugging Face source at a fixed revision. Save the origin information for inherited items. [Source and catalog](protocol.md#source-and-catalog)
2. **Choose template access when the change needs template assets.** On first use, ask whether the user wants a faster local copy that takes up disk space or on-demand use that fetches only selected templates. Apply an explicit choice and save it in `.designx/access.json`. Reuse a saved setting in later sessions. In on-demand mode, use the catalog to identify the template, then fetch its exact files or directory from the recorded Hugging Face source and revision, reusing matching cached files. [Template access](protocol.md#template-access)
3. **Apply the requested changes.** For an addition, identify the template, confirm its source, save its files under the author's local `items/<type>/<template_id>/` folder, and add that path to the working catalog. For a deletion, keep the previous catalog path for the operation log and remove the selected entry from the author's catalog. Change stored assets only when the user requests that action in their own workspace. [Record format](protocol.md#record-format)
4. **Check the records.** Validate the catalog, item IDs, and paths. Compare the edits with the user's scope. For assets that were opened, verify the recorded hashes or run the requested visual checks. Record each applied change in the operation document with its UTC `timestamp` and verify that the catalog and log agree. [Operation format](file-formats.md#operationsjson)
5. **Hand off or publish.** Report the baseline, updated files, added and removed item IDs, validation performed, and any source links needed later. When authorized, publish the new author template folders and changed records together to the author's Dataset. Keep the local preference and cache in the workspace. If a pending write conflicts with an updated destination, reread the affected records and resolve the conflict before publishing. [Publishing a release](protocol.md#publishing-a-release)

## Optional Formal Release Checks

Use the existing local helpers when working with a Dataset that already has full inventories and release records. `diff` compares two inventories and estimates download bytes. `check` verifies the candidate's release records and required checks. Omit `--before` for a first release. Keep any handoff with the relevant revision and record unresolved checks so another agent can resume.

```text
python DX-hf-command/designx-dataset-release/scripts/iteration.py diff candidate/inventory.jsonl --before baseline/inventory.jsonl --output candidate/changes.jsonl
python DX-hf-command/designx-dataset-release/scripts/iteration.py check candidate --before baseline/inventory.jsonl
```

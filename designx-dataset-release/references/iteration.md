# AI Iteration and Handoff

## Run an Iteration

1. **Open the working records.** Use the author's Hugging Face link when supplied and default to `xiabs/DesignX` otherwise. Continue the author's existing catalog and operation history. For a new working copy, fetch the selected source's `catalog.json` at a fixed revision, or use the explicitly provided record. Save the origin information for inherited items. [Source and catalog](protocol.md#source-and-catalog)
2. **Choose template access.** On first use, ask whether the user wants a faster local copy that takes up disk space or on-demand use that fetches only selected templates. Apply an explicit choice and save it in `.designx/access.json`. Reuse a saved setting in later sessions. In on-demand mode, use the catalog to identify the template, then fetch its exact files or directory from the recorded Hugging Face source and revision, reusing matching cached files. [Template access](protocol.md#template-access)
3. **Apply the requested changes.** For an addition, identify the template, confirm its source, save its files under the author's local `items/<type>/<template_id>/` folder, and add that path to the working catalog. For a deletion, remove the selected entry from the author's catalog and record its ID in the author's operation history. Change stored assets only when the user requests that action in their own workspace. [Record format](protocol.md#record-format)
4. **Check the records.** Validate the catalog, item IDs, and paths. Compare the edits with the user's scope. For assets that were opened, verify the recorded hashes or run the requested visual checks. Update the author's catalog and operation document with the applied changes.
5. **Hand off or publish.** Report the baseline, updated files, added and removed item IDs, validation performed, and any source links needed later. When authorized, publish the new author template folders and changed records together to the author's Dataset. Keep the local preference and cache in the workspace. If a pending write conflicts with an updated destination, reread the affected records and resolve the conflict before publishing. [Publishing a release](protocol.md#publishing-a-release)

## Optional Formal Release Checks

Use the existing local helpers when working with a Dataset that already has full inventories and release records. `diff` compares two inventories and estimates download bytes. `check` verifies the candidate's release records and required checks. Omit `--before` for a first release. Keep any handoff with the relevant revision and record unresolved checks so another agent can resume.

```bash
python3 scripts/iteration.py diff candidate/inventory.jsonl --before baseline/inventory.jsonl --output candidate/changes.jsonl
python3 scripts/iteration.py check candidate --before baseline/inventory.jsonl
```

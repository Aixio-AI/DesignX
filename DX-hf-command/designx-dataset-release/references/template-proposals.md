# Review DesignX template submissions

An author maintains their own catalog and operation document. If they choose to offer changes to DesignX, they submit the pinned personal Dataset root URL and eligible template IDs to the [DesignX Discussions](https://huggingface.co/datasets/AIXIO/DesignX/discussions). The maintainer reads the author's records and selects changes for a separate official release of `AIXIO/DesignX`.

For `dx merge` on the official bundle Dataset, follow the [merge Skill](../../commands/merge/SKILL.md) for maintainer approval and source metadata.

## Read the operation document

1. Open the author link. Resolve a moving branch or tag to its full commit SHA and use that revision for the review. Keep the revision used for a preview when applying the maintainer's selection.
2. Use the document named by the author when available. Otherwise check for `operations.json` in the linked folder and then at the Dataset root. Existing authors may use `operations.md`, `operations.jsonl`, or `.designx/operations.jsonl`. Use their recorded format when the intended operations and targets are clear. If more than one document could apply, identify the ambiguity. [Operation format](file-formats.md#operationsjson)
3. Review only the listed operations against the current official release. For an addition, locate the original template entry and its assets at the reviewed revision. Verify provenance, license, ordered image files, and duplicates. For a deletion, resolve the exact official item, compare it with the relevant baseline, and flag a conflict if the target has changed. Show proposed additions, deletions, and conflicts before applying the selected changes.

For a submission review, fetch the operation document and the exact assets needed to review or apply the selected changes. The workspace's local-library choice applies to its selected library. [Template access modes](protocol.md#template-access)

## Template identifiers and hashes

Keep the archive layout `items/<type>/<item_id>/`. Type folders use lowercase letters and hyphens. An item normally stores its reference images under `assets/`. In `items/metadata.jsonl`, `file_name` and `file_names` are relative to `items/`.

The maintainer computes each image's full SHA-256 from the file bytes. In page order, put those hashes into `{"images":[...],"schema":"designx-assets-v1"}`, serialize as compact UTF-8 JSON with sorted object keys, and hash the resulting bytes. The official item ID is `tpl-` followed by the first 20 lowercase hexadecimal characters of that asset SHA-256. Preserve the author's item ID in provenance. Recompute a full digest when an old ID or hash algorithm is ambiguous.

Use individual image hashes to find exact image duplicates. Use the full asset digest to compare entire ordered templates. A shared short prefix with different full asset digests is a conflict. Resized, cropped, or re-encoded images may need a visual comparison. A change to the ordered images creates a new asset identity. A taxonomy-only change can retain the item ID.

## Apply the maintainer's selection

Stage only the selected operations. Preserve the source repository, source item, reviewed commit, and license for each addition. If a proposed add matches an existing item ID, distinguish an already present asset from a prefix conflict. When removing an item, remove a shared file only after checking the remaining index references.

For the official Dataset, publish and verify the shards, then bind and publish the root indexes. After verifying the final root commit, record the applied entries and the maintainer’s chosen effective merge instant in the private review store. [Bundle merge workflow](../../commands/merge/SKILL.md#apply-an-authorized-merge)

For a separate destination using the formal release ledger, read its current release from `.designx/latest.json` and confirm it agrees with the reviewed state. Include the selected asset changes, `items/metadata.jsonl`, and `.designx/operations.jsonl` in a guarded commit. If the destination also uses root `operations.json`, append the matching applied entries in that same commit. Follow the release protocol to verify and publish the result. When requested, reply with the applied operations, any conflicts, and the official version and SHA. [Release protocol](protocol.md#publishing-a-release)

The formal applied log records the stable event ID, item ID, action, complete before and after rows, image hashes, publication version, source provenance, and each new event's UTC `timestamp`. Use the same maintainer-selected effective instant as the root operation log for the same change. A prior event with the same content is already applied. A repeated event ID with changed content requires a new review. Replay the applied log from the known initial inventory to verify the current index.

## Optional maintainer tools

`scripts/templates.py hash` computes image hashes and the official item ID. `replay` rebuilds the active item index from the applied log. The maintainer may normalize a reviewed operation document into a private `proposal.json` for the local `plan` command. The normalized proposal contains the source repo and revision, target baseline, and operations in the schema validated by `load_proposal` in the script. This is a local input to the tool.

```text
python DX-hf-command/designx-dataset-release/scripts/templates.py hash --root author-dataset items/poster/example/assets/001.png
python DX-hf-command/designx-dataset-release/scripts/templates.py plan proposal.json --select add-01 --base-items base/metadata.jsonl --base-inventory base/inventory.jsonl --current-items current/metadata.jsonl --current-inventory current/inventory.jsonl --ledger current/operations.jsonl
python DX-hf-command/designx-dataset-release/scripts/templates.py replay current/operations.jsonl
```

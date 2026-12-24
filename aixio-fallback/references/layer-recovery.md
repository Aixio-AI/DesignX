# Recover a layered PowerPoint deck

Use the [project and job checks](../SKILL.md#recover-editable-powerpoint-slides) first. Prefer a verified deck, then completed layers. A new cut needs an authorized request. Commands below run from the DesignX checkout. Use the checkout interpreter. The checker uses the standard library. Packing requires Pillow and python-pptx.

```text
python -m pip install -r aixio-fallback/requirements.txt
python -B aixio-fallback/scripts/check_pptx.py result.pptx --pages 2
```

## Pack existing MCP results offline

Use only verified successful jobs. Save the returned image bytes in the page folder. Build a trusted page JSON for each input in the original order. Preserve the reported output size and [Aixio Layer](https://aixio.app/api/openapi.json) fields. Normalize actual project geometry into output pixels and use a relative `path` for each downloaded image. Never infer missing coordinates or fabricate successful results. Preserve the fallback and count fields when present. For example, a page containing a background image and a live title can have this structure.

```json
{
  "width": 1280,
  "height": 720,
  "state": "succeeded",
  "decomposition": {"fallback": false, "total_layer_count": 2},
  "layers": [
    {"kind": "image", "path": "background.png", "z_index": 0,
     "position": {"left": 0, "top": 0, "width": 1280, "height": 720}},
    {"kind": "text", "text": "Title", "text_unit_px": 48, "z_index": 1,
     "position": {"left": 64, "top": 48, "width": 900, "height": 72},
     "layer": {"fontFamily": "Aptos", "color": "#172A44"}}
  ]
}
```

```text
python -B aixio-fallback/scripts/pack_layers.py work/01/page.json work/02/page.json --output result.pptx
```

Local packing never follows URLs. It embeds PNG, JPEG and converted WebP images, creates editable text boxes, orders objects by ascending `z_index` and fits each page inside the first page's aspect ratio. Check fonts, styles, OCR, clipping, orientation and image alignment in PowerPoint. Complex fills, custom fonts and nested styles may differ. The checker verifies structure and counts, including a minimum of two objects per recovered page. Inspect visual quality separately. Keep existing outputs intact by choosing a new destination.

## Optional direct Aixio REST route

Use this for a new, explicitly authorized standalone conversion when no usable MCP path exists. Check that no previous request is unresolved. Never automatically repeat a failed MCP job here. This route uses the [Aixio media API](https://aixio.app/api/llms.txt) and does not create or modify a Studio deck. It needs `AIXIO_API_KEY` in the execution environment. Never paste secrets into chat or use the MCP OAuth token as the key.

1. Check the model and price before any upload. Confirm the files and approved scope. If needed, create a private working folder outside version control. Use one new receipt path for each approved page. Keep receipts private as they contain the owned source pointer and exact request. Never edit a receipt or use an untrusted one.

   ```text
   python -B aixio-fallback/scripts/layer_job.py check
   ```

2. After approval, call `start` once for each ready page. It uses the uploaded file's `source_url` directly, skips project file import, and stores the input and key before the generation POST. The local transfer limit is 32 MiB per file or response. Signed transfers require HTTPS on Aixio or Supabase storage and never use API credentials.

   ```text
   python -B aixio-fallback/scripts/layer_job.py start page01.png work/01.json --approved
   ```

3. Track each ID at the returned `poll_after_seconds` interval. Honor any HTTP retry delay. Use `status` after a timeout with a known ID. A failed or cancelled job is terminal. A successful job with unusable layers requires inspection. Keep the job ID and report the incomplete page.

   ```text
   python -B aixio-fallback/scripts/layer_job.py status work/01.json
   ```

   For a lost generation POST response or a documented transient HTTP error, use `python -B aixio-fallback/scripts/layer_job.py replay work/01.json --approved` only if the receipt is still `submitting` without an ID. Honor the retry delay. It sends the identical body and key within the approved scope. Never retry an input rejection by changing the body or key automatically.

4. Pack the receipts in original order after all pages succeed. This performs GET requests to refresh each result and fetch its images. It never submits a generation. Retry a download failure with the same receipts.

   ```text
   python -B aixio-fallback/scripts/pack_layers.py --rest work/01.json work/02.json --output result.pptx
   ```

## Platform integration checks

These changes require the hosted MCP implementation. Use a non-billable staging worker and queue for integration tests.

| Boundary | Provider change | Regression check |
| --- | --- | --- |
| Upload to project | Return a documented typed image handle after verifying upload ownership and completion. Resolve that handle in `files_save_image` under the same actor and project permissions. Keep library IDs, image IDs and URLs distinct. | PUT a fixture, save by the returned handle, read back the project path and compare image content. Deny foreign, invalid and incomplete uploads. |
| Submission to worker | Propagate a correlation ID through page resolution, rendering, input fetch, dispatch, queue acknowledgement and worker completion. Persist the mapping between platform job and downstream receipt. Track acceptance and acknowledgement separately. | Inject failures before dispatch, after dispatch and after queue acknowledgement. Verify stage-specific errors, at most one job per key, charge reconciliation and recovery of a lost response without a second submission. |
| Export | Publish capabilities per project kind from the same implementation that validates export. Only advertise PPTX where the exporter can produce a real layered deck. | Check every advertised combination. Validate MIME, OOXML, slide order, embedded media and editable text. Reject unsupported formats before expensive work. |

Log the UTC timestamp, project and job IDs, stage, request correlation ID, target queue, attempt number, sanitized status and downstream ID. Omit signed URLs, credentials and media contents. Absence from one queue alone cannot locate a dispatch failure.

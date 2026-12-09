#!/usr/bin/env python3
"""Render an offline DesignX submission review, or verify its exported selection."""

import argparse
import base64
import html
import json
import re
from pathlib import Path, PurePosixPath


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_manifest(path):
    manifest = read_json(path)
    if not isinstance(manifest, dict):
        raise ValueError("The review manifest must be a JSON object.")
    discussion = manifest.get("discussion_url")
    revision = manifest.get("source_revision")
    templates = manifest.get("templates")
    if not isinstance(discussion, str) or not discussion.strip():
        raise ValueError("The review manifest is missing its discussion URL.")
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("The source revision must be a full 40-character commit SHA.")
    if not isinstance(templates, list):
        raise ValueError("The review manifest must contain a templates list.")

    seen = set()
    for template in templates:
        if not isinstance(template, dict):
            raise ValueError("Every template must be a JSON object.")
        template_id = template.get("id")
        if not isinstance(template_id, str) or not re.fullmatch(r"tpl-[0-9a-f]{20}", template_id):
            raise ValueError("Every template needs a valid DesignX template ID.")
        if template_id in seen:
            raise ValueError(f"Duplicate template ID: {template_id}")
        seen.add(template_id)

        title = template.get("title")
        issue = template.get("issue", "")
        if not isinstance(title, str) or not title.strip() or not isinstance(issue, str):
            raise ValueError(f"Invalid title or issue for {template_id}.")
        facets = template.get("classification")
        paths = template.get("images")
        if not isinstance(facets, list) or not all(isinstance(label, str) and label.strip() for label in facets):
            raise ValueError(f"Invalid classification for {template_id}.")
        if len(facets) != 7 and (facets or not issue.strip()):
            raise ValueError(f"Expected seven classification facets for {template_id}.")
        if not isinstance(paths, list) or not all(isinstance(name, str) and name for name in paths):
            raise ValueError(f"Invalid image list for {template_id}.")
        if not issue.strip() and not paths:
            raise ValueError(f"The selectable template {template_id} is missing its reference images.")
    return manifest


def validate_ids(values, field, allowed):
    if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
        raise ValueError(f"{field} must be a list of template IDs.")
    ids = set(values)
    if len(ids) != len(values):
        raise ValueError(f"{field} contains duplicate template IDs.")
    if not ids <= allowed:
        raise ValueError(f"Unknown or blocked template IDs: {', '.join(sorted(ids - allowed))}")
    return ids


def validate_selection(manifest, selection):
    if not isinstance(selection, dict):
        raise ValueError("The exported selection must be a JSON object.")
    for field in ("discussion_url", "source_revision"):
        if selection.get(field) != manifest[field]:
            raise ValueError(f"The selection does not match the current {field}.")

    allowed = [template["id"] for template in manifest["templates"] if not template.get("issue", "").strip()]
    allowed_ids = set(allowed)
    accepted = validate_ids(selection.get("selected_ids"), "selected_ids", allowed_ids)
    rejected = validate_ids(selection.get("rejected_ids", []), "rejected_ids", allowed_ids)
    if accepted & rejected:
        raise ValueError("Each template can have only one review decision.")

    reasons = selection.get("reasons", {})
    if not isinstance(reasons, dict) or not all(isinstance(reason, str) for reason in reasons.values()):
        raise ValueError("reasons must map template IDs to text.")
    if not reasons.keys() <= accepted | rejected:
        raise ValueError("Reasons can only be supplied for accepted or rejected templates.")

    result = {
        "discussion_url": manifest["discussion_url"],
        "source_revision": manifest["source_revision"],
        "selected_ids": [item for item in allowed if item in accepted],
    }
    if "rejected_ids" in selection:
        result["rejected_ids"] = [item for item in allowed if item in rejected]
    saved_reasons = {item: reasons[item].strip() for item in allowed if item in reasons and reasons[item].strip()}
    if saved_reasons:
        result["reasons"] = saved_reasons
    return result


def image_uri(root, filename):
    path = PurePosixPath(filename)
    if path.is_absolute() or not path.parts or ".." in path.parts or "\\" in filename:
        raise ValueError(f"Expected a staging-relative image path: {filename!r}")
    source = root.joinpath(*path.parts).resolve()
    if not source.is_relative_to(root):
        raise ValueError(f"Image path points outside the staging directory: {filename!r}")
    if not source.is_file():
        raise ValueError(f"Missing reference image: {filename!r}")
    data = source.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        media_type = "png"
    elif data.startswith(b"\xff\xd8\xff"):
        media_type = "jpeg"
    elif data.startswith((b"GIF87a", b"GIF89a")):
        media_type = "gif"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        media_type = "webp"
    else:
        raise ValueError(f"Expected a PNG, JPEG, GIF, or WebP reference image: {filename!r}")
    return f"data:image/{media_type};base64," + base64.b64encode(data).decode("ascii")


def render_template(template, root):
    template_id = template["id"]
    title = html.escape(template["title"])
    issue = template.get("issue", "").strip()
    facets = " → ".join(html.escape(label) for label in template["classification"])
    pages = []
    for number, filename in enumerate(template["images"], 1):
        source = image_uri(root, filename)
        pages.append(f'''<button type="button" class="page" aria-label="查看 {title} 第 {number} 张原图">
  <img src="{source}" alt="{title} 第 {number} 张参考图" loading="lazy"><span>第 {number} 张 · 查看原图</span>
</button>''')
    issue_note = f'<p class="issue">本轮不可选 · {html.escape(issue)}</p>' if issue else ""
    decision = "" if issue else f'''<label class="decision">审核结果
      <select data-template-id="{template_id}">
        <option value="">未审核</option><option value="accepted">接受</option><option value="rejected">拒绝</option>
      </select></label>'''
    reason = "" if issue else '<label class="reason" hidden>理由（选填）<textarea rows="2"></textarea></label>'
    return f'''<article>
  <div class="card-header"><div><h2>{title}</h2><code>{template_id}</code></div>
    {decision}</div>
  <p class="facets">{facets}</p>
  {issue_note}
  <div class="pages">{''.join(pages)}</div>
  {reason}
</article>'''


def write_gallery(manifest, root, output):
    discussion = html.escape(manifest["discussion_url"], quote=True)
    revision = manifest["source_revision"]
    cards = "\n".join(render_template(template, root) for template in manifest["templates"])
    if not cards:
        cards = "<p>这次投稿没有待审的新增模板。</p>"
    output.write_text(f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>DesignX 投稿审核</title><style>{STYLE}</style></head>
<body data-discussion="{discussion}" data-revision="{revision}">
<main>
  <header><h1>DesignX 投稿审核</h1>
    <p class="origin">{discussion}<br><code>{revision}</code></p>
    <p>点击图片查看原图。每组模板可标记接受或拒绝，理由可以留空。完成后导出审核结果。</p>
    <div class="actions"><output aria-live="polite"></output>
      <button type="button" id="export">导出审核结果</button></div>
  </header>
  <section class="cards" aria-label="待审模板">{cards}</section>
</main>
<dialog id="preview" aria-label="参考原图"><button type="button">关闭</button><img alt=""></dialog>
<script>{SCRIPT}</script></body></html>
''', encoding="utf-8")


STYLE = """
:root { color-scheme: light; font: 16px/1.55 system-ui, sans-serif; color: #18251f; background: #f5f7f4; }
* { box-sizing: border-box; }
body { margin: 0; }
main { width: min(1220px, calc(100% - 32px)); margin: 36px auto 64px; }
h1 { margin: 0 0 6px; font-size: clamp(1.7rem, 4vw, 2.4rem); }
h2 { margin: 0 0 3px; font-size: 1.17rem; line-height: 1.3; }
p { margin: 8px 0; }
button, label, select, textarea { font: inherit; }
.origin, .facets, code, .page span { color: #526158; }
.origin, .facets, code { overflow-wrap: anywhere; }
.origin { font-size: .875rem; }
.actions { display: flex; gap: 12px; align-items: center; margin: 18px 0 24px; }
#export, dialog button { border: 0; border-radius: 8px; padding: 8px 14px; background: #164936; color: white; cursor: pointer; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 365px), 1fr)); gap: 16px; align-items: start; }
article { min-width: 0; padding: 16px; background: white; border: 1px solid #dce5de; border-radius: 13px; }
.card-header { display: flex; justify-content: space-between; align-items: start; gap: 12px; }
.decision { display: grid; gap: 4px; flex: none; font-size: .875rem; }
.decision select, .reason textarea { border: 1px solid #b7c8bc; border-radius: 6px; padding: 5px 7px; color: inherit; background: white; }
.reason:not([hidden]) { display: grid; gap: 4px; margin-top: 12px; font-size: .875rem; }
.reason textarea { width: 100%; resize: vertical; }
.issue { padding: 7px 9px; background: #f9eee1; border-radius: 7px; }
.facets { font-size: .9rem; }
.pages { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 8px; }
.page { padding: 0; display: grid; gap: 4px; border: 1px solid #e0e6e1; border-radius: 8px; overflow: hidden; background: #f5f7f4; cursor: zoom-in; }
.page img { display: block; width: 100%; height: 190px; object-fit: contain; }
.page span { padding: 0 4px 4px; font-size: .83rem; }
:focus-visible { outline: 3px solid #278562; outline-offset: 3px; }
dialog { max-width: calc(100% - 20px); max-height: calc(100% - 20px); border: 0; border-radius: 9px; padding: 10px; }
dialog::backdrop { background: #13241bcc; }
dialog button { display: block; margin-left: auto; margin-bottom: 8px; }
dialog img { display: block; max-width: calc(100vw - 45px); max-height: calc(100vh - 85px); object-fit: contain; }
"""


SCRIPT = """
const controls = Array.from(document.querySelectorAll('select[data-template-id]'), select => {
  const reason = select.closest('article').querySelector('.reason');
  return {select, reason, input: reason.querySelector('textarea')};
});
const count = document.querySelector('output');
function updateCount() {
  const accepted = controls.filter(({select}) => select.value === 'accepted').length;
  const rejected = controls.filter(({select}) => select.value === 'rejected').length;
  count.textContent = `接受 ${accepted} 项 · 拒绝 ${rejected} 项 · 未审核 ${controls.length - accepted - rejected} 项`;
}
for (const {select, reason, input} of controls) {
  select.value = '';
  input.value = '';
  select.addEventListener('change', () => {
    reason.hidden = !select.value;
    updateCount();
  });
}
updateCount();
document.getElementById('export').addEventListener('click', () => {
  const selection = {
    discussion_url: document.body.dataset.discussion,
    source_revision: document.body.dataset.revision,
    selected_ids: [],
    rejected_ids: []
  };
  const reasons = {};
  for (const {select, input} of controls) {
    if (!select.value) continue;
    const id = select.dataset.templateId;
    const ids = select.value === 'accepted' ? selection.selected_ids : selection.rejected_ids;
    ids.push(id);
    const reason = input.value.trim();
    if (reason) reasons[id] = reason;
  }
  if (Object.keys(reasons).length) selection.reasons = reasons;
  const blob = new Blob([JSON.stringify(selection, null, 2) + '\\n'], {type: 'application/json'});
  const href = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = href;
  link.download = `designx-review-${selection.source_revision.slice(0, 12)}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
});
const dialog = document.getElementById('preview');
const fullImage = dialog.querySelector('img');
for (const button of document.querySelectorAll('.page')) {
  button.addEventListener('click', () => {
    const image = button.querySelector('img');
    fullImage.src = image.src;
    fullImage.alt = image.alt;
    dialog.showModal();
  });
}
dialog.querySelector('button').addEventListener('click', () => dialog.close());
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output", type=Path, help="Render an offline HTML review page.")
    mode.add_argument("--selection", type=Path, help="Verify an exported review selection.")
    args = parser.parse_args()
    try:
        manifest = read_manifest(args.manifest)
        if args.output is not None:
            write_gallery(manifest, args.manifest.resolve().parent, args.output)
        else:
            result = validate_selection(manifest, read_json(args.selection))
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

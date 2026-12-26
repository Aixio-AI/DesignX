#!/usr/bin/env python3
"""Open a private DesignX review page or validate a review selection."""

import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path
from string import Template

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'skills' / 'designx' / 'scripts'))
from portable_files import checked_child

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'designx-dataset-release' / 'scripts'))
from fetch_catalog import DEFAULT_SOURCE
from operations import DISCUSSION, matches


ASSETS = Path(__file__).resolve().parent.parent / "assets"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_manifest(path):
    manifest = read_json(path)
    if not isinstance(manifest, dict):
        raise ValueError("The review manifest must be a JSON object.")
    discussion = manifest.get("discussion_url")
    revision = manifest.get("source_revision")
    templates = manifest.get("templates")
    if not matches(discussion, DISCUSSION):
        raise ValueError(f"The review manifest needs a ModelScope {DEFAULT_SOURCE} issue URL.")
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
    source = checked_child(root, filename)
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
        pages.append(f'''<button type="button" class="page" aria-label="第 {number} 张 · 查看原图 · {title}">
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


def render_gallery(manifest, root, *, autosave=False):
    discussion = html.escape(manifest["discussion_url"], quote=True)
    revision = manifest["source_revision"]
    cards = "\n".join(render_template(template, root) for template in manifest["templates"])
    if not cards:
        cards = "<p>这次投稿没有待审的新增模板。</p>"
    connection_policy = " connect-src 'self';" if autosave else ""
    instructions = (
        "审核决定会自动保存在本机。选好后，等页面显示已保存，再在聊天里回复「继续」「continue」或你所用语言的对应表达。"
        if autosave else "点击图片查看原图。可逐项审核，也可选择「全部通过」后再调整。完成后导出审核结果。"
    )
    save_status = (
        '<p id="save-status" role="status">正在读取已保存的审核决定…</p>'
        '<button type="button" id="retry-save" hidden>重试保存</button>'
        '<button type="button" id="reload-selection" hidden>重新载入已保存的决定</button>'
        '<details id="conflict" hidden><summary>冲突时的差异（仅供核对，不随审核结果导出）</summary><ul></ul></details>'
        if autosave else ""
    )
    layout = Template((ASSETS / "review.html").read_text(encoding="utf-8"))
    return layout.substitute(
        cards=cards,
        connection_policy=connection_policy,
        discussion=discussion,
        instructions=instructions,
        official=html.escape(DEFAULT_SOURCE),
        revision=revision,
        save_status=save_status,
        styles=(ASSETS / "review.css").read_text(encoding="utf-8"),
        script=(ASSETS / "review.js").read_text(encoding="utf-8"),
    )


def write_gallery(manifest, root, output):
    output.write_text(render_gallery(manifest, root), encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="Render a static HTML page for offline export.")
    mode.add_argument("--selection", type=Path, help="Verify an exported review selection.")
    mode.add_argument("--start", dest="review_action", action="store_const", const="start",
                      help="Start or reuse the private autosaving review page (default).")
    mode.add_argument("--saved", dest="review_action", action="store_const", const="saved",
                      help="Verify and read locally saved review choices.")
    mode.add_argument("--status", dest="review_action", action="store_const", const="status",
                      help="Check the private review page.")
    mode.add_argument("--stop", dest="review_action", action="store_const", const="stop",
                      help="Stop the private review page.")
    mode.add_argument("--serve", dest="review_action", action="store_const", const="serve", help=argparse.SUPPRESS)
    parser.set_defaults(review_action="start")
    args = parser.parse_args()
    try:
        manifest = read_manifest(args.manifest)
        if args.output is not None:
            write_gallery(manifest, args.manifest.resolve().parent, args.output)
            return
        if args.selection is not None:
            result = validate_selection(manifest, read_json(args.selection))
        else:
            from review_session import ReviewSession

            session = ReviewSession(args.manifest.resolve(), manifest, validate_selection)
            if args.review_action == "serve":
                session.serve(render_gallery(manifest, session.root, autosave=True))
                return
            if args.review_action == "start":
                result = session.start(Path(__file__).resolve())
            elif args.review_action == "stop":
                result = session.stop()
            elif args.review_action == "saved":
                result = session.saved()
            else:
                result = session.status()
        print(json.dumps(result, ensure_ascii=sys.stdout.encoding != 'utf-8', indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

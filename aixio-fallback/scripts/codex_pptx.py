"""Use Codex's configured Aixio MCP connector for one ordered PowerPoint job."""
import argparse
from contextlib import contextmanager
from decimal import Decimal
from hashlib import sha256
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from threading import Timer
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from uuid import UUID, uuid4


TOOLS = ("asset_upload", "images_to_pptx", "pptx_status", "account_info")
HOSTS = {"data.aixio.app", "viftthgtzbttrhnwtkop.supabase.co", "viftthgtzbttrhnwtkop.storage.supabase.co"}
TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


@contextmanager
def connector():
    """Refresh tool discovery without reading tokens, creating a model turn or granting approvals."""
    with subprocess.Popen(["codex", "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        def send(message):
            print(json.dumps({"jsonrpc": "2.0", **message}), file=proc.stdin, flush=True)

        def rpc(method, **params):
            # One outstanding request at a time. Ignore notifications, never auto-approve.
            call_id = str(uuid4())
            send({"id": call_id, "method": method, "params": params})
            for line in proc.stdout:
                msg = json.loads(line)
                if "method" in msg and "id" in msg:
                    raise ValueError("Codex needs interactive approval. Resume in the host.")
                if msg.get("id") == call_id:
                    if "error" in msg:
                        raise ValueError("Codex MCP request failed during " + method)
                    return msg["result"]
            raise ValueError("Codex disconnected. Keep the original receipt.")

        timer = Timer(300, proc.kill)
        timer.start()
        try:
            rpc("initialize", clientInfo={"name": "designx-pptx", "version": "1.0.0"},
                capabilities={"experimentalApi": True})
            send({"method": "initialized"})
            thread = rpc("thread/start", ephemeral=True, cwd=os.getcwd(), sandbox="read-only")["thread"]["id"]
            servers = rpc("mcpServerStatus/list", serverName="aixio", threadId=thread)["data"]
            server = next((s for s in servers if s["name"] == "aixio"), {})
            available = set(server.get("tools") or {}).intersection(TOOLS)

            def call(tool, **args):
                if tool not in available:
                    raise ValueError("Unavailable Aixio MCP tool: " + tool)
                r = rpc("mcpServer/tool/call", server="aixio", threadId=thread, tool=tool, arguments=args)
                data = r.get("structuredContent") or json.loads(next(
                    item["text"] for item in r.get("content", []) if item["type"] == "text"))
                if r.get("isError"):
                    code = (data.get("error") or {}).get("code", "unknown")
                    raise ValueError("Aixio MCP: " + safe_code(code))
                return data

            yield available, call
        finally:
            timer.cancel()
            proc.terminate()


def safe_code(code):
    return code if isinstance(code, str) and re.fullmatch(r"[\w.-]{1,64}", code) else "unknown"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def storage(url, prefix):
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc not in HOSTS or parsed.fragment
            or not parsed.path.startswith("/storage/v1/object/" + prefix)):
        raise ValueError("Unexpected storage destination.")
    return url


def transfer(url, data=None, mime=None, output=None):
    headers = {"Content-Type": mime} if data is not None else {}
    req = Request(url, data=data, headers=headers, method="PUT" if data is not None else "GET")
    try:
        with build_opener(NoRedirect()).open(req, timeout=180) as response:
            if output is not None:
                # Stream the original bytes. Never overwrite an existing file or inspect the deck.
                with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
                    pending = Path(tmp) / "deck.pptx"
                    with pending.open("wb") as stream:
                        shutil.copyfileobj(response, stream)
                    os.link(pending, output)
    except (OSError, HTTPException, ValueError) as exc:
        stage = "Download" if output is not None else "Upload"
        raise ValueError(f"{stage} failed ({getattr(exc, 'code', 'transfer error')}).") from None


def save(path, state, *, new=False):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp) / "receipt.json"
        with open(pending, "x", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as f:
            json.dump(state, f)
        if new:
            os.link(pending, path)
        else:
            pending.replace(path)


def digest(payload):
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def credit_summary(call, credits):
    """Use the live balance and the quoted total for the entire deck."""
    balance = call("account_info")["result"].get("credits")
    if type(balance) not in (int, float) or not Decimal(str(balance)).is_finite():
        raise ValueError(f"Balance unavailable. This deck requires {credits} credits.")
    # Subtract in decimal so fractional balances display without binary rounding noise.
    delta = balance - credits if type(balance) is int else float(Decimal(str(balance)) - credits)
    return {"balance": balance, "credits": credits, "can_afford": delta >= 0,
            "remaining": delta if delta >= 0 else None, "shortfall": max(0, -delta)}


def quote(call, path, images, request):
    if path.exists() or not 1 <= len(images) <= 20:
        raise ValueError("Choose an unused receipt path and 1–20 images.")
    if any(p.suffix.lower() not in TYPES or not p.is_file() for p in images):
        raise ValueError("Select existing PNG, JPEG or WebP files.")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    sources = []
    for index, file in enumerate(images, 1):
        mime = TYPES[file.suffix.lower()]
        data = file.read_bytes()
        upload = call("asset_upload", content_type=mime, request=request)["result"]
        source = storage(upload["upload"], "public/input-images/")
        if urlsplit(source).query:
            raise ValueError("Expected an unsigned upload source.")
        transfer(storage(upload["upload_url"], "upload/sign/input-images/"), data, mime)
        sources.append(source)
        print(json.dumps({"uploaded": index, "total": len(images)}), flush=True)
    q = call("images_to_pptx", images=sources)
    if (q.get("started") is not False or q.get("status") != "needs_confirmation"
            or q.get("pages") != len(images) or type(q.get("credits")) is not int or q["credits"] <= 0):
        raise ValueError("Unexpected quote. No paid submission attempted.")
    payload = {"images": sources, "confirm_credits": q["credits"], "idempotency_key": str(uuid4())}
    save(path, {"state": "quoted", "args": payload, "digest": digest(payload)}, new=True)
    return {"pages": len(images), **credit_summary(call, q["credits"]), "started": False}


def submit(call, path, state, approved, replay):
    expected = "submitting" if replay else "quoted"
    if state.get("id") or state["state"] != expected:
        raise ValueError("Unexpected receipt state. Resume by ID if available.")
    payload = state["args"]
    if (set(payload) != {"images", "confirm_credits", "idempotency_key"} or digest(payload) != state["digest"]
            or not 1 <= len(payload["images"]) <= 20 or approved != payload["confirm_credits"] or approved <= 0):
        raise ValueError("The original request and approved total must match.")
    if not replay:
        funds = credit_summary(call, approved)
        if not funds["can_afford"]:
            raise ValueError(f"Insufficient credits. Balance {funds['balance']}, "
                             f"required {approved}, shortfall {funds['shortfall']}.")
        state["state"] = "submitting"
        save(path, state)
    job = call("images_to_pptx", **payload)
    if job.get("status") == "needs_confirmation":
        state["state"] = "price_changed"
        save(path, state)
        raise ValueError("The quote changed. No job started.")
    receipt = {"id": str(UUID(job["id"])), "state": "accepted", "poll_after_seconds": job.get("poll_after_seconds", 5)}
    save(path, receipt)  # Drop stored upload pointers as soon as an ID is available.
    return receipt


def status(call, state, output):
    job_id = str(UUID(state["id"]))
    job = call("pptx_status", id=job_id)
    phase = job["status"]
    if phase == "succeeded":
        if output.exists() or output.suffix.lower() != ".pptx":
            raise ValueError("Choose a new .pptx path and use status again.")
        url = storage(job["output"]["pptx_url"], "sign/layer-editor-files/")
        transfer(url, output=output)
        return {"status": phase, "file": str(output.resolve())}
    if phase in ("failed", "cancelled"):
        return {"status": phase, "error": safe_code((job.get("error") or {}).get("code"))}
    if phase not in ("queued", "running"):
        raise ValueError("Unknown job state. Keep the receipt.")
    return {"status": phase, "poll_after_seconds": job.get("poll_after_seconds", state.get("poll_after_seconds", 5))}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Discover MCP tools without uploads or charges")
    for action in ("quote", "submit", "replay", "status"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        cmd.add_argument("receipt", type=Path, help="Private local JSON file for this deck")
        if action == "quote":
            cmd.add_argument("images", type=Path, nargs="+")
            cmd.add_argument("--request", required=True)
        elif action == "status":
            cmd.add_argument("--output", type=Path, required=True)
        else:
            cmd.add_argument("--approved-total", type=int, required=True, help="Exact credits approved for this deck")
    args = parser.parse_args()
    with connector() as (available, call):
        if args.action == "check":
            result = {"available": sorted(available), "missing": sorted(set(TOOLS) - available)}
        elif args.action == "quote":
            if set(TOOLS) != available:
                raise ValueError("Missing required connector tools. No upload attempted.")
            result = quote(call, args.receipt, args.images, args.request)
        else:
            state = json.loads(args.receipt.read_text(encoding="utf-8"))
            if args.action == "status":
                result = status(call, state, args.output)
            else:
                result = submit(call, args.receipt, state, args.approved_total, args.action == "replay")
    print(json.dumps(result))
    if result.get("missing") or result.get("status") in ("failed", "cancelled"):
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError, StopIteration) as error:
        message = str(error) if type(error) is ValueError and "://" not in str(error) else "MCP or local file error."
        raise SystemExit(json.dumps({"error": message, "action": "Keep the same receipt."})) from None

"""Aixio REST layer jobs. Only start and replay can make a paid request."""
import argparse
from hashlib import sha256
from http.client import HTTPException
from io import BytesIO
import json
from math import isfinite
import os
from pathlib import Path
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from uuid import UUID, uuid4


API = "https://data.aixio.app/functions/v1/platform-api/v1"
MODEL = "aixio-layer-v1"
LIMIT = 32 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class RequestError(ValueError):
    def __init__(self, code, delay):
        self.code = code
        hint = f" Wait {delay} seconds." if delay.isdecimal() else ""
        super().__init__(f"Aixio HTTP {code}.{hint}")


def transfer(request):
    """Do not expose keys, signed URLs or provider response bodies in diagnostics."""
    try:
        with build_opener(NoRedirect()).open(request, timeout=60) as response:
            data = response.read(LIMIT + 1)
    except HTTPError as exc:
        raise RequestError(exc.code, (exc.headers or {}).get("Retry-After", "")) from None
    except (URLError, OSError, HTTPException, ValueError):
        raise ValueError("Transfer interrupted. Keep the original job state.") from None
    if len(data) > LIMIT:
        raise ValueError("Response exceeds the local 32 MiB limit.")
    return data


def check_origin(url):
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.username is not None or parts.port not in (None, 443)
            or not (parts.hostname or "").endswith((".aixio.app", ".supabase.co"))):
        raise ValueError("Unexpected storage origin. Verify the provider before transferring.")


def storage(url, data=None, mime=None):
    """Signed storage transfers never receive the REST key."""
    check_origin(url)
    headers = {"Content-Type": mime} if data is not None else {}
    return transfer(Request(url, data=data, headers=headers, method="PUT" if data is not None else "GET"))


def api(path, body=None, key=None):
    token = os.environ.get("AIXIO_API_KEY", "").strip()
    if not token:
        raise ValueError("Aixio REST requires AIXIO_API_KEY. MCP sign-in is separate.")
    if not token.isascii() or not token.isprintable() or " " in token:
        raise ValueError("Invalid AIXIO_API_KEY format.")
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    if key:
        headers["Idempotency-Key"] = key
    raw = transfer(Request(API + path, headers=headers,
                           data=None if body is None else json.dumps(body).encode()))
    result = json.loads(raw)
    if not isinstance(result, dict):
        raise ValueError("Expected an Aixio JSON object.")
    return result


def check():
    # Confirm the local packer can load before authorizing an upload.
    from layers_to_pptx import build_pptx  # noqa: F401

    for model in api("/models")["data"]:
        if model["id"] == MODEL and model["kind"] == "image":
            return {"model": MODEL, "pricing": model.get("pricing")}
    raise ValueError("This key has no access to the Aixio layer model.")


def read_state(path):
    state = json.loads(path.read_text(encoding="utf-8-sig"))
    if state.get("provider") != "aixio-rest" or state["input"]["model_id"] != MODEL:
        raise ValueError("Expected an Aixio REST layer receipt.")
    if state.get("request_digest") != request_digest(state):
        raise ValueError("Original key or request changed. Recover the unmodified receipt.")
    return state


def request_digest(state):
    payload = json.dumps([state["key"], state["input"]], sort_keys=True)
    return sha256(payload.encode()).hexdigest()


def save(path, state, *, create=False):
    # Reserve a new path exclusively before the first generation POST. A crash
    # after that point leaves the original payload and key available for replay.
    if create:
        with open(path, "x", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as f:
            json.dump(state, f)
        return
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        json.dump(state, f)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def start(image, path):
    from PIL import Image
    if path.exists():
        raise ValueError("State already exists. Inspect it before continuing.")
    if image.stat().st_size > LIMIT:
        raise ValueError("Input exceeds the local 32 MiB limit.")
    data = image.read_bytes()
    with Image.open(BytesIO(data)) as source:
        mime = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}.get(source.format)
        width, height = source.size
        if not mime or max(width, height) > 16384 or getattr(source, "is_animated", False):
            raise ValueError("Expected a still PNG, JPEG or WebP up to 16384 px per side.")
        source.verify()
    check()
    upload = api("/uploads", {"content_type": mime})
    source_url = upload["source_url"]
    if not isinstance(source_url, str) or not source_url.startswith("https://"):
        raise ValueError("Missing owned source URL. No generation submitted.")
    storage(upload["upload_url"], data, mime)
    body = {"kind": "image", "model_id": MODEL,
            "params": {"image_url": source_url, "output_width": width, "output_height": height}}
    state = {"provider": "aixio-rest", "sha256": sha256(data).hexdigest(), "input": body,
             "key": str(uuid4()), "status": "submitting"}
    state["request_digest"] = request_digest(state)
    save(path, state, create=True)
    return submit(path)


def submit(path):
    state = read_state(path)
    if state["status"] == "rejected":
        raise ValueError("The server rejected this input. Inspect the original request before proceeding.")
    if state["status"] != "submitting" or "id" in state:
        raise ValueError("Already received a job. Use status with the same receipt.")
    try:
        receipt = api("/generations", state["input"], str(UUID(state["key"])))
    except RequestError as exc:
        if 400 <= exc.code < 500 and exc.code not in (408, 429):
            state.update(status="rejected", http_status=exc.code)
            save(path, state)
        raise
    state.update(id=str(UUID(receipt["id"])), status="accepted",
                 poll_after_seconds=receipt.get("poll_after_seconds", 3))
    save(path, state)
    return {"id": state["id"], "status": "accepted", "replayed": receipt.get("replayed"),
            "poll_after_seconds": state["poll_after_seconds"]}


def validate_output(output):
    layers = output.get("layers")
    counts = output.get("decomposition") or {}
    if (not isinstance(layers, list) or len(layers) < 2 or output.get("fallback")
            or counts.get("fallback") or counts.get("editable_layer_count") == 0
            or counts.get("total_layer_count") not in (None, len(layers))):
        raise ValueError("Incomplete or flattened layer result.")
    for layer in layers:
        pos = layer["position"]
        for num in (pos["left"], pos["top"], pos["width"], pos["height"], layer["z_index"]):
            if type(num) not in (int, float) or not isfinite(num):
                raise ValueError("Invalid layer coordinates.")
        if min(pos["width"], pos["height"]) <= 0:
            raise ValueError("Empty layer dimensions.")
        if layer["kind"] == "image":
            check_origin(layer["url"])
        elif layer["kind"] == "text":
            from layers_to_pptx import text_content
            text_content(layer)
        else:
            raise ValueError("Unknown layer type.")
    return layers


def status(path, *, get_output=False):
    state = read_state(path)
    if not state.get("id"):
        raise ValueError("No receipt yet. Only replay the saved input and key after an uncertain POST.")
    job_id = str(UUID(state["id"]))
    # Use the official job resource, never send a bearer to a URL from disk.
    job = api("/generations/" + job_id)
    phase = job["status"]
    if job["id"] != job_id or phase not in ("queued", "running", "succeeded", "failed", "cancelled"):
        raise ValueError("Mismatched job or unknown state.")
    summary = {"id": job_id, "status": phase}
    if phase in ("failed", "cancelled"):
        summary["error_code"] = (job.get("error") or {}).get("code")
    elif phase != "succeeded":
        summary["poll_after_seconds"] = job.get("poll_after_seconds", state["poll_after_seconds"])
    if phase == "succeeded":
        output = job.get("output") or {}
        try:
            layers = validate_output(output)
        except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
            state.update(status=phase, layers_valid=False)
            save(path, state)
            raise ValueError(f"Job {job_id} returned incomplete or flattened layers.")
        summary.update(layers=len(layers), layers_valid=True)
    state.update(summary)
    save(path, state)
    if not get_output:
        return summary
    if phase != "succeeded":
        raise ValueError(f"Job {job_id} is {phase}. No deck produced.")
    params = state["input"]["params"]
    for layer in layers:
        if layer["kind"] == "image":
            layer["image_bytes"] = storage(layer["url"])
    return {"width": params["output_width"], "height": params["output_height"],
            "layers": layers, "decomposition": output.get("decomposition")}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("check", help="Read model availability and pricing")
    for action in ("start", "status", "replay"):
        cmd = commands.add_parser(action, allow_abbrev=False)
        if action == "start":
            cmd.add_argument("image", type=Path)
        cmd.add_argument("state", type=Path, help="Private local receipt file for this page")
        if action != "status":
            cmd.add_argument("--approved", required=True, action="store_true",
                             help="Only with approval for this exact REST request")
    args = parser.parse_args()
    try:
        if args.action == "check":
            result = check()
        elif args.action == "start":
            result = start(args.image, args.state)
        elif args.action == "replay":
            result = submit(args.state)
        else:
            result = status(args.state)
        print(json.dumps(result))
        if result.get("status") in ("failed", "cancelled"):
            raise SystemExit(1)
    except (ValueError, OSError, TypeError, KeyError, AttributeError, ImportError) as exc:
        parser.exit(1, json.dumps({"error": str(exc)}) + "\n")


if __name__ == "__main__":
    main()

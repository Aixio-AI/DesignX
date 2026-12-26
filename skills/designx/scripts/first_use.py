"""Detect a reachable public DesignX Dataset before installing either Hub SDK."""

from datetime import datetime, timezone
from http.client import HTTPException
import json
import os
from pathlib import Path
import platform
import re
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from install import lock_installation, write_atomic


HF_DATASET = "AIXIO/DesignX"
MS_DATASET = "AIXIO/DesignX-MS"
PUBLIC = {
    "hf": f"https://huggingface.co/datasets/{HF_DATASET}/resolve/main/",
    "ms": f"https://www.modelscope.cn/datasets/{MS_DATASET}/resolve/master/",
}
SAMPLE = 256
TIMEOUT = 8


def system_info():
    system = platform.system()
    return {
        "os": "macOS" if system == "Darwin" else system,
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "venv_python": ".venv/Scripts/python.exe" if system == "Windows" else ".venv/bin/python",
    }


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Dataset storage may redirect to a signed HTTPS CDN URL.
        if urlsplit(newurl).scheme != "https":
            raise ValueError("Insecure Dataset redirect.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def probe(provider):
    """Anonymous bounded reads reject captive portals and broken file endpoints."""
    opener = build_opener(SecureRedirect())
    deadline = time.monotonic() + TIMEOUT
    try:
        for filename in ("catalog.json", "search-index.sqlite3"):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return "timeout"
            request = Request(PUBLIC[provider] + filename, headers={
                "Range": f"bytes=0-{SAMPLE - 1}", "Accept-Encoding": "identity",
            })
            with opener.open(request, timeout=remaining) as response:
                if response.status not in (200, 206):
                    return "http_error"
                prefix = response.read(SAMPLE)
            if filename == "catalog.json":
                if not re.match(rb'\s*\{\s*"_meta"\s*:\s*\{', prefix.removeprefix(b"\xef\xbb\xbf")):
                    return "unexpected_catalog"
            elif not prefix.startswith(b"SQLite format 3\0"):
                return "unexpected_index"
    except HTTPError as error:
        error.close()
        return f"http_{error.code}"
    except TimeoutError:
        return "timeout"
    except (OSError, HTTPException, ValueError):
        return "unreachable"
    return "ok"


def cached_platform(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    host = system_info()
    if (isinstance(value, dict) and value.get("os") == host["os"]
            and value.get("architecture") == host["architecture"]
            and value.get("platform") in ("hf", "ms")):
        return value["platform"]
    return None


def _probe_public():
    checks = {}
    for provider in PUBLIC:
        checks[provider] = probe(provider)
        if checks[provider] == "ok":
            return {"platform": provider, "selection": "detected", "checks": checks}
    return {"platform": None, "selection": "unavailable", "checks": checks}


def automatic_platform(*, detect=False, refresh=False):
    """Read the per-host choice. Only a requested first-use check may contact a Hub."""
    path = Path.home() / ".designx" / "environment.json"
    if not refresh and (saved := cached_platform(path)):
        return {"platform": saved, "selection": "cached"}
    if not (detect or refresh):
        return {"platform": None, "selection": "unresolved"}
    if any(os.getenv(key, "").strip().lower() in ("1", "true", "yes", "on")
           for key in ("DESIGNX_OFFLINE", "HF_HUB_OFFLINE")):
        return {"platform": None, "selection": "offline"}
    result = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with (path.parent / "environment.lock").open("a+b") as lock:
            lock_installation(lock)
            if not refresh and (saved := cached_platform(path)):
                return {"platform": saved, "selection": "cached"}
            result = _probe_public()
            if result["platform"]:
                host = system_info()
                record = {"os": host["os"], "architecture": host["architecture"],
                          "platform": result["platform"], "checked_at": datetime.now(timezone.utc).isoformat()}
                write_atomic(path, json.dumps(record, indent=2) + "\n")
                result["saved"] = True
    except OSError:
        # A read-only or nonpersistent home can still complete the current task.
        result = result or _probe_public()
        result["saved"] = False
    return result

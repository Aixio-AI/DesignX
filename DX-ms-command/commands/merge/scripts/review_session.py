"""Keep DesignX review choices in the local, pinned submission directory."""

from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time


LOOPBACK = "127.0.0.1"
SESSION_URL = re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/review/[A-Za-z0-9_-]{43}/")
MAX_SELECTION_BYTES = 1_000_000


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def write_private_json(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(json_bytes(data))
            temporary.close()
            temporary_path.replace(path)
        finally:
            temporary_path.unlink(missing_ok=True)


@contextmanager
def start_lock(path):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_RDWR, 0o600), "r+b") as lock:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
            yield


class ReviewSession:
    def __init__(self, manifest_path, manifest, validate_selection):
        self.manifest_path = manifest_path
        self.manifest = manifest
        self.validate_selection = validate_selection
        self.root = manifest_path.parent
        self.manifest_hash = sha256(json_bytes(manifest)).hexdigest()
        self.session_path = self.root / f".designx-review-session-{self.manifest_hash}.json"
        self.selection_path = self.root / f"saved-selection-{self.manifest_hash}.json"

    def saved(self):
        if not self.selection_path.is_file():
            raise ValueError("No choices have been saved from the private review page.")
        return self.validate_selection(self.manifest, json.loads(self.selection_path.read_text(encoding="utf-8")))

    def _running(self):
        try:
            state = json.loads(self.session_path.read_text(encoding="utf-8"))
            url = state["url"]
            if not isinstance(url, str) or not SESSION_URL.fullmatch(url):
                return None
            status = self._request(url, "status")
            if status == {"manifest_sha256": self.manifest_hash}:
                return state
        except (OSError, ValueError, KeyError, TypeError, HTTPException):
            return None
        return None

    @staticmethod
    def _request(url, endpoint, method="GET"):
        origin, route = url.split("/review/", 1)
        port = int(origin.rsplit(":", 1)[1])
        connection = HTTPConnection(LOOPBACK, port, timeout=2)
        try:
            connection.request(method, f"/review/{route}{endpoint}", headers={"Origin": origin})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise OSError(f"The private review page returned HTTP {response.status}.")
                return json.load(response)
        finally:
            connection.close()

    def status(self):
        state = self._running()
        status = {
            "running": state is not None,
            "selection_file": str(self.selection_path),
        }
        if status["running"]:
            status["url"] = state["url"]
        return status

    def start(self, script):
        lock_path = self.root / f".designx-review-start-{self.manifest_hash}.lock"
        with start_lock(lock_path):
            current = self.status()
            if current["running"]:
                return current
            log_path = self.root / f".designx-review-server-{self.manifest_hash}.log"
            with os.fdopen(os.open(log_path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "wb") as log:
                child = subprocess.Popen(
                    [sys.executable, "-X", "utf8", str(script), str(self.manifest_path), "--serve"],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=os.name != "nt",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                if child.poll() is not None:
                    message = log_path.read_text(encoding="utf-8").strip()
                    raise RuntimeError(message or "The private review page did not start.")
                status = self.status()
                if status["running"]:
                    return status
                time.sleep(0.1)
            child.terminate()
            child.wait()
            raise RuntimeError("Timed out starting the private review page.")

    def stop(self):
        state = self._running()
        if state:
            self._request(state["url"], "stop", method="POST")
            deadline = time.monotonic() + 3
            while self._running():
                if time.monotonic() >= deadline:
                    raise RuntimeError("The private review page did not stop.")
                time.sleep(0.1)
        return {"running": False, "selection_file": str(self.selection_path)}

    def serve(self, page):
        selection = self.saved() if self.selection_path.exists() else None
        page = page.encode("utf-8")
        selection_lock = threading.Lock()
        version = 0
        prefix = f"/review/{secrets.token_urlsafe(32)}/"
        session = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.connection.settimeout(8)

            def log_message(self, *_args):
                pass

            def send(self, status, content=b"", media_type="application/json; charset=utf-8"):
                self.send_response(status)
                self.send_header("Content-Type", media_type)
                self.send_header("Content-Length", str(len(content)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                self.wfile.write(content)

            def get_endpoint(self):
                if self.headers.get("Host") != host or not self.path.startswith(prefix):
                    self.send(404)
                    return None
                return self.path[len(prefix):]

            def do_GET(self):
                endpoint = self.get_endpoint()
                if endpoint is None:
                    return
                if endpoint == "":
                    self.send(200, page, "text/html; charset=utf-8")
                elif endpoint == "status":
                    self.send(200, json_bytes({"manifest_sha256": session.manifest_hash}))
                elif endpoint == "selection":
                    with selection_lock:
                        result = {"selection": selection, "version": version}
                    self.send(200, json_bytes(result))
                else:
                    self.send(404)

            def do_POST(self):
                nonlocal selection, version
                endpoint = self.get_endpoint()
                if endpoint is None:
                    return
                if self.headers.get("Origin") != origin:
                    self.send(403)
                    return
                if endpoint == "stop":
                    self.send(200, json_bytes({"running": False}))
                    server.shutdown()
                    return
                if endpoint != "selection":
                    self.send(404)
                    return
                if self.headers.get_content_type() != "application/json":
                    self.send(415)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= MAX_SELECTION_BYTES:
                        raise ValueError("Invalid selection size.")
                    payload = json.loads(self.rfile.read(length))
                    expected = payload["version"]
                    if type(expected) is not int:
                        raise ValueError("Invalid selection version.")
                    checked = session.validate_selection(session.manifest, payload["selection"])
                except (ValueError, KeyError, TypeError, OSError):
                    self.send(400)
                    return
                with selection_lock:
                    if expected != version:
                        status, result = 409, {}
                    else:
                        try:
                            write_private_json(session.selection_path, checked)
                        except OSError:
                            status, result = 500, {}
                        else:
                            selection = checked
                            version += 1
                            status, result = 200, {"version": version}
                self.send(status, json_bytes(result))

        with ThreadingHTTPServer((LOOPBACK, 0), Handler) as server:
            host = f"{LOOPBACK}:{server.server_port}"
            origin = f"http://{host}"
            write_private_json(self.session_path, {
                "url": origin + prefix,
                "manifest_sha256": self.manifest_hash,
            })
            server.serve_forever(poll_interval=0.1)

"""Check or install the two official Aixio Skills without replacing user files."""
from http.client import HTTPException
import os
from pathlib import Path
import stat
from urllib.request import HTTPRedirectHandler, build_opener


SKILLS = ("aixio", "aixio-design")
MAX_BYTES = 512 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _valid(data, name):
    if len(data) > MAX_BYTES or b"\0" in data:
        return False
    try:
        lines = data.decode("utf-8-sig").splitlines()
        end = lines.index("---", 1)
    except ValueError:
        return False
    names = [line[5:].strip() for line in lines[1:end] if line.startswith("name:")]
    return (lines[0] == "---" and len(names) == 1 and names[0] in (name, f'"{name}"', f"'{name}'")
            and any(line.strip() for line in lines[end + 1:]))


def _status(target):
    for path in (target.parent.parent, target.parent, target):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return "missing"
        check_type = stat.S_ISREG if path == target else stat.S_ISDIR
        if not check_type(info.st_mode) or getattr(info, "st_reparse_tag", 0):
            return "conflict"
    with target.open("rb") as stream:
        return "present" if _valid(stream.read(MAX_BYTES + 1), target.parent.name) else "conflict"


def _install(target, apply):
    status = _status(target)
    if status != "missing" or not apply:
        return status
    name = target.parent.name
    url = f"https://aixio.app/skills/{name}/SKILL.md"
    try:
        opener = build_opener(_NoRedirect())
        opener.addheaders = [("User-Agent", "DesignX/1.0 (+https://github.com/Aixio-AI/DesignX)"),
                             ("Accept", "text/markdown, text/plain;q=0.9")]
        with opener.open(url, timeout=15) as response:
            data = response.read(MAX_BYTES + 1)
            size = response.headers.get("Content-Length")
            if response.status != 200 or (size is not None and int(size) != len(data)) or not _valid(data, name):
                return "download_failed"
    except (OSError, HTTPException, ValueError):
        return "download_failed"

    # A host or a second installer may have changed the destination during the download.
    status = _status(target)
    if status != "missing":
        return status
    target.parent.mkdir(parents=True, exist_ok=True)
    created = None
    try:
        with target.open("xb") as stream:
            created = os.fstat(stream.fileno())
            stream.write(data)
    except OSError:
        if created is not None and os.path.samestat(created, target.lstat()):
            target.unlink()
        raise
    return "installed"


def install_skills(root: Path, *, apply: bool) -> dict:
    """Return per-Skill states. Inspection never writes or contacts the server."""
    result = {}
    for name in SKILLS:
        try:
            result[name] = _install(root / name / "SKILL.md", apply)
        except FileExistsError:
            result[name] = "conflict"
        except OSError:
            result[name] = "write_failed" if apply else "conflict"
    return result

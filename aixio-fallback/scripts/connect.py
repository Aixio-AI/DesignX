#!/usr/bin/env python3
"""Prepare the approved Aixio connection. The agent verifies live access via MCP."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from official_skills import install_skills


URL = "https://data.aixio.app/functions/v1/platform-api-mcp"
CURSOR_CLIENT_ID = "99521acb-7aa1-476d-9c56-c1936938b015"
CLIENTS = ("codex", "claude-code", "cursor")


def run_cli(*argv, timeout=25):
    # CLI listings and OAuth output can contain credentials or private URLs.
    exe = shutil.which(argv[0])
    if not exe:
        raise FileNotFoundError
    result = subprocess.run([exe, *argv[1:]], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=timeout, check=True)
    return result.stdout.decode("utf-8", errors="replace")


def inspect_servers(servers):
    """Prefer an active matching URL, even when it uses another name."""
    match = None
    for name, entry in servers.items():
        if not isinstance(entry, dict) or entry.get("url") not in (URL, URL + "/"):
            continue
        if entry.get("enabled") is False or entry.get("disabled") is True:
            match = "disabled", name
        else:
            return "configured", name
    return match or (("name_conflict", None) if "aixio" in servers else ("missing", None))


def codex_status():
    rows = json.loads(run_cli("codex", "mcp", "list", "--json"))
    if not isinstance(rows, list):
        raise ValueError
    servers = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise ValueError
        transport = row.get("transport")
        if not isinstance(transport, dict):
            raise ValueError
        servers[row["name"]] = {**row, "url": transport.get("url")}
    state, name = inspect_servers(servers)
    if state == "configured" and servers[name].get("auth_status") == "not_logged_in":
        state = "needs_login"
    return state, name


def codex_connect(apply, reauth):
    state, name = codex_status()
    if not apply:
        return state
    if state == "missing":
        # Codex can open OAuth as part of add. Check again before starting login.
        run_cli("codex", "mcp", "add", "aixio", "--url", URL, timeout=180)
        state, name = codex_status()
        reauth = False
        if state == "missing":
            return "registration_failed"
    if state == "needs_login" or (state == "configured" and reauth):
        if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_-]*", name):
            return "needs_login"
        run_cli("codex", "mcp", "login", name, timeout=180)
        state, _ = codex_status()
    return state


def claude_status():
    listing = run_cli("claude", "mcp", "list")
    listing = re.sub(r"\x1b\[[0-9;]*m", "", listing)
    servers = {}
    for line in listing.splitlines():
        entry = re.match(r"^\s*([^\s:]+):\s+(\S+)", line)
        if entry:
            servers[entry[1]] = {"url": entry[2], "disabled": "disabled for this project" in line.lower()}
    state, name = inspect_servers(servers)
    if state == "configured" and any(line.strip().startswith(name + ":") and "needs authentication" in line.lower()
                                     for line in listing.splitlines()):
        return "needs_login"
    return state


def claude_connect(apply):
    state = claude_status()
    if state == "missing" and apply:
        run_cli("claude", "mcp", "add", "--transport", "http", "--scope", "user", "aixio", URL)
        state = claude_status()
        if state == "missing":
            return "registration_failed"
    return state


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def cursor_connect(folder, apply):
    config = folder / "mcp.json"
    if folder.is_symlink() or config.is_symlink() or (config.exists() and not config.is_file()):
        return "config_conflict"
    original = config.read_bytes() if config.exists() else None
    data = json.loads(original, object_pairs_hook=unique_keys) if original is not None else {}
    if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
        return "config_conflict"
    servers = data.setdefault("mcpServers", {})
    state, _ = inspect_servers(servers)
    if state == "missing" and apply:
        servers["aixio"] = {"type": "http", "url": URL, "auth": {"CLIENT_ID": CURSOR_CLIENT_ID}}
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with TemporaryDirectory(dir=folder) as tmp:
            staged = Path(tmp) / "mcp.json"
            staged.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                              encoding="utf-8")
            staged.chmod(0o600)
            if config.is_symlink() or (config.read_bytes() if config.exists() else None) != original:
                return "config_changed"
            staged.replace(config)
        return "configured"
    return state


def setup(client, *, apply=False, reauth=False, skills_only=False):
    home = Path.home()
    folder = {"codex": home / ".agents", "cursor": home / ".cursor",
              "claude-code": Path(os.getenv("CLAUDE_CONFIG_DIR") or home / ".claude")}[client]
    skills_dir = folder / "skills"
    # Complete independent work even when login or an existing file needs attention.
    if not folder.is_absolute() or folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
        return {"client": client, "connector": "config_conflict", "skills": {}, "verification": "check_live_tools"}
    skills = install_skills(skills_dir, apply=apply)
    try:
        if skills_only:
            connector = "skipped"
        elif client == "codex":
            connector = codex_connect(apply, reauth)
        elif client == "claude-code":
            connector = claude_connect(apply)
        else:
            connector = cursor_connect(folder, apply)
    except FileNotFoundError:
        connector = "cli_missing" if client != "cursor" else "config_changed"
    except subprocess.TimeoutExpired:
        connector = "timeout"
    except subprocess.CalledProcessError as error:
        connector = {"add": "registration_failed", "login": "needs_login"}.get(error.cmd[2], "inspection_failed")
    except (OSError, ValueError):
        connector = "config_conflict" if client == "cursor" else "inspection_failed"
    return {"client": client, "connector": connector, "skills_dir": str(skills_dir), "skills": skills,
            "verification": "check_live_tools"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--client", required=True, choices=CLIENTS, help="Client running this conversation")
    parser.add_argument("--apply", action="store_true", help="After approval, install missing components and start OAuth")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--skills-only", action="store_true", help="Reuse an already verified host connector")
    options.add_argument("--reauth", action="store_true", help="Start Codex login after a confirmed authentication error")
    args = parser.parse_args()
    if args.reauth and (not args.apply or args.client != "codex"):
        parser.error("--reauth requires --client codex --apply")
    result = setup(args.client, apply=args.apply, reauth=args.reauth, skills_only=args.skills_only)
    print(json.dumps(result))
    complete = result["connector"] in ("configured", "skipped") and all(
        status in ("installed", "present") for status in result["skills"].values())
    return 0 if complete or not args.apply else 1


if __name__ == "__main__":
    raise SystemExit(main())

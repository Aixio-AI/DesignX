#!/usr/bin/env python3
"""Select a creative workflow offline. Only preference commands write to disk."""
import argparse
from importlib.util import find_spec
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


ACTIONS = {"ask": "offer_aixio", "enabled": "check_aixio", "disabled": "brief_only"}
MODES = {"enable": "enabled", "disable": "disabled", "reset": "ask"}
OPERATIONS = ("generate", "edit", "generate-batch", "video", "layers", "audio", "avatar")


def preference(path, command):
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError("Use a regular local preference file.")
    if command in MODES:
        mode = MODES[command]
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as folder:
            pending = Path(folder) / path.name
            pending.write_text(json.dumps({"mode": mode}) + "\n", encoding="utf-8")
            pending.replace(path)
        return mode
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return "ask"
    if not isinstance(value, dict) or value.get("mode") not in tuple(ACTIONS):
        raise ValueError("Unknown fallback preference. Use reset to restore the initial choice.")
    return value["mode"]


def image_api_status(operation, local_only):
    """Check the existing adapter's configuration without making a generation request."""
    root = Path(__file__).resolve().parents[2]
    scripts = root / "imagegen" / "scripts"
    if (operation not in ("generate", "edit", "generate-batch") or not (root / "dx").is_file()
            or not (scripts / "image_api.py").is_file()):
        return "unavailable"
    sys.path.insert(0, str(scripts))
    from image_api import ADAPTERS, ProfileError, is_loopback, load_profile, validate_key

    try:
        profile = load_profile(None)
        if not profile:
            return "unconfigured"
        adapter = ADAPTERS.get(profile.provider)
        if not adapter or operation not in adapter.commands:
            return "unsupported"
        if local_only and not is_loopback(profile.base_url or ""):
            return "offline"
        if profile.provider == "compatible" and not profile.model:
            return "missing_model"
        if not profile.anonymous_local():
            if not profile.has_credential(adapter):
                return "missing_credential"
            validate_key(profile.credential(adapter), "credential")
        required = {"openai": ("openai",), "compatible": ("httpx", "PIL")}
        if any(find_spec(module) is None for module in required.get(profile.provider, ())):
            return "missing_dependency"
        return "preferred" if profile.prefer_api else "configured"
    except ProfileError:
        return "invalid_profile"


def route(args, mode):
    offline = args.local_only or os.getenv("DESIGNX_OFFLINE", "").strip().lower() in ("1", "true", "yes", "on")
    api = "unavailable" if args.api_unavailable else image_api_status(args.operation, offline)
    if api == "preferred":
        action = "use_api"
    elif args.host == "available":
        action = "use_host"
    elif api == "configured":
        action = "use_api"
    else:
        action = "brief_only" if offline else ACTIONS[mode]
    return {"operation": args.operation, "mode": mode, "api": api, "action": action}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, mode in MODES.items():
        commands.add_parser(name, help=f"Save fallback mode {mode} for this user")
    commands.add_parser("status", help="Read the saved mode without contacting Aixio")
    select = commands.add_parser("route", help="Select a provider for a specific operation")
    select.add_argument("operation", choices=OPERATIONS)
    select.add_argument("--host", required=True, choices=("available", "missing"),
                        help="Whether a permitted non-Aixio host tool supports this request")
    select.add_argument("--api-unavailable", action="store_true",
                        help="The configured image API cannot perform this operation")
    select.add_argument("--local-only", action="store_true", help="Exclude remote APIs and Aixio")
    args = parser.parse_args()
    try:
        mode = preference(Path.home() / ".designx" / "aixio-fallback.json", args.command)
        result = route(args, mode) if args.command == "route" else {"mode": mode}
    except (OSError, ValueError) as error:
        parser.exit(1, f"Cannot read or update the fallback preference. {error}\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

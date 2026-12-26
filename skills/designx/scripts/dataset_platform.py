"""Resolve explicit and saved sources before an optional first-use network check."""

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

from portable_files import checked_child
from first_use import HF_DATASET, MS_DATASET, automatic_platform


COMMANDS = {"hf": "DX-hf-command", "ms": "DX-ms-command"}
OFFICIAL = {HF_DATASET.casefold(): "hf", MS_DATASET.casefold(): "ms"}


def source_platform(source):
    if not source:
        return None
    host = urlsplit(source).hostname
    if host in ("modelscope.cn", "www.modelscope.cn"):
        return "ms"
    if host == "huggingface.co":
        return "hf"
    return OFFICIAL.get(source.casefold())


def workspace_platform(directory):
    """Entries from before the split were written by Hugging Face commands."""
    directory = Path(directory)
    state = directory / ".designx"
    platforms = set()
    for name in ("catalog-source.json", "sync-base.json", "upstream-source.json"):
        path = checked_child(directory, ".designx/" + name)
        if not path.is_file():
            continue
        info = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(info, dict) or not isinstance(info.get("repo_id"), str):
            raise ValueError(f"Invalid Dataset source at {path}.")
        platform = info.get("platform", "hf")
        if platform not in COMMANDS:
            raise ValueError(f"Unknown platform in {path}.")
        platforms.add(platform)
    # A standalone fetch or a copied author package can lack local state files.
    if not platforms:
        for name, section in (("catalog.json", "_meta"), ("operations.json", "base")):
            path = checked_child(directory, name)
            if not path.is_file():
                continue
            record = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(record, dict) or not isinstance(record.get(section), dict):
                continue
            info = record[section]
            if section == "_meta":
                info = info.get("designx_catalog_source") or info.get("designx_source")
            if isinstance(info, dict) and isinstance(info.get("repo_id"), str):
                platform = info.get("platform") or source_platform(info["repo_id"])
                if platform is not None:
                    if platform not in COMMANDS:
                        raise ValueError(f"Unknown platform in {path}.")
                    platforms.add(platform)
    if len(platforms) > 1:
        raise ValueError(f"Conflicting Dataset platforms in {state}. Check the saved source records.")
    return next(iter(platforms), None)


def platform_decision(directory, requested=None, source=None, *, detect=False, refresh=False):
    explicit = source_platform(source)
    if requested and explicit and requested != explicit:
        raise ValueError("The Dataset source and --platform refer to different platforms.")
    current = workspace_platform(directory) if directory is not None else None
    selected = requested or explicit or current
    if current and current != selected:
        raise ValueError(f"{directory} already tracks {current}. Use --platform {current} or a separate "
                         f"workspace for {selected} with --directory PATH.")
    if selected:
        return {"platform": selected, "selection": "explicit" if requested or explicit else "workspace"}
    # A pre-split library can have complete records without provenance markers.
    if directory is not None and (Path(directory) / "catalog.json").is_file():
        return {"platform": "hf", "selection": "legacy"}
    return automatic_platform(detect=detect, refresh=refresh)


def choose_platform(directory, requested=None, source=None, *, detect=False):
    decision = platform_decision(directory, requested, source, detect=detect)
    if decision["platform"]:
        return decision["platform"]
    if decision["selection"] in ("offline", "unavailable"):
        raise ValueError("No public DesignX Dataset could be verified. Use local templates or retry "
                         "with python dx doctor --refresh when online.")
    raise ValueError("Specify --platform hf or --platform ms for this Dataset, or run python dx doctor --detect.")


def route(argv, root):
    """Strip the global option only. Each platform parses its own command arguments."""
    parser = argparse.ArgumentParser(prog="dx", add_help=False, allow_abbrev=False)
    parser.add_argument("--platform", choices=COMMANDS)
    args, rest = parser.parse_known_args(argv)
    options = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    options.add_argument("--source", "--repo", dest="source")
    options.add_argument("--directory", type=Path)
    options.add_argument("--expected-parent")
    options.add_argument("--path")
    options.add_argument("--prior-folder", action="append")
    parsed, positional = options.parse_known_args(rest[1:])
    command = rest[0] if rest else None
    directory = parsed.directory or root
    if command == "push" and positional and not positional[0].startswith("-"):
        directory = Path(positional[0])
    if command in ("fork", "sync-upstream") and (args.platform or source_platform(parsed.source)):
        directory = None
    if (command not in {"clone", "sync-local", "fork", "sync-upstream", "pull", "push"}
            or "--help" in rest or "-h" in rest):
        # Help and malformed invocations must never trigger network access.
        platform = args.platform or source_platform(parsed.source) or "hf"
    else:
        # Never choose a personal repository or a write target by probing a public mirror.
        detect = command in ("clone", "sync-local") and not parsed.source
        platform = choose_platform(directory.expanduser() if directory else None, args.platform, parsed.source,
                                   detect=detect)
    return root / COMMANDS[platform] / "commands" / "dx", rest

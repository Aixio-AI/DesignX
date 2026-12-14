#!/usr/bin/env python3
"""Preview DesignX updates on first use after each 15-day interval."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "designx" / "scripts"))
from install import lock_installation, write_atomic
from dataset_platform import COMMANDS, choose_platform


INTERVAL = timedelta(days=15).total_seconds()
NEXT_PROMPT = "next_update_prompt"


def reminder(config_path, action, now):
    if not config_path.is_file():
        return {"prompt": False, "status": "unregistered"}
    # Share the installer's lock so two chats cannot claim the same reminder
    # or overwrite a simultaneous change to the saved checkout.
    with (config_path.parent / "install.lock").open("a+b") as lock:
        lock_installation(lock)
        settings = json.loads(config_path.read_text(encoding="utf-8-sig"))
        if not isinstance(settings, dict):
            raise ValueError(f"Invalid configuration at {config_path}")
        saved = settings.get("checkout")
        if not saved or Path(saved).resolve() != ROOT:
            return {"prompt": False, "status": "different-checkout"}

        # Existing installations begin their first interval at registration.
        due = settings.get(NEXT_PROMPT, config_path.stat().st_mtime + INTERVAL)
        if due is not None and (type(due) not in (int, float) or not math.isfinite(due)):
            raise ValueError(f"Invalid {NEXT_PROMPT} in {config_path}")
        prompt = action == "poll" and due is not None and now >= due
        if action == "pause":
            due = None
        elif action == "resume" or prompt or (action == "defer" and due is not None):
            due = now + INTERVAL
        if action in ("pause", "resume", "defer") or prompt:
            settings[NEXT_PROMPT] = due
            write_atomic(config_path, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")

    if due is None:
        return {"prompt": False, "status": "paused"}
    return {"prompt": prompt, "status": "enabled",
            "next_prompt_utc": datetime.fromtimestamp(due, timezone.utc).isoformat()}


def template_preview(directory, platform):
    # Both command sets have modules named clone, pull and sync-upstream.
    # Use the selected CLI in a clean process so a second preview cannot reuse
    # another platform's imports, session or credentials.
    helper = ROOT / COMMANDS[platform] / "SyncLocalFromOfficial" / "scripts" / "preview.py"
    run = subprocess.run([sys.executable, "-B", "-X", "utf8", str(helper), "--directory", str(directory)],
                         stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8")
    if run.returncode:
        raise ValueError(f"Template preview failed for {platform} (exit {run.returncode}).")
    return json.loads(run.stdout)


def preview_updates(directory=ROOT, platform=None):
    """Combine GitHub changes with the SyncLocalFromOfficial preview."""
    import github_update

    try:
        github = github_update.preview()
    except Exception as error:
        github = {"status": "unavailable", "can_apply": False, "reason": str(error)}

    try:
        platform = choose_platform(directory, platform, detect=True)
        result = template_preview(directory, platform)
    except (OSError, ValueError) as error:
        result = {"available": [], "local": {"status": "unavailable", "reason": str(error)}}
    if github["can_apply"]:
        result["available"].insert(0, "skills")
    return {"prompt": bool(result["available"]), "github": github, "platform": platform, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "poll", "preview", "defer", "pause", "resume"))
    parser.add_argument("--directory", type=Path, default=ROOT, help="Template workspace to preview")
    parser.add_argument("--platform", choices=COMMANDS, help="Template platform (default: workspace or automatic)")
    args = parser.parse_args()
    try:
        action = "defer" if args.action == "preview" else args.action
        result = reminder(Path.home() / ".designx" / "config.json", action, time.time())
        if result["prompt"] or args.action == "preview":
            result.update(preview_updates(args.directory.expanduser(), args.platform))
    except (OSError, TypeError, ValueError, OverflowError) as error:
        raise SystemExit(f"DesignX reminder: {error}") from error
    print(json.dumps(result))


if __name__ == "__main__":
    main()

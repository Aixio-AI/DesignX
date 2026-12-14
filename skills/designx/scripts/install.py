#!/usr/bin/env python3
"""Register a shared DesignX checkout with one or more Agent Skills clients."""

import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


REPOSITORY = "https://github.com/JIA-Lab-research/DesignX.git"
DEFAULT_FOLDER = "DesignX"
CLIENT_DIRS = {
    "agents": ".agents/skills",
    "codex": ".agents/skills",
    "claude-code": ".claude/skills",
    "gemini-cli": ".gemini/skills",
    "kimi-cli": ".kimi/skills",
}
SKILL_FILES = {
    "designx": "skills/designx/SKILL.md",
    "designx-update": "designx-update/SKILL.md",
}
CHECKOUT_FILES = (
    SKILL_FILES["designx"],
    "classify-design-figure/SKILL.md",
    "classify-design-figure/scripts/library_paths.py",
    "classify-design-figure/scripts/search_catalog.py",
    "skills/designx/scripts/dataset_platform.py",
    "skills/designx/scripts/first_use.py",
    "skills/designx/scripts/workspace_lock.py",
    "skills/designx/scripts/portable_files.py",
    "skills/designx/scripts/host_tools.py",
    "skills/designx/scripts/stdio_utf8.py",
    "DX-hf-command/designx-dataset-release/scripts/fetch_catalog.py",
    "DX-ms-command/designx-dataset-release/scripts/fetch_catalog.py",
)

# SHA-256 of earlier generated entries with normalized line endings.
# Only exact matches can be upgraded without replacing a user's edits.
PREVIOUS_ENTRY_HASHES = {
    "designx": {
        "0d146a7bb219659b36d35e989a559024e86991c4d3d70c31ca1f4511719bc298",
        "f9e4f4a89029ffa82ecf029b9bc7629a059b6ac7419118beae437d2c45f326d2",
        "1f1568c04dde7199d6a3cc46e56de3aef9e752e22598b422cc5e5d15faf68500",
        "ece9a544073cd665e8ce3d95babef7833fe10d622e10507145821b4c2ca8624f",
    },
    "designx-update": {
        "ec69e0cb4eca552a8ba5b3dc0741c1d59cdb11ac7c85109c65ddce156244596d",
        "2653cf2e181d26b2d931baf77c602618ced9ded9510c418cf942f24532f3a29c",
        "b98ba11471ebb1f9bd9185ae5cabfcc5170a9e272b689b839fbdd1e2512f36d6",
        "3a66fb5d055f7dd1a2b3154f41df4d17c4812f478ecf574ba94b1e49f330776c",
    },
}

CHAT_LANGUAGE = """Use the user's requested reply language or their current conversation language
for every message, including setup, progress, options, approvals, errors and
results. Recognize equivalent requests in any language. Keep the conversation
language for bare commands, URLs and numbered choices. Preserve commands,
paths and IDs. The language requested for a design applies to its content.

Use the tools actually available in this client. If the host exposes DesignX
tools, use designx_skill to load the requested workflow. With chat alone,
work from supplied content and state which steps need local tools. Never
claim access, rendering or publication without a verified result."""

USER_SKILL = f"""---
name: designx
description: Use DesignX or https://github.com/JIA-Lab-research/DesignX for template search, poster and image design, archiving, preferences, dx commands, submissions and reviews. Reuse the installed library across chats.
---

# DesignX

{CHAT_LANGUAGE}

For a DesignX request by name or URL, use the user's explicit checkout or current
DesignX project, then the `checkout` path in `~/.designx/config.json`. If missing
or unavailable, check `~/DesignX`, `~/.designx/checkout` and the legacy XDG data
folder `designx/checkout` on the same host before downloading. Reuse a valid
library. Read its `skills/designx/SKILL.md` and follow the workflow there.
Keep deliverables in the user's requested output location.

If no library is found, follow the repository README. Propose the absolute path
to `~/DesignX` or a writable alternative outside the chat workspace. Wait for
approval or a custom path before setup. Save the chosen location by running
`skills/designx/scripts/install.py` with `--checkout "APPROVED_ABSOLUTE_PATH"`.
Changing the saved location also requires the user's choice. Stop if declined.

Only when setup reports `First local library created.`, explain once in the user's
language that DesignX caches templates locally and uses confirmed choices to
personalize future recommendations. The local preference database stays out of
published templates. Skip this explanation for reuse, Skill repairs and moves.
"""

UPDATE_SKILL = f"""---
name: designx-update
description: Check or update DesignX in any language (dx update, 检查更新, DesignX の更新を確認). Compare GitHub Skills and templates from ModelScope (魔搭) or Hugging Face with the local library and optionally sync an existing personal DesignX-dev on the selected platform.
---

{CHAT_LANGUAGE}

Read the selected DesignX checkout's `{SKILL_FILES["designx-update"]}` before
checking for updates. Use the requested checkout or the `checkout` path in
`~/.designx/config.json`, falling back to `~/DesignX`. If unavailable, report
the path. Preview changes first. Ask once when updates are available, before
applying any change. A personal Dataset write needs explicit approval.
"""


def is_checkout(path):
    if all((path / name).is_file() for name in CHECKOUT_FILES):
        return True
    # Older installations may predate both the platform split and the tool adapter.
    return (not (path / "skills/designx/scripts/first_use.py").exists()
            and (path / SKILL_FILES["designx"]).is_file()
            and (path / "classify-design-figure/SKILL.md").is_file()
            and (path / "classify-design-figure/scripts/archive_template.py").is_file()
            and any(p.is_file() for p in path.glob("DX-*/designx-dataset-release/scripts/fetch_catalog.py")))


def find_local_library(home):
    default = home / DEFAULT_FOLDER
    if is_checkout(default):
        return default
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    for legacy in (home / ".designx" / "checkout", data / "designx" / "checkout"):
        if legacy.is_absolute() and is_checkout(legacy):
            return legacy.resolve()
    return None


def choose_checkout(home, requested, config):
    if requested is not None:
        return requested.expanduser().resolve()
    saved = config.get("checkout")
    if isinstance(saved, str) and Path(saved).is_absolute() and is_checkout(Path(saved)):
        return Path(saved)

    # A missing user Skill or a stale pointer can coexist with a complete library.
    existing = find_local_library(home)
    if existing:
        return existing
    if "checkout" in config:
        raise ValueError(f"Cannot access the saved DesignX checkout at {saved}. "
                         "Restore it or choose a folder with --checkout PATH.")
    return home / DEFAULT_FOLDER


def clone_repository(destination):
    subprocess.run(["git", "clone", REPOSITORY, str(destination)], check=True)
    if not is_checkout(destination):
        raise ValueError(f"Missing DesignX workflow files in {REPOSITORY}.")


def ensure_checkout(destination):
    if is_checkout(destination):
        return
    if destination.exists() or destination.is_symlink():
        if destination.is_symlink() or not destination.is_dir() or any(destination.iterdir()):
            raise ValueError(f"Expected an empty folder or a DesignX checkout at {destination}.")
        # Preserve a user-created empty directory and its permissions.
        clone_repository(destination)
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".designx-install-", dir=destination.parent) as temp:
        staged = Path(temp) / "checkout"
        clone_repository(staged)
        staged.rename(destination)


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        pending = Path(temp) / path.name
        pending.write_text(text, encoding="utf-8")
        pending.replace(path)


def needs_skill_install(skill, checkout, entry):
    if not skill.exists():
        if skill.is_symlink():
            raise ValueError(f"Broken Skill link at {skill}.")
        return True
    content = skill.read_text(encoding="utf-8")
    if content == entry:
        return False
    name = skill.parent.name
    if hashlib.sha256(content.encode("utf-8")).hexdigest() in PREVIOUS_ENTRY_HASHES[name]:
        return True
    # GitHub CLI may already have installed the full Skill with this script.
    installer = Path(__file__).resolve()
    package_root = installer.parent.parent.parent.parent
    for source in (package_root / SKILL_FILES[name], checkout / SKILL_FILES[name]):
        if source.is_file() and source.read_text(encoding="utf-8") == content:
            return False
    bundled = skill.parent / "scripts" / "install.py"
    if name == "designx" and bundled.is_file() and bundled.read_text(encoding="utf-8") == installer.read_text(encoding="utf-8"):
        return False
    raise ValueError(f"A different Skill already exists at {skill}. "
                     "Resolve the name conflict before installing.")


def client_directories(home, clients=(), skills_dirs=()):
    paths = [home / CLIENT_DIRS[name] for name in clients]
    paths.extend(Path(path).expanduser().resolve() for path in skills_dirs)
    return list(dict.fromkeys(paths or [home / CLIENT_DIRS["agents"]]))


def install(home, requested, *, library_only=False, clients=(), skills_dirs=(), refresh=False):
    config_path = home / ".designx" / "config.json"
    config = {}
    if config_path.exists():
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict):
            raise ValueError(f"Expected a JSON object in {config_path}.")
    checkout = choose_checkout(home, requested, config)
    default = home / CLIENT_DIRS["agents"]
    roots = client_directories(home, clients, skills_dirs)
    saved = config.get("skill_dirs", [])
    if not isinstance(saved, list) or any(not isinstance(p, str) or not Path(p).is_absolute() for p in saved):
        raise ValueError(f"Expected absolute skill_dirs in {config_path}.")
    if refresh:
        if not is_checkout(checkout) or config.get("checkout") != str(checkout):
            raise ValueError("Refresh requires the registered DesignX checkout.")
        roots = list(dict.fromkeys([default, *map(Path, saved)]))
    if library_only:
        roots = []
    first_library = "checkout" not in config and not is_checkout(checkout) and not find_local_library(home)
    ensure_checkout(checkout)
    # Check all destinations before replacing any managed entry.
    entries = []
    for root in roots:
        for name, content in (("designx", USER_SKILL), ("designx-update", UPDATE_SKILL)):
            path = root / name / "SKILL.md"
            if not (checkout / SKILL_FILES[name]).is_file() or (refresh and not path.is_file()):
                continue
            if path.parent.is_symlink() or path.is_symlink():
                raise ValueError(f"Refusing to replace a linked Skill at {path}.")
            entries.append((path, content, needs_skill_install(path, checkout, content)))
    changed = config.get("checkout") != str(checkout)
    extra = list(dict.fromkeys([*saved, *(str(p) for p in roots if p != default)]))
    if extra != saved:
        config["skill_dirs"] = extra
        if not changed and "next_update_prompt" not in config:
            config["next_update_prompt"] = config_path.stat().st_mtime + 15 * 86400
    if changed or extra != saved:
        config["checkout"] = str(checkout)
        write_atomic(config_path, json.dumps(config, ensure_ascii=False, indent=2) + "\n")

    print(f"DesignX library: {checkout}")
    for path, content, needed in entries:
        if needed:
            write_atomic(path, content)
        label = "User Skill" if path.parent.name == "designx" else "Update Skill"
        print(f"{label}: {path}")
    if first_library:
        print("First local library created.")
    if changed:
        print(f"Default for new installations: {home / DEFAULT_FOLDER}")
        print("You can specify a different library folder with --checkout PATH.")


def lock_installation(lock):
    if os.name == "nt":
        import msvcrt

        lock.seek(0)
        while True:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
                return
            except OSError as error:
                # The Windows runtime times out after ten attempts.
                if error.errno != errno.EDEADLK:
                    raise
    else:
        import fcntl

        fcntl.flock(lock, fcntl.LOCK_EX)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, help="Save this exact DesignX folder for future sessions")
    parser.add_argument("--library-only", action="store_true", help="Save the library path without installing a user Skill")
    parser.add_argument("--client", action="append", choices=CLIENT_DIRS, default=[],
                        help="Select a client (repeatable, default: agents)")
    parser.add_argument("--skills-dir", action="append", type=Path, default=[],
                        help="A client's Skill directory, containing one folder per Skill (repeatable)")
    parser.add_argument("--refresh-entries", action="store_true", help="Refresh existing managed entries only")
    args = parser.parse_args()
    if sum((args.library_only, args.refresh_entries, bool(args.client or args.skills_dir))) > 1:
        parser.error("Choose client paths, --library-only or --refresh-entries separately.")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    home = Path.home()
    state = home / ".designx"
    try:
        state.mkdir(parents=True, exist_ok=True)
        # Two chats can request first use at the same time. Closing the file
        # releases this lock even when a process terminates during setup.
        with (state / "install.lock").open("a+b") as lock:
            lock_installation(lock)
            install(home, args.checkout, library_only=args.library_only, clients=args.client,
                    skills_dirs=args.skills_dir, refresh=args.refresh_entries)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"DesignX setup failed: {error}") from error


if __name__ == "__main__":
    main()

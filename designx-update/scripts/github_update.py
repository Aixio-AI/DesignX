#!/usr/bin/env python3
"""Preview official DesignX changes and fast-forward only the approved revision."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "designx" / "scripts"))
from portable_files import is_portable_path, portable_path_key
OFFICIAL = {
    "https://github.com/jia-lab-research/designx",
    "git@github.com:jia-lab-research/designx",
    "ssh://git@github.com/jia-lab-research/designx",
}


def git(*args, check=True):
    result = subprocess.run(
        ["git", *args], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0", "GCM_INTERACTIVE": "never"},
        check=check, timeout=120,
    )
    return result.stdout.decode("utf-8", errors="surrogateescape")


def fetch_tip(origin):
    sha = git("ls-remote", "--exit-code", origin, "refs/heads/main").split()[0]
    if not git("rev-parse", "--verify", "--quiet", sha + "^{commit}", check=False):
        # An explicit URL and no destination ref keep origin/main and FETCH_HEAD intact.
        git("fetch", "--no-write-fetch-head", "--no-tags", "--no-prune",
            "--no-recurse-submodules", "--no-auto-maintenance", origin, sha)
    return sha


def commit_subjects(start, end):
    subjects = git("log", "-z", "--no-show-signature", "--format=%H%x00%s", f"{start}..{end}")
    parts = subjects.split("\0")
    return [{"sha": sha, "subject": subject} for sha, subject in zip(parts[::2], parts[1::2])]


def changed_files(base, tip):
    changes = git("diff", "--name-status", "--no-renames", "-z", base, tip, "--")
    parts = changes.split("\0")
    return [{"status": code, "path": path} for code, path in zip(parts[::2], parts[1::2])]


def local_changes(files, committed):
    # Ignored caches do not make a checkout dirty, but an incoming path may collide.
    raw = git("status", "--porcelain=v1", "-z", "--no-renames",
              "--untracked-files=all", "--ignored=matching", "--ignore-submodules=none")
    entries = [{"status": item[:2], "path": item[3:]} for item in raw.split("\0") if item]
    edits = [item for item in entries if item["status"] != "!!"]
    local = {Path(portable_path_key(item["path"])) for item in entries + committed}
    parents = {parent for path in local for parent in path.parents}
    conflicts = []
    incoming = {}
    for item in files:
        name = item["path"]
        path = Path(portable_path_key(name))
        if (not is_portable_path(name) or path in local or path in parents or local.intersection(path.parents)
                or (path in incoming and incoming[path] != name)):
            conflicts.append(item["path"])
        incoming[path] = name
    return edits, conflicts


def preview():
    if Path(git("rev-parse", "--show-toplevel").strip()).resolve() != ROOT:
        raise ValueError("Run the update helper from a DesignX Git checkout.")
    origin = git("remote", "get-url", "origin").strip()
    if origin.casefold().rstrip("/").removesuffix(".git") not in OFFICIAL:
        return {"status": "blocked", "can_apply": False, "reason": "Unrecognized DesignX origin."}
    try:
        upstream = fetch_tip(origin)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        upstream = None
    local = git("rev-parse", "HEAD").strip()
    branch = git("branch", "--show-current").strip()
    commits, files, local_commits, committed = [], [], [], []
    if not upstream:
        status = "offline"
    elif local == upstream:
        status = "current"
    else:
        base = git("merge-base", local, upstream, check=False).strip()
        if base == local:
            status = "update_available"
        elif base == upstream:
            status = "local_ahead"
        else:
            status = "diverged"
        if base != upstream:
            commits = commit_subjects(local, upstream)
            files = changed_files(base or local, upstream)
        if base != local:
            local_commits = commit_subjects(upstream, local)
            if base:
                committed = changed_files(base, local)
    edits, conflicts = local_changes(files, committed)
    reason = ""
    if status == "offline":
        reason = "Unable to read official main. Check network connectivity and repository access."
    elif branch != "main":
        reason = "The checkout must be on main."
    elif edits or conflicts:
        reason = "Local changes or conflicting files need attention."
    elif status == "diverged":
        reason = "Local and upstream history diverged."
    return {
        "status": status, "branch": branch, "local": local, "upstream": upstream,
        "can_fast_forward": status == "update_available",
        "can_apply": status == "update_available" and not reason,
        "commits": commits, "files": files, "dirty": bool(edits),
        "local_edits": edits, "local_commits": local_commits, "conflicts": conflicts, "reason": reason,
    }


def apply_update(report, expected_local, expected_upstream):
    if report["status"] in ("blocked", "offline"):
        return
    if report["local"] != expected_local or report["upstream"] != expected_upstream:
        report.update(status="blocked", can_apply=False, reason="Revision changed. Preview again.")
        return
    if not report["can_apply"]:
        report.update(status="blocked", reason=report["reason"] or "No fast-forward available.")
        return
    # Recheck the working copy in case another session changed it during preview.
    if (git("rev-parse", "HEAD").strip() != expected_local
            or git("branch", "--show-current").strip() != "main"
            or git("status", "--porcelain=v1", "--untracked-files=all", "--ignore-submodules=none")):
        report.update(status="blocked", can_apply=False, reason="Checkout changed. Preview again.")
        return
    git("merge", "--ff-only", "--no-autostash", "--no-overwrite-ignore", expected_upstream)
    if git("rev-parse", "HEAD").strip() != expected_upstream:
        raise ValueError("HEAD does not match the approved revision. Check the working tree.")
    report.update(status="updated", local=expected_upstream, can_apply=False, can_fast_forward=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preview")
    apply = commands.add_parser("apply")
    apply.add_argument("--expected-local", required=True)
    apply.add_argument("--expected-upstream", required=True)
    args = parser.parse_args()
    try:
        report = preview()
        if args.command == "apply":
            apply_update(report, args.expected_local, args.expected_upstream)
    except subprocess.CalledProcessError as error:
        reason = error.stderr.decode("utf-8", errors="replace").strip() or str(error)
        report = {"status": "error", "can_apply": False, "reason": reason}
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report = {"status": "error", "can_apply": False, "reason": str(error)}
    print(json.dumps(report))
    return int(report["status"] in ("error", "blocked", "offline"))


if __name__ == "__main__":
    raise SystemExit(main())

"""Resolve the locations of one selected template without changing the catalog."""
import json
from pathlib import Path, PurePosixPath
import re
import sys

from library_paths import checked_child, is_portable_path
from dataset_platform import COMMANDS, source_platform
from first_use import HF_DATASET


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = {"hf": HF_DATASET, "ms": "xiabin/DesignX"}
CONFIG = {"hf": "huggingface", "ms": "modelscope"}


def source_key(source, *, configured=False):
    if not isinstance(source, dict):
        raise ValueError("Invalid template source.")
    repo, revision, path = (source.get(key) for key in ("repo_id", "revision", "path"))
    if (not is_portable_path(repo)
            or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII)
            or not is_portable_path(path)):
        raise ValueError("Invalid Dataset or catalog path.")
    if not (configured and revision is None) and (
            not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision)):
        raise ValueError("Expected a pinned Dataset catalog.")
    platform = source.get("platform") or source_platform(repo) or "hf"
    if platform not in COMMANDS or source_platform(repo) not in (None, platform):
        raise ValueError("Invalid Dataset platform.")
    return platform, repo, revision, PurePosixPath(path).parent


def read_source(library, name, *, platform=None):
    try:
        path = checked_child(library, f".designx/{name}.json")
        if not path.is_file():
            return None
        record = json.loads(path.read_bytes())
        if platform and isinstance(record, dict):
            folder = record.get("repo_path") or "."
            record = {**record, "platform": platform,
                      "path": "catalog.json" if folder == "." else f"{folder}/catalog.json"}
        return source_key(record, configured=bool(platform))
    except (ValueError, OSError, TypeError):
        # A broken optional source must not block another repository.
        return None


def resolve_head(platform, repo):
    """Resolve an unpinned configuration only after a local miss."""
    try:
        if platform == "ms":
            from ms_hub import ModelScopeApi
            api, branch = ModelScopeApi(), "master"
        else:
            from huggingface_hub import HfApi
            api, branch = HfApi(), "main"
        revision = api.dataset_info(repo, revision=branch, expand=["sha"]).sha
        if isinstance(revision, str) and re.fullmatch("[0-9a-f]{40}", revision):
            return revision
    except Exception as error:
        raise OSError(f"Cannot resolve a Dataset revision for {repo}.") from error
    raise ValueError(f"Invalid Dataset revision for {repo}.")


class TemplateSources:
    """Share workspace records and branch resolutions across a single search."""

    def __init__(self, library, meta):
        self.meta = meta
        self.sync = read_source(library, "sync-base")
        self.upstream = read_source(library, "upstream-source")
        self.catalog = read_source(library, "catalog-source")
        self.config = {key: read_source(library, name + "/repo", platform=key)
                       for key, name in CONFIG.items()}
        self.revisions = {}
        ms_scripts = str(ROOT / COMMANDS["ms"] / "designx-dataset-release/scripts")
        if ms_scripts not in sys.path:
            sys.path.append(ms_scripts)

    def ordered(self, item, *, selected=False):
        """Keep each repository's own pinned directory, including any shard."""
        overrides = self.meta.get("designx_item_sources", {})
        records = [overrides.get(item) if isinstance(overrides, dict) else None,
                   self.meta.get("designx_catalog_source"), self.meta.get("designx_source")]
        pins = []
        for record in records:
            try:
                pins.append(source_key(record) if record is not None else None)
            except (TypeError, ValueError):
                pins.append(None)
        override, catalog, base = pins
        workspace = [self.sync, self.upstream, self.catalog]
        platform = next((s[0] for s in (*workspace, *pins) if s), None)
        if not platform:
            configured = [key for key, source in self.config.items() if source]
            if len(configured) > 1:
                raise ValueError("Ambiguous Dataset platform for template retrieval.")
            platform = configured[0] if configured else "hf"
        official = OFFICIAL[platform]
        upstreams = {official.casefold()}
        if self.upstream:
            upstreams.add(self.upstream[1].casefold())
        saved = self.config[platform]
        configured_repos = {s[1].casefold() for s in (self.sync, saved) if s}
        personal, other, inherited = [], [], []
        for source in (override, self.sync, self.upstream, self.catalog, catalog, base):
            if not source or source[0] != platform:
                continue
            repo = source[1].casefold()
            if repo in upstreams:
                group = inherited
            elif repo in configured_repos or repo.endswith("/designx-dev"):
                group = personal
            else:
                group = other
            if source not in group:
                group.append(source)
        if saved and saved[1].casefold() not in upstreams and not any(
                s[1].casefold() == saved[1].casefold() and s[3] == saved[3] for s in personal):
            personal.append(saved)
        # Ranking a standalone, unbound catalog must not start a public Hub lookup.
        if selected or any(workspace) or personal:
            if not any(s[1].casefold() == official.casefold() for s in inherited):
                inherited.append((platform, official, None, PurePosixPath(".")))
        return personal + other + inherited

    def pin(self, source):
        platform, repo, revision, folder = source
        if revision is not None:
            return source
        key = platform, repo
        if key not in self.revisions:
            try:
                self.revisions[key] = resolve_head(platform, repo)
            except (OSError, ValueError) as error:
                self.revisions[key] = error
        revision = self.revisions[key]
        if isinstance(revision, Exception):
            raise revision
        return platform, repo, revision, folder

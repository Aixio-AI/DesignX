"""Resolve the locations of one selected template without changing the catalog."""
import json
from pathlib import Path, PurePosixPath
import re
import sys

from library_paths import checked_child, is_portable_path
from dataset_platform import COMMANDS, source_platform
from first_use import HF_DATASET, MS_DATASET
from shard_sources import local_manifests, shard_folder


ROOT = Path(__file__).resolve().parents[2]
OFFICIAL = {"hf": HF_DATASET, "ms": MS_DATASET}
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
        # Share the validated local inventories across all results and preview workers.
        self.manifests = tuple(local_manifests(library))
        self.revisions = {}
        ms_scripts = str(ROOT / COMMANDS["ms"] / "designx-dataset-release/scripts")
        if ms_scripts not in sys.path:
            sys.path.append(ms_scripts)

    def shard_locations(self, item, known):
        """Resolve this ID separately in each Dataset's own sequence space."""
        locations, covered = [], set()
        for manifest in self.manifests:
            repo = manifest["repo_id"]
            key = repo.casefold()
            folder = PurePosixPath(manifest.get("folder") or ".")
            # An official manifest may pin an asset commit earlier than the root
            # catalog. Without that pin use only a matching workspace revision.
            revision = manifest.get("revision") or next((
                src[2] for src in known if src[1].casefold() == key
                and src[3] == folder and src[2] is not None
            ), None)
            # An inventory is complete for its own folder and revision. Avoid
            # pulling a personal root index just to rediscover an absent ID.
            covered.update(((key, folder, revision), (key, folder, None)))
            shard = shard_folder(manifest, item)
            if shard:
                locations.append(("hf", repo, revision, folder / shard))
        # Other pins can still resolve the template if a local inventory is stale.
        locations.extend(src for src in known if (src[1].casefold(), src[3], src[2]) not in covered)
        return locations

    def ordered(self, item, *, selected=False):
        """Keep each repository's own pinned directory, including any shard."""
        # Legacy catalogs can still specify an asset location per ID.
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
        candidates = [src for src in (override, self.sync, self.upstream, self.catalog, catalog, base)
                      if src and src[0] == platform]
        if saved and saved[1].casefold() not in upstreams and not any(
                src[1].casefold() == saved[1].casefold() and src[3] == saved[3] for src in candidates):
            candidates.append(saved)
        if platform == "hf" and self.manifests:
            candidates = self.shard_locations(item, candidates)
        for source in candidates:
            repo = source[1].casefold()
            if repo in upstreams:
                group = inherited
            elif repo in configured_repos or repo.endswith("/designx-dev"):
                group = personal
            else:
                group = other
            if source not in group:
                group.append(source)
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

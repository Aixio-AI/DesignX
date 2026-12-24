"""Recover the official snapshot integrated into a personal Dataset's root records."""
from pathlib import Path
import filecmp
import re
from tempfile import TemporaryDirectory

from clone.clone_records import DEFAULT_SOURCE, OFFICIAL_RECORDS
from pull.catalog_merge import read_snapshot
from pull.log_merge import read_log
from pull.pull_records import get_snapshot, read_origin, repo_url
from shard_sources import strip_item_sources
from .merge_records import official_snapshot


SHA = r'[0-9a-f]{40}'
FORK_PREFIX = f'Fork DesignX records from {DEFAULT_SOURCE} at '
SYNC_PREFIX = f'Sync DesignX records from {DEFAULT_SOURCE} at '


def sync_message(official_sha):
    return SYNC_PREFIX + official_sha


def record_fingerprint(api, repo, revision):
    """Compare the catalog and index content objects without downloading assets."""
    entries = api.get_paths_info(repo, list(OFFICIAL_RECORDS), revision=revision, repo_type='dataset')
    ids = {}
    for entry in entries:
        if not getattr(entry, 'blob_id', None):
            return None
        lfs = getattr(entry, 'lfs', None)
        ids[entry.path] = ('sha256', lfs.sha256) if lfs else ('git', entry.blob_id)
    return tuple(ids[name] for name in OFFICIAL_RECORDS) if set(ids) == set(OFFICIAL_RECORDS) else None


def normalized_fork(personal_repo, personal_sha, official_sha):
    """A fork of a historical release may have removed its embedded shard locations."""
    with TemporaryDirectory(prefix='designx-fork-check-') as tmp:
        original, fork = Path(tmp) / 'official', Path(tmp) / 'personal'
        official_snapshot(official_sha, original)
        if not strip_item_sources(original):
            return False
        get_snapshot(repo_url(personal_repo, personal_sha), fork)
        return all(filecmp.cmp(original / name, fork / name, shallow=False) for name in OFFICIAL_RECORDS)


def imported_base(personal_dir, official_history):
    """Validate provenance when the first personal snapshot already contained author changes."""
    if personal_dir is None:
        return None
    catalog = read_origin(personal_dir / 'catalog.json')
    personal_log, personal_rows = read_log(personal_dir)
    declared = personal_log['base']
    if declared.get('repo_id') != DEFAULT_SOURCE or declared.get('catalog_path') != 'catalog.json':
        return None
    sha = declared.get('revision')
    if not isinstance(sha, str) or sha not in official_history:
        return None
    source = catalog['_meta'].get('designx_catalog_source') or catalog['_meta'].get('designx_source')
    if source is not None and (not isinstance(source, dict)
                               or (source.get('repo_id'), source.get('revision'), source.get('path'))
                               != (DEFAULT_SOURCE, sha, 'catalog.json')):
        return None

    # An imported personal catalog can already contain author changes when
    # the oldest available personal commit is made. Check its recorded
    # provenance against the catalog pair and replay its personal log.
    with TemporaryDirectory(prefix='designx-base-') as tmp:
        base_dir = Path(tmp)
        official_snapshot(sha, base_dir)
        inherited = read_snapshot(base_dir).items
        personal = read_snapshot(personal_dir).items
    paths = {item: values[1] for item, values in inherited.items()}
    touched = set()
    for row in personal_rows:
        item = row['item_id']
        touched.add(item)
        if row['op'] == 'add':
            paths[item] = row['path']
        else:
            paths.pop(item, None)
    if paths != {item: values[1] for item, values in personal.items()}:
        return None
    if any(values != personal[item] for item, values in inherited.items() if item not in touched):
        return None
    return sha


def find_base_revision(api, personal_repo, personal_head, official_head, base_revision=None, *, personal_dir=None):
    """Return an official main ancestor for the root of this pinned personal Dataset."""
    for revision in (personal_head, official_head):
        if not isinstance(revision, str) or not re.fullmatch(SHA, revision):
            raise ValueError('An upstream sync revision must be a full lowercase commit SHA.')
    if base_revision is not None and (not isinstance(base_revision, str) or not re.fullmatch(SHA, base_revision)):
        raise ValueError('--base-revision must be a full lowercase official commit SHA.')
    # list_repo_commits follows Hub pagination, newest first. Pin both histories
    # so a concurrent branch update cannot change the decision during a sync.
    personal = api.list_repo_commits(personal_repo, revision=personal_head, repo_type='dataset')
    marker = None
    for commit in personal:
        for prefix in (SYNC_PREFIX, FORK_PREFIX):
            if commit.title.startswith(prefix):
                marker = commit.title[len(prefix):]
                if not re.fullmatch(SHA, marker):
                    raise ValueError('Invalid official revision in a previous DesignX sync or fork commit.')
                if base_revision is not None and marker != base_revision:
                    raise ValueError('--base-revision disagrees with the most recent recorded upstream revision.')
                if prefix == FORK_PREFIX:
                    mine = record_fingerprint(api, personal_repo, commit.commit_id)
                    if mine is None or (mine != record_fingerprint(api, DEFAULT_SOURCE, marker)
                                        and not normalized_fork(personal_repo, commit.commit_id, marker)):
                        raise ValueError('The fork commit does not contain the catalog and index from its stated official revision.')
                break
        if marker:
            break

    candidate = marker or base_revision
    if candidate == official_head:
        return candidate
    official = [c.commit_id for c in api.list_repo_commits(DEFAULT_SOURCE, revision=official_head, repo_type='dataset')]
    if candidate:
        if candidate not in official:
            raise ValueError('The upstream baseline is absent from the pinned official main history.')
        return candidate

    recovered = imported_base(personal_dir, official)
    if recovered:
        return recovered

    # A manually copied fork may carry no provenance. Use the personal head and
    # its first complete root snapshot as evidence. Check official metadata in
    # newest-first order, never fetching template bundles or repository trees.
    fingerprints = set()
    current = record_fingerprint(api, personal_repo, personal_head)
    if current:
        fingerprints.add(current)
    for commit in reversed(personal):
        first = current if commit.commit_id == personal_head else record_fingerprint(api, personal_repo, commit.commit_id)
        if first:
            fingerprints.add(first)
            break
    for revision in official:
        if record_fingerprint(api, DEFAULT_SOURCE, revision) in fingerprints:
            return revision
    raise ValueError('Could not establish the official base of this imported fork. '
                     'Pass --base-revision with the full official commit SHA originally integrated.')

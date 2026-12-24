"""Synchronize the three workspace records with a personal Dataset."""
from contextlib import contextmanager
import filecmp
import json
import sys
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import tempfile
from urllib.parse import quote

from clone.clone_records import (
    HUB, RECORDS, SOURCE_RECORD, archive_lock, download_records, is_official, materialize_records, validate,
)
from dataset_platform import choose_platform
from portable_files import install_new
from fetch_catalog import parse_source
from iteration import is_relative_path, read_object, require
from .catalog_merge import merge_catalog, read_snapshot
from .log_merge import event_payload, matches_history, merge_logs, read_log, summaries

SYNC_RECORD = '.designx/sync-base.json'
UPSTREAM_RECORD = '.designx/upstream-source.json'
JOURNAL = '.designx/pull-rollback'


def read_origin(path):
    return read_object(Path(path).read_text(encoding='utf-8'))


def repo_url(repo, revision, folder=''):
    parse_source(repo)
    require(not folder or is_relative_path(folder), 'Invalid personal Dataset folder.')
    suffix = '&path=' + quote(folder, safe='/') if folder else ''
    return f'{HUB}/datasets/{repo}/files?revision={quote(revision, safe="")}{suffix}'


def pinned_url(origin):
    path = origin['path']
    require(is_relative_path(path) and PurePosixPath(path).name == 'catalog.json', 'Invalid catalog source path.')
    require(re.fullmatch(r'[0-9a-f]{40}', origin['revision']), 'A sync baseline must use a full commit SHA.')
    return repo_url(origin['repo_id'], origin['revision'], path.rpartition('/')[0])


def selected_source(directory, repo, username=None):
    if repo:
        parse_source(repo)
        return repo
    saved = directory / '.designx/modelscope/repo.json'
    if saved.is_file():
        config = read_origin(saved)
        folder = config.get('repo_path') or ''
        return repo_url(config['repo_id'], 'master', '' if folder == '.' else folder)
    if username is None:
        from ms_hub import ModelScopeApi, get_token
        token = get_token()
        require(token, 'Run `ms-hub login --endpoint https://www.modelscope.cn` or pass --repo <account>/DesignX-dev for a public Dataset.')
        username = ModelScopeApi(endpoint=HUB, token=token).whoami()['name']
    return f'{username}/DesignX-dev'


def get_snapshot(source, directory):
    downloads, origin = download_records(source)
    directory.mkdir(parents=True, exist_ok=True)
    materialize_records(downloads, origin, directory, existing={})
    return origin


def local_copy(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name in RECORDS:
        path = source / name
        require(path.is_file() and not path.is_symlink(), f'Expected a regular workspace file at {path}.')
        shutil.copyfile(path, dest / name)
    validate(dest)


def same_records(left, right):
    return all(filecmp.cmp(left / name, right / name, shallow=False) for name in RECORDS)


def encoded(origin):
    return json.dumps(origin, ensure_ascii=False, indent=2).encode('utf-8') + b'\n'


def remember_origin(directory, origin):
    """Record a verified sync revision after an upload or an identical readback."""
    target = directory / SYNC_RECORD
    data = encoded(origin)
    if target.exists() and target.read_bytes() == data:
        return
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staged = Path(tmp) / 'origin.json'
        staged.write_bytes(data)
        staged.replace(target)


def restore(directory, journal):
    # Keep the backups intact while restoring so an interrupted recovery can repeat.
    names = json.loads((journal / 'manifest.json').read_text(encoding='utf-8'))
    for name in names:
        require(name in (*RECORDS, SOURCE_RECORD, SYNC_RECORD, UPSTREAM_RECORD), 'Invalid pull recovery manifest.')
        target = directory / name
        backup = journal / 'old' / name
        if backup.exists():
            with tempfile.TemporaryDirectory(dir=journal) as tmp:
                replacement = Path(tmp) / 'restore'
                install_new(backup, replacement)
                replacement.replace(target)
        else:
            target.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=journal.parent) as tmp:
        journal.rename(Path(tmp) / 'restored')


@contextmanager
def locked_workspace(directory):
    require(directory.is_dir() and not directory.is_symlink(), f'Expected a DesignX workspace at {directory}.')
    with archive_lock(directory):
        choose_platform(directory, 'ms')
        state = directory / '.designx'
        require(not state.is_symlink(), 'Expected a regular .designx directory.')
        state.mkdir(mode=0o700, exist_ok=True)
        journal = directory / JOURNAL
        require(not journal.is_symlink(), 'Invalid pull recovery directory.')
        if journal.exists():
            restore(directory, journal)
        for name in (*RECORDS, SYNC_RECORD, SOURCE_RECORD, UPSTREAM_RECORD):
            target = directory / name
            require(not target.is_symlink() and (not target.exists() or target.is_file()),
                    f'Expected a regular file at {target}.')
        for suffix in ('-wal', '-journal'):
            auxiliary = directory / ('search-index.sqlite3' + suffix)
            require(not auxiliary.exists() or auxiliary.stat().st_size == 0,
                    f'Finish the local SQLite transaction and checkpoint the index before synchronizing: {auxiliary}')
        yield


def install(directory, output, origin, *, record_sync=True):
    names = [*RECORDS, SYNC_RECORD if record_sync else UPSTREAM_RECORD]
    if not (directory / SOURCE_RECORD).exists() and not (directory / 'catalog.json').exists():
        names.append(SOURCE_RECORD)
    (output / '.designx').mkdir()
    for name in names[3:]:
        (output / name).write_bytes(encoded(origin))
    return install_records(directory, output, names)


def install_records(directory, output, names=RECORDS):
    """Install staged records under locked_workspace, preserving sync markers for local edits."""
    changed = [name for name in names if not (directory / name).exists()
               or not filecmp.cmp(directory / name, output / name, shallow=False)]
    if not changed:
        return []
    journal = directory / JOURNAL
    with tempfile.TemporaryDirectory(dir=journal.parent) as tmp:
        stage = Path(tmp) / 'prepared'
        stage.mkdir()
        for name in changed:
            target = directory / name
            if target.exists():
                backup = stage / 'old' / name
                backup.parent.mkdir(parents=True, exist_ok=True)
                install_new(target, backup)
                (output / name).chmod(stat.S_IMODE(target.stat().st_mode))
        (stage / 'manifest.json').write_text(json.dumps(changed), encoding='utf-8', newline='\n')
        stage.rename(journal)
        try:
            for name in changed:
                (output / name).replace(directory / name)
            journal.rename(Path(tmp) / 'committed')
        except BaseException:
            restore(directory, journal)
            raise
    return [name for name in changed if name in RECORDS]


def historical_base(base, dest):
    origin = {'platform': 'ms', 'repo_id': base['repo_id'], 'revision': base['revision'], 'path': base['catalog_path']}
    url = pinned_url(origin)
    if is_official(base['repo_id']):
        get_snapshot(url, dest)
        # Preserve the caller's validated historical base descriptor. The
        # synthetic log is only a starting point for the author event history.
        (dest / 'operations.json').write_bytes(encoded({'base': base, 'operations': []}))
        return dest

    # An early personal repository can also predate the author log.
    from ms_hub import ModelScopeApi, download_file
    repo, sha, folder = parse_source(url)
    paths = {n: f'{folder}/{n}' if folder else n for n in RECORDS}
    entries = ModelScopeApi(endpoint=HUB).get_paths_info(repo, list(paths.values()), revision=sha, repo_type='dataset')
    found = {entry.path for entry in entries}
    if paths['operations.json'] in found:
        get_snapshot(url, dest)
    else:
        require(set(paths.values()) - found == {paths['operations.json']}, 'Incomplete historical baseline.')
        dest.mkdir(parents=True, exist_ok=True)
        for name in ('catalog.json', 'search-index.sqlite3'):
            file = download_file(repo, filename=paths[name], revision=sha, repo_type='dataset', endpoint=HUB)
            shutil.copyfile(file, dest / name)
        (dest / 'operations.json').write_bytes(encoded({'base': base, 'operations': []}))
        validate(dest)
    return dest


def shared_official_base(left, right):
    from ms_hub import ModelScopeApi

    require(all(is_official(base['repo_id']) for base in (left, right)) and
            left['catalog_path'] == right['catalog_path'],
            'No shared pinned baseline for the two operation histories.')
    if left['revision'] == right['revision']:
        return left
    api = ModelScopeApi(endpoint=HUB)
    for earlier, later in ((left, right), (right, left)):
        history = api.list_repo_commits(later['repo_id'], revision=later['revision'], repo_type='dataset')
        if any(commit.commit_id == earlier['revision'] for commit in history):
            return earlier
    raise ValueError('The two catalog origins do not have a verified shared official baseline.')


def common_base(directory, remote, origin, scratch, *, allow_official_rebase=False):
    scratch.mkdir(parents=True, exist_ok=True)
    saved = directory / SYNC_RECORD
    cloned = directory / SOURCE_RECORD
    remote_log = read_origin(remote / 'operations.json')
    local_log = read_origin(directory / 'operations.json')
    different_origins = remote_log['base'] != local_log['base']
    if saved.exists() or cloned.exists():
        saved_origin = read_origin(saved if saved.exists() else cloned)
        same_source = all(saved_origin[k] == origin[k] for k in ('repo_id', 'path'))
        if saved.exists():
            require(same_source, 'Workspace already tracks a different personal Dataset or folder. Use a separate workspace.')
        if saved_origin == origin:
            return remote
        candidate = scratch / 'pinned'
        get_snapshot(pinned_url(saved_origin), candidate)
        if saved.exists() or same_source:
            return candidate
        previous = read_origin(candidate / 'operations.json')
        if is_official(saved_origin['repo_id']) and not different_origins:
            # The pinned catalog identifies the common snapshot. A legacy
            # workspace can have an author log rooted at an earlier SHA.
            previous = {'base': local_log['base'], 'operations': []}
            (candidate / 'operations.json').write_bytes(encoded(previous))
        if (not different_origins and previous['base'] == local_log['base']
                and matches_history(remote_log['operations'], previous['operations'])
                and matches_history(local_log['operations'], previous['operations'])):
            return candidate
    if different_origins:
        require(allow_official_rebase and not saved.exists() and
                (not cloned.exists() or is_official(saved_origin['repo_id'])),
                'No shared pinned baseline for the two operation histories.')
        ancestor = shared_official_base(local_log['base'], remote_log['base'])
    else:
        ancestor = local_log['base']
    return historical_base(ancestor, scratch / 'historical')


def author_witness(remote, origin):
    from functools import lru_cache

    @lru_cache(maxsize=32)
    def author_rows(revision, path):
        if revision == origin['revision']:
            return read_origin(remote / 'operations.json')['operations']
        from ms_hub import download_file
        cached = download_file(origin['repo_id'], filename=path, revision=revision, repo_type='dataset', endpoint=HUB)
        return read_origin(cached)['operations']

    def matches(official, author):
        source = official.get('source') or {}
        path = str(PurePosixPath(origin['path']).with_name('operations.json'))
        if (source.get('repo_id') != origin['repo_id'] or source.get('operations_path') != path
                or not re.fullmatch(r'[0-9a-f]{40}', source.get('revision') or '')):
            return False
        # A reviewed application identifies its own event and references the
        # author's event separately. Legacy submissions may have only content.
        original_id = source.get('event_id')
        author_id = author.get('event_id')
        if original_id and author_id and original_id != author_id:
            return False
        expected = event_payload(author)
        candidates = [row for row in author_rows(source['revision'], path) if event_payload(row) == expected]
        if original_id:
            return sum(row.get('event_id') == original_id for row in candidates) == 1
        if author_id and any(row.get('event_id') == author_id for row in candidates):
            return sum(row.get('event_id') == author_id for row in candidates) == 1
        return len(candidates) == 1 and (not author_id or 'event_id' not in candidates[0])
    return matches


def cached_source_witness(directory, origin):
    """Resolve only conflicting item pins backed by two verified local ModelScope archives."""
    from functools import lru_cache
    from zipfile import BadZipFile
    from zlib import error as CompressionError

    from portable_files import checked_child, is_portable_path
    from push.package_files import FACETS, validate_bundle
    from push.push_package import browse_rows
    from templates import TEMPLATE_ID, matches

    @lru_cache(maxsize=4)
    def index(folder):
        return browse_rows(checked_child(folder, 'browse/templates.json'))

    def matches_pin(item, record, left, right):
        if not all(isinstance(pin, dict) and pin.get('platform', 'ms') == 'ms'
                   and pin.keys() <= {'platform', 'repo_id', 'path', 'revision'}
                   and matches(pin.get('revision'), r'[0-9a-f]{40}') for pin in (left, right)):
            return False
        repo, path = left.get('repo_id'), left.get('path')
        if (not isinstance(repo, str) or repo != right.get('repo_id') or path != right.get('path')
                or not is_portable_path(path) or PurePosixPath(path).name != 'catalog.json'
                or not (is_official(repo) or (repo == origin['repo_id'] and path == origin['path']))
                or left['revision'] == right['revision'] or not matches(item, TEMPLATE_ID)):
            return False
        route, template, _ = record
        if not re.fullmatch(r'items/[a-z0-9]+(?:-[a-z0-9]+)*/' + item, template):
            return False

        # The same images can have different instructions. Validate both complete ZIPs
        # against their respective browse indexes, then compare the archive digests.
        digests = []
        try:
            for pin in (left, right):
                folder = PurePosixPath('.designx-cache/modelscope', pin['revision']) / PurePosixPath(path).parent
                cache = checked_child(directory, str(folder))
                row = index(cache)[item]
                if (row['source_path'] != template or tuple(row[key] for key in FACETS) != route
                        or row['download'] != f'bundles/{item}.zip'
                        or type(row['pages']) is not int or row['pages'] < 1):
                    return False
                bundle = checked_child(cache, row['download'])
                if not bundle.is_file():
                    return False
                validate_bundle(bundle, row)
                digests.append(row['sha256'])
        except (OSError, ValueError, KeyError, TypeError, BadZipFile, RuntimeError, CompressionError, EOFError):
            # Missing, unreadable and malformed evidence all retain the original conflict.
            return False
        return digests[0] == digests[1]

    return matches_pin


def pull_effects(rows, diff):
    """The merged log contains the remote history followed by the local-only batches."""
    split = len(rows) - diff['local_only']
    effects = {row['item_id']: row for row in rows[diff['base_count']:]}
    restored = set()
    if diff['local_only']:
        remote = {row['item_id']: row['op'] for row in rows[:split]}
        restored = {item for item, row in effects.items()
                    if row['op'] == 'add' and remote.get(item) == 'delete'}
    return effects, restored


def check_pull_effects(output, effects):
    if not effects:
        return
    items = read_snapshot(output).items
    for item, row in effects.items():
        matches = (item not in items if row['op'] == 'delete'
                   else item in items and items[item][1] == row['path'])
        require(matches, f"Pull conflict: latest {row['op']} for {item} disagrees with the catalog and search index.")


def pull_records(directory, repo=None):
    directory = Path(directory).expanduser().absolute()
    directory.mkdir(parents=True, exist_ok=True)
    with locked_workspace(directory), tempfile.TemporaryDirectory(prefix='.designx-pull-', dir=directory) as tmp:
        temp = Path(tmp)
        remote, output = temp / 'remote', temp / 'output'
        output.mkdir()
        source = selected_source(directory, repo)
        require(not is_official(parse_source(source)[0]),
                'Choose your personal Dataset for dx pull. Use dx clone to download official records.')
        origin = get_snapshot(source, remote)
        present = [n for n in RECORDS if (directory / n).is_file()]
        if not present:
            local_copy(remote, output)
            _, rows = read_log(remote)
            diff = {'base_count': 0, 'local_only': 0, 'remote_only': len(rows), 'shared': 0,
                    'verified_review_pairs': 0, 'local_changes': [], 'remote_changes': summaries(rows)}
        else:
            require(len(present) == 3, 'Incomplete local workspace. Restore the missing record files before pulling.')
            validate(directory)
            if same_records(directory, remote):
                base = remote
            else:
                base = common_base(directory, remote, origin, temp / 'base', allow_official_rebase=True)
            can_rebase = base == temp / 'base' / 'historical'
            diff = merge_logs(base, directory, remote, output, author_witness=author_witness(remote, origin),
                              allow_official_rebase=can_rebase)
            _, rows = read_log(output)
        effects, restored = pull_effects(rows, diff)
        if present:
            merge_catalog(base, directory, remote, output, restored=restored,
                          same_source=cached_source_witness(directory, origin))
        validate(output)
        check_pull_effects(output, effects)
        changed = install(directory, output, origin)
        return {'status': 'merged' if changed else 'up-to-date', 'directory': str(directory),
                'source': origin, 'updated': changed, 'operations': diff}


def configure_pull(parser):
    parser.add_argument('--directory', type=Path, default=Path(__file__).resolve().parents[3],
                        help='Local DesignX workspace (default: this checkout)')
    parser.add_argument('--repo', help='Personal Dataset ID or Dataset tree URL (default: saved repo or your DesignX-dev)')
    parser.set_defaults(handler=run_pull)


def run_pull(args):
    try:
        print(json.dumps(pull_records(args.directory, args.repo), ensure_ascii=sys.stdout.encoding != 'utf-8'))
    except (OSError, ValueError, KeyError, sqlite3.Error, ImportError) as error:
        raise SystemExit(f'Error: {error}') from error

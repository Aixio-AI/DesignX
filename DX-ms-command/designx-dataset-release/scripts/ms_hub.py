"""ModelScope Dataset reads, pinned snapshots and publication entry points."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from modelscope_hub import HubApi, HubConfig, errors


ENDPOINT = 'https://www.modelscope.cn'
SHA = re.compile('[0-9a-f]{40}')


class HubError(ValueError):
    def __init__(self, message, status_code=None):
        self.response = SimpleNamespace(status_code=status_code)
        super().__init__(message)


class RepositoryNotFoundError(HubError):
    pass


class EntryNotFoundError(HubError):
    pass


class LocalEntryNotFoundError(HubError):
    pass


@dataclass(frozen=True)
class FileAddition:
    path_in_repo: str
    path_or_fileobj: Path | str | bytes


@contextmanager
def _translate(action, missing=EntryNotFoundError):
    """Keep HTTP status for command handlers without exposing signed URLs."""
    try:
        yield
    except errors.NotExistError as exc:
        raise missing(f'ModelScope could not find {action}.', exc.status_code or 404) from exc
    except (errors.NetworkError, errors.CacheNotFound) as exc:
        raise LocalEntryNotFoundError(f'Cannot reach or read {action}.') from exc
    except errors.HubError as exc:
        status = getattr(exc, 'status_code', None)
        if isinstance(exc, errors.AuthenticationError):
            status = 401
        elif isinstance(exc, errors.PermissionDeniedError):
            status = 403
        raise HubError(f'ModelScope failed for {action} ({type(exc).__name__}).', status) from exc


def get_token():
    """Use the ModelScope SDK's environment / CLI token resolution."""
    return HubConfig(endpoint=ENDPOINT).token


def validate_repo_id(repo_id):
    if (not isinstance(repo_id, str) or not re.fullmatch(r'[\w.-]+/[\w.-]+', repo_id, re.ASCII)
            or any(part.startswith(('.', '-')) or part.endswith(('.', '.git')) for part in repo_id.split('/'))):
        raise ValueError('Expected a ModelScope Dataset ID in the form owner/dataset.')


def _dataset(repo_id, repo_type):
    validate_repo_id(repo_id)
    if repo_type != 'dataset':
        raise ValueError('DesignX only uses ModelScope datasets.')


def _path(name):
    if (not isinstance(name, str) or any(part in ('', '.', '..') for part in name.split('/'))
            or re.search(r'[\\:\x00-\x1f]', name)):
        raise ValueError('Expected a file path relative to the Dataset root.')


class ModelScopeApi:
    def __init__(self, endpoint=ENDPOINT, token=None):
        if endpoint.rstrip('/') != ENDPOINT:
            raise ValueError('Use the official ModelScope endpoint.')
        self.endpoint = ENDPOINT
        self.config = HubConfig(endpoint=ENDPOINT, token=token)
        self.token = self.config.token
        self.client = HubApi(config=self.config)
        self._trees = {}

    def whoami(self):
        with _translate('the signed-in ModelScope account'):
            user = self.client.whoami()
        if not user.username:
            raise HubError('ModelScope did not return an account name.', 401)
        return {'name': user.username}

    def _git(self, *args, cwd=None):
        # Try public access first. Only request Git credentials for private reads.
        from ms_write import git_env
        anonymous = SimpleNamespace(endpoint=self.endpoint, token=None)
        try:
            for identity in ([anonymous, self] if self.token else [anonymous]):
                result = subprocess.run(['git', *args], cwd=cwd, env=git_env(identity),
                                        stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
                if not result.returncode:
                    return result.stdout.decode('utf-8', errors='replace')
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise HubError('Git could not inspect the ModelScope Dataset.') from exc
        raise HubError('Cannot read ModelScope Git history. Check the revision, network and Dataset access.')

    def _resolve(self, repo_id, revision):
        revision = revision or 'master'
        if SHA.fullmatch(revision):
            return revision
        if not re.fullmatch(r'[\w./-]+', revision) or '..' in revision or revision.startswith('-'):
            raise ValueError('Invalid Dataset revision.')
        branch, tag = f'refs/heads/{revision}', f'refs/tags/{revision}'
        refs = self._git('ls-remote', f'{self.endpoint}/datasets/{repo_id}.git', branch, tag, tag + '^{}')
        names = {ref: oid for oid, ref in (row.split('\t', 1) for row in refs.splitlines())}
        sha = names.get(branch) or names.get(tag + '^{}') or names.get(tag)
        if not sha or not SHA.fullmatch(sha):
            raise HubError(f'Missing ModelScope revision {repo_id}@{revision}.', 404)
        return sha

    def dataset_info(self, repo_id, revision=None, expand=None):
        validate_repo_id(repo_id)
        with _translate(repo_id, RepositoryNotFoundError):
            info = self.client.get_repo(repo_id, 'dataset')
        return SimpleNamespace(sha=self._resolve(repo_id, revision), private=info.private,
                               gated=info.gated or info.login_required)

    def list_repo_commits(self, repo_id, *, revision, repo_type='dataset'):
        """Read commit subjects and ancestry without checking out any templates."""
        _dataset(repo_id, repo_type)
        sha = self._resolve(repo_id, revision)
        with TemporaryDirectory(prefix='designx-ms-history-') as tmp:
            self._git('init', '--bare', '--quiet', '--template=', '.', cwd=tmp)
            self._git('fetch', '--no-tags', '--filter=tree:0', f'{self.endpoint}/datasets/{repo_id}.git',
                      sha, cwd=tmp)
            history = self._git('log', '--topo-order', '--format=%H%x09%s', sha, cwd=tmp)
        return [SimpleNamespace(commit_id=oid, title=subject)
                for oid, subject in (line.split('\t', 1) for line in history.rstrip('\n').split('\n'))]

    def get_paths_info(self, repo_id, paths, *, revision, repo_type='dataset'):
        _dataset(repo_id, repo_type)
        paths = list(paths)
        for path in paths:
            _path(path)
        sha = self._resolve(repo_id, revision)
        recursive = any('/' in p for p in paths)
        key = repo_id, sha, recursive
        if key not in self._trees:
            with _translate(f'{repo_id}@{sha}'):
                rows = self.client.list_repo_files(repo_id, 'dataset', revision=sha, recursive=recursive)
                # The SDK only paginates recursive Dataset listings.
                if not recursive and len(rows) >= 100:
                    rows = self.client.list_repo_files(repo_id, 'dataset', revision=sha)
            self._trees[key] = {row.path: row for row in rows}
        result = []
        for path in paths:
            row = self._trees[key].get(path)
            if not row:
                continue
            if row.type == 'tree':
                result.append(SimpleNamespace(path=path))
                continue
            # ModelScope supplies content SHA-256 for both LFS and inline files.
            if not re.fullmatch(r'[0-9a-f]{64}', row.sha256 or ''):
                raise HubError(f'Missing SHA-256 for {repo_id}@{sha}/{path}.')
            result.append(SimpleNamespace(path=path, size=row.size, blob_id=row.sha256,
                                          lfs=SimpleNamespace(sha256=row.sha256)))
        return result

    def create_repo(self, repo_id, *, repo_type='dataset', private=False, exist_ok=False):
        _dataset(repo_id, repo_type)
        with _translate(repo_id, RepositoryNotFoundError):
            if exist_ok:
                try:
                    return self.client.get_repo(repo_id, 'dataset')
                except errors.NotExistError:
                    pass
            return self.client.create_repo(repo_id, 'dataset', visibility='private' if private else 'public')

    def create_commit(self, **kwargs):
        from ms_write import create_commit
        return create_commit(self, **kwargs)


def download_file(repo_id, filename, *, revision=None, repo_type='dataset', endpoint=ENDPOINT, token=None):
    """Use only immutable snapshots, isolated from pre-SDK flat caches."""
    _dataset(repo_id, repo_type)
    _path(filename)
    api = ModelScopeApi(endpoint=endpoint, token=token)
    sha = api._resolve(repo_id, revision)
    with _translate(f'{repo_id}@{sha}/{filename}'):
        return api.client.download_file(repo_id, 'dataset', filename, revision=sha,
                                        cache_dir=api.config.cache_dir / 'designx')

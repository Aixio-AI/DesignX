"""Publish one ModelScope Dataset commit against an exact reviewed parent."""

import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace


HUB = 'https://www.modelscope.cn'
SHA = r'[0-9a-f]{40}'


def git_env(api):
    """Scope Git authentication to the ModelScope host and this process tree."""
    if api.endpoint.rstrip('/') != HUB:
        raise ValueError('Expected the ModelScope China endpoint.')
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('GIT_', 'GCM_', 'MODELSCOPE_', 'DX_MS_'))}
    env.update(GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='https', GIT_LFS_SKIP_SMUDGE='1',
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    if not api.token:
        return env

    # A CLI login stores a Git credential separately from the API session.
    # For an explicit API token, ask the SDK for a matching, non-persisted one.
    from modelscope_hub import HubConfig
    config = HubConfig(endpoint=HUB)
    token = config.load_git_token() if api.token == config.load_token() else None
    if not token:
        try:
            token = api.client.legacy.login(api.token)[0].get('AccessToken')
        except Exception:
            raise ValueError('Could not authenticate Git. Sign in again with ms-hub login.') from None
    if not token or any(ch in token for ch in '\r\n\0'):
        raise ValueError('Sign in with ms-hub login using a token with Dataset write access.')
    # Git expands the environment variable only in the credential helper. No
    # credential is put in a subprocess argument, remote URL or config file.
    env.update(DX_MS_GIT_TOKEN=token, GIT_CONFIG_COUNT='1',
               GIT_CONFIG_KEY_0=f'credential.{HUB}.helper',
               GIT_CONFIG_VALUE_0='!f() { test "$1" != get || printf "%s\\n" '
                                  'username=oauth2 "password=$DX_MS_GIT_TOKEN"; }; f')
    return env


def _stage(git, files):
    """Build the new index without checking out any remote paths."""
    names = b''.join(name.encode() + b'\0' for name in files)
    attrs = git('check-attr', '--cached', '-z', '--stdin', 'filter', data=names).split(b'\0')
    filters = {p.decode(): v for p, v in zip(attrs[::3], attrs[2::3])}
    rules = set()
    lfs_objects = set()
    index = bytearray()

    def add(name, data=None, stream=None):
        oid = git('hash-object', '-w', '--stdin', data=data, stream=stream).strip()
        index.extend(b'100644 ' + oid + b'\t' + name.encode() + b'\0')

    for name, src in files.items():
        basename = name.rsplit('/', 1)[-1]
        pattern = {'catalog.json': 'catalog.json', 'search-index.sqlite3': 'search-index.sqlite3',
                   'operations.json': 'operations.json'}.get(basename)
        if name.endswith(('.zip', '.webp', '.gz', '.parquet', '.sqlite3')):
            pattern = '*' + Path(name).suffix
        if filters[name] == b'lfs' or pattern:
            if filters[name] != b'lfs':
                rules.add(pattern)
            if isinstance(src, bytes):
                pointer = git('lfs', 'clean', '--', name, data=src)
            else:
                with src.open('rb') as stream:
                    pointer = git('lfs', 'clean', '--', name, stream=stream)
            match = re.search(rb'^oid sha256:([0-9a-f]{64})$', pointer, re.MULTILINE)
            if not match:
                raise ValueError(f'Git LFS could not stage {name}.')
            lfs_objects.add(match.group(1))
            add(name, data=pointer)
        elif isinstance(src, bytes):
            add(name, data=src)
        else:
            with src.open('rb') as stream:
                add(name, stream=stream)

    if rules:
        existing = git('show', ':.gitattributes') if git('ls-files', '--', '.gitattributes') else b''
        if existing and not existing.endswith(b'\n'):
            existing += b'\n'
        extra = ''.join(f'{p} filter=lfs diff=lfs merge=lfs -text\n' for p in sorted(rules))
        add('.gitattributes', data=existing + extra.encode())
    git('update-index', '-z', '--index-info', data=bytes(index))
    return lfs_objects


def create_commit(api, *, repo_id, repo_type, operations, commit_message, parent_commit, revision='master'):
    """Upload the changed LFS objects first, then publish a single fast-forward."""
    if repo_type != 'dataset' or not re.fullmatch(r'[\w.-]+/[\w.-]+', repo_id, re.ASCII) or any(
            part in ('.', '..') for part in repo_id.split('/')):
        raise ValueError('Expected a ModelScope Dataset ID.')
    if not api.token or not re.fullmatch(SHA, parent_commit or ''):
        raise ValueError('A signed-in account and a full parent SHA are required.')
    if not revision or revision.startswith('-') or re.fullmatch(SHA, revision):
        raise ValueError('Choose a Dataset branch to publish to.')
    files = {}
    for op in operations:
        name = op.path_in_repo
        if (not isinstance(name, str) or re.search(r'[\\:\x00-\x1f]', name)
                or any(part.casefold() in ('', '.', '..', '.git', '.gitattributes', '.lfsconfig')
                       for part in name.split('/')) or name in files):
            raise ValueError('Invalid or duplicate Dataset file path.')
        value = op.path_or_fileobj
        files[name] = value if isinstance(value, bytes) else Path(value)
    if not files:
        raise ValueError('Supply at least one Dataset file.')

    env = git_env(api)
    user = api.whoami()['name']
    env.update(GIT_AUTHOR_NAME=user, GIT_COMMITTER_NAME=user,
               GIT_AUTHOR_EMAIL=f'{user}@users.noreply.modelscope.cn',
               GIT_COMMITTER_EMAIL=f'{user}@users.noreply.modelscope.cn',
               DX_MS_PARENT=parent_commit)
    ref = 'refs/heads/' + revision
    url = f'{HUB}/datasets/{repo_id}.git'
    with TemporaryDirectory(prefix='designx-ms-git-') as temp:
        def git(*args, data=None, stream=None):
            result = subprocess.run(['git', *args], cwd=temp, env=env, input=data, stdin=stream,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                # Do not relay transport traces, which can contain credentials.
                if args[0] == 'push':
                    raise ValueError('Push failed. Verify the destination head and permissions before retrying.')
                raise ValueError(f'Git {args[0]} failed. Check Git, Git LFS, the branch and Dataset access.')
            return result.stdout

        git('init', '--quiet', '--template=')
        git('check-ref-format', ref)
        git('lfs', 'version')
        git('remote', 'add', 'origin', url)
        git('config', 'lfs.url', url + '/info/lfs')
        git('config', 'lfs.pushurl', url + '/info/lfs')
        git('fetch', '--quiet', '--no-tags', '--depth=1', 'origin', ref)
        if git('rev-parse', 'FETCH_HEAD').decode().strip() != parent_commit:
            raise ValueError('The Dataset branch moved. Review the latest revision before publishing.')
        git('read-tree', parent_commit)
        objects = _stage(git, files)
        tree = git('write-tree').decode().strip()
        if tree == git('rev-parse', parent_commit + '^{tree}').decode().strip():
            return SimpleNamespace(oid=parent_commit)
        oid = git('commit-tree', tree, '-p', parent_commit, data=commit_message.encode()).decode().strip()
        if objects:
            git('lfs', 'push', '--object-id', 'origin', '--stdin', data=b'\n'.join(sorted(objects)) + b'\n')
        # The advertised parent must match even if another writer rewound or
        # deleted the branch during LFS upload. Git checks it again on receipt.
        hook = Path(temp) / '.git/hooks/pre-push'
        hook.parent.mkdir(exist_ok=True)
        hook.write_bytes(b'#!/bin/sh\nread src oid dst old && test "$old" = "$DX_MS_PARENT"\n')
        hook.chmod(0o700)
        git('push', '--porcelain', 'origin', f'{oid}:{ref}')
        return SimpleNamespace(oid=oid)

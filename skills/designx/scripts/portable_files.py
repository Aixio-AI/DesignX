"""File operations shared by DesignX on Windows, macOS and Linux."""

import errno
import os
from pathlib import Path
import re
import shutil
import stat
import unicodedata


_RESERVED = re.compile(r'(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])', re.I)
_UNSUPPORTED_LINK = {errno.EXDEV, errno.ENOSYS, errno.EPERM, errno.EACCES, errno.EMLINK,
                     errno.ENOTSUP, errno.EOPNOTSUPP}


def is_portable_path(name):
    """Check a slash-separated Dataset path before materializing it on any host."""
    if not isinstance(name, str) or re.search(r'[\x00-\x1f\\:*?"<>|]', name):
        return False
    for part in name.split('/'):
        if not part or part.endswith((' ', '.')) or _RESERVED.fullmatch(part.partition('.')[0].rstrip()):
            return False
    return True


def portable_path_key(name):
    """Treat case and composed/decomposed Unicode aliases as the same file."""
    return unicodedata.normalize('NFC', name).casefold()


def template_paths_by_id(paths):
    """A logical catalog has one path per template ID, across all categories."""
    by_id = {}
    for path in paths:
        if not is_portable_path(path):
            raise ValueError(f'Invalid relative template path: {path!r}')
        item = portable_path_key(path.rsplit('/', 1)[-1])
        if item in by_id:
            raise ValueError(f'Duplicate template ID {item}: {by_id[item]} and {path}')
        by_id[item] = path
    return by_id


def checked_child(root, name):
    """Return a portable child path without traversing symlinks or Windows junctions."""
    if not is_portable_path(name):
        raise ValueError(f'Expected a portable relative path, got {name!r}.')
    path = Path(root)
    for part in ('', *name.split('/')):
        path = path / part
        try:
            info = path.lstat()
        except FileNotFoundError:
            return Path(root) / name
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, 'st_reparse_tag', None) == getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', 0xA0000003)):
            raise ValueError(f'Refusing to traverse a symbolic link or junction at {path}.')
    return path


def install_new(source, target):
    """Install a staged file without overwriting. Return its identity for rollback.

    Prefer a hard link for atomic visibility. exFAT, some network filesystems and
    cross-volume transfers need an exclusive copy instead.
    """
    source, target = Path(source), Path(target)
    identity = source.stat()
    try:
        os.link(source, target)
    except (AttributeError, NotImplementedError):
        pass
    except OSError as error:
        if error.errno not in _UNSUPPORTED_LINK and getattr(error, 'winerror', None) not in (1, 50, 1314):
            raise
    else:
        return identity

    created = None
    try:
        with source.open('rb') as reader, target.open('xb') as writer:
            created = os.fstat(writer.fileno())
            shutil.copyfileobj(reader, writer)
    except BaseException:
        if created is not None:
            try:
                if os.path.samestat(created, target.lstat()):
                    target.unlink()
            except FileNotFoundError:
                pass
        raise
    return created


def sqlite_read_uri(path, *, immutable=False):
    """Address a local file or Windows UNC share without a SQLite URI authority."""
    uri = Path(path).resolve().as_uri()
    if uri.startswith('file://') and not uri.startswith('file:///'):
        uri = 'file:////' + uri[len('file://'):]
    return uri + '?mode=ro' + ('&immutable=1' if immutable else '')

"""Serialize DesignX record changes across both platforms and local archiving."""
from contextlib import contextmanager
import os
import stat


@contextmanager
def archive_lock(directory):
    path = directory / '.archive.lock'
    if path.is_symlink():
        raise ValueError(f'Use a regular archive lock at {path}.')
    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags, 0o644), 'rb+') as lock:
        fd = lock.fileno()
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f'Use a regular archive lock at {path}.')
        if os.name == 'nt':
            import errno
            import msvcrt

            # A first download can outlast the CRT's ten lock attempts.
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
                    break
                except OSError as error:
                    if error.errno != errno.EDEADLK:
                        raise
            try:
                yield
            finally:
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX)
            yield

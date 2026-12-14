"""Set a stable pipe encoding in standalone CLI entry points."""

import sys


def configure_utf8(*, stdin=False):
    """Keep JSON readable when a Windows host redirects a process through pipes."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if stdin and hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")

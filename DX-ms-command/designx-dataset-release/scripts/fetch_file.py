"""Retrieve a pinned ModelScope Dataset file without overwriting local edits."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile

from fetch_catalog import DEFAULT_SOURCE, HUB, parse_source
from iteration import is_relative_path, require
from portable_files import install_new


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fetch_file(source, revision, filename, output, expected=None):
    repo, pinned, folder = parse_source(source)
    require(re.fullmatch('[0-9a-f]{40}', revision) and pinned in (None, revision),
            'Supply one matching full ModelScope commit SHA.')
    require(is_relative_path(filename), 'Expected a Dataset-relative file path.')
    require(expected is None or re.fullmatch('[0-9a-f]{64}', expected), 'Expected a lowercase SHA-256.')
    path = f'{folder}/{filename}' if folder else filename
    output = output.expanduser().absolute()
    require(not output.is_symlink(), f'Cannot write through {output}.')
    present = output.is_file()
    if not (present and expected):
        from ms_hub import download_file
        cached = Path(download_file(repo, filename=path, revision=revision, repo_type='dataset', endpoint=HUB))
        actual = digest(cached)
        require(expected is None or actual == expected, f'Checksum mismatch for {path}.')
        expected = actual
        if not present:
            output.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
                staged = Path(scratch) / 'download'
                shutil.copyfile(cached, staged)
                require(digest(staged) == expected, 'Local copy failed verification.')
                install_new(staged, output)
    require(digest(output) == expected, f'Existing file differs at {output}. Choose a new output path.')
    return {'status': 'reused' if present else 'downloaded', 'repo_id': repo, 'revision': revision,
            'file': path, 'output': str(output), 'sha256': expected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', default=DEFAULT_SOURCE)
    parser.add_argument('--revision', required=True)
    parser.add_argument('--file', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--sha256', help='Expected SHA-256, e.g. from browse/templates.json')
    args = parser.parse_args()
    try:
        print(json.dumps(fetch_file(args.source, args.revision, args.file, args.output, args.sha256)))
    except (ImportError, OSError, ValueError) as error:
        parser.exit(1, f'Error: {error}\n')


if __name__ == '__main__':
    main()

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'skills' / 'designx' / 'scripts'))
from portable_files import is_portable_path, portable_path_key


OPERATIONS = ('add', 'update', 'delete')
VERSION = r'v[0-9]+\.[0-9]+\.[0-9]+'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_object(text):
    value = json.loads(text)
    require(isinstance(value, dict), 'Expected a JSON object')
    return value


def read_rows(path):
    with path.open(encoding='utf-8') as source:
        for number, line in enumerate(source, start=1):
            if line.strip():
                try:
                    yield read_object(line)
                except ValueError as error:
                    raise ValueError(f'{path}:{number}: {error}') from error


def is_relative_path(path):
    return (isinstance(path, str) and not set(path.split('/')).intersection({'', '.', '..'})
            and '\\' not in path and '\0' not in path and not re.match(r'^[A-Za-z]:', path))


def load_inventory(path):
    if path is None:
        return {}

    inventory = {}
    keys = set()
    for row in read_rows(path):
        item_path = row.get('path')
        require(is_portable_path(item_path), f'{path}: Invalid relative path {item_path!r}')
        key = portable_path_key(item_path)
        require(key not in keys, f'{path}: Duplicate or colliding path {item_path!r}')
        keys.add(key)
        size = row.get('size')
        digest = row.get('sha256')
        require(type(size) is int and size >= 0, f'{path}: Invalid size for {item_path!r}')
        require(
            isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest),
            f'{path}: Invalid SHA-256 for {item_path!r}',
        )
        inventory[item_path] = {'size': size, 'sha256': digest}
    return inventory


def compare(before, after):
    changes = []
    counts = dict.fromkeys(OPERATIONS, 0)
    download_bytes = 0
    for path in sorted(before.keys() | after.keys()):
        old = before.get(path)
        new = after.get(path)
        if old == new:
            continue
        operation = 'add' if old is None else 'delete' if new is None else 'update'
        row = {'op': operation, 'path': path}
        if old is not None:
            row['before'] = old
        if new is not None:
            row['after'] = new
            download_bytes += new['size']
        changes.append(row)
        counts[operation] += 1
    return changes, {'file_counts': counts, 'download_bytes': download_bytes}


def write_changes(output, changes):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='w', encoding='utf-8', newline='\n', dir=output.parent, delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            for row in changes:
                temporary.write(json.dumps(row, ensure_ascii=False) + '\n')
        temporary_path.replace(output)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def validate_pointer(pointer, label):
    require(isinstance(pointer, dict) and 'version' in pointer, f'Invalid {label} pointer')
    revision = pointer.get('revision')
    require(isinstance(revision, str) and re.fullmatch(r'[0-9a-f]{40}', revision), f'Invalid {label} SHA')
    version = pointer['version']
    if pointer.get('legacy') is True:
        require(version is None or (isinstance(version, str) and version.strip()), f'Invalid legacy {label} label')
    else:
        require(isinstance(version, str) and re.fullmatch(VERSION, version), f'Invalid {label} version')


def validate_managed_paths(release, inventory, changes):
    roots = release.get('data_roots')
    require(isinstance(roots, list) and roots, 'Missing data_roots')
    for prefix in roots:
        require(prefix == '' or (isinstance(prefix, str) and prefix.endswith('/') and is_relative_path(prefix[:-1])),
                f'Invalid data root {prefix!r}')
    license_name = release.get('license')
    require(isinstance(license_name, str) and license_name.strip(), 'Missing release license')
    excluded = {'.git', '.designx', 'README.md', '.gitattributes', license_name}
    for path in inventory.keys() | {row['path'] for row in changes}:
        require(path not in ('.git', '.designx') and not path.startswith(('.git/', '.designx/')),
                f'Reserved path {path!r}')
        in_explicit_root = any(prefix and path.startswith(prefix) for prefix in roots)
        in_repo_root = '' in roots and path not in excluded and not re.fullmatch(r'LICENSE(?:\..+)?', path, re.I)
        require(in_explicit_root or in_repo_root, f'Path is outside data_roots: {path!r}')


def validate_counts(declared, observed, label):
    require(isinstance(declared, dict) and all(type(count) is int for count in declared.values())
            and declared == observed, f'{label} counts disagree with changes')


def validate_sample_counts(directory, declared):
    path = directory / 'sample-changes.jsonl'
    if declared is None:
        require(not path.exists(), 'sample-changes.jsonl requires sample_counts')
        return
    require(path.is_file(), 'sample_counts requires sample-changes.jsonl')
    observed = dict.fromkeys(OPERATIONS, 0)
    seen = set()
    for row in read_rows(path):
        operation = row.get('op')
        sample_id = row.get('sample_id')
        require(operation in OPERATIONS, 'Invalid sample change operation')
        require(isinstance(sample_id, str) and sample_id.strip(), 'Missing sample_id')
        require(sample_id not in seen, f'Duplicate sample change for {sample_id!r}')
        seen.add(sample_id)
        observed[operation] += 1
    validate_counts(declared, observed, 'Sample')


def check_candidate(directory, baseline):
    release = read_object((directory / 'release.json').read_text(encoding='utf-8'))
    record = read_object((directory / 'iteration.json').read_text(encoding='utf-8'))
    require(release.get('protocol') == 'designx-dataset/1', 'Invalid release protocol')
    require(record.get('protocol') == 'designx-iteration/1', 'Invalid iteration protocol')
    require(record.get('status') == 'passed', 'Iteration has not passed validation')

    for field in ('repo_id', 'version'):
        require(record.get(field) == release.get(field), f'Iteration and release disagree on {field}')
    for field in ('repo_id', 'version', 'run_id', 'goal'):
        value = record.get(field)
        require(isinstance(value, str) and value.strip(), f'Missing {field}')
    require(re.fullmatch(VERSION, record['version']), 'Invalid version')

    require('previous' in release and 'base' in record, 'Missing baseline declaration')
    previous = release['previous']
    require(record['base'] == previous, 'Iteration and release disagree on baseline')
    require((baseline is None) == (previous is None), 'Provide --before when a baseline is declared')
    if previous is not None:
        validate_pointer(previous, 'baseline')
    if 'intake' in record:
        validate_pointer(record['intake'], 'intake')

    for field in ('scope', 'open_items', 'next_actions'):
        items = record.get(field)
        require(isinstance(items, list) and all(isinstance(item, str) and item.strip() for item in items),
                f'Invalid {field}')
    require(record['scope'], 'Missing iteration scope')
    method = record.get('method')
    require(isinstance(method, dict) and isinstance(method.get('summary'), str) and method['summary'].strip(),
            'Missing method summary')

    checks = record.get('checks')
    require(isinstance(checks, list), 'Missing checks')
    required_count = 0
    for check in checks:
        require(isinstance(check, dict), 'Invalid check')
        identifier = check.get('id')
        require(isinstance(identifier, str) and identifier.strip(), 'Missing check ID')
        require(type(check.get('required')) is bool, f'{identifier}: Missing required flag')
        require(check.get('status') in ('passed', 'failed', 'pending'), f'{identifier}: Invalid status')
        if check['required']:
            required_count += 1
            require(check['status'] == 'passed', f'{identifier}: Required check did not pass')
            require(check.get('evidence') not in (None, '', [], {}), f'{identifier}: Missing evidence')
    require(required_count, 'At least one required check is needed')

    inventory = load_inventory(directory / 'inventory.jsonl')
    changes, summary = compare(load_inventory(baseline), inventory)
    validate_managed_paths(release, inventory, changes)
    logged = list(read_rows(directory / 'changes.jsonl'))
    require(all(isinstance(row.get('path'), str) for row in logged), 'Change record is missing a path')
    require(sorted(logged, key=lambda row: row['path']) == changes,
            'changes.jsonl disagrees with the inventory difference')
    validate_counts(release.get('file_counts'), summary['file_counts'], 'Release file')
    validate_sample_counts(directory, release.get('sample_counts'))
    return {'status': 'passed', **summary}


def main():
    parser = argparse.ArgumentParser(description='Compare DesignX inventories and check AI iteration records.')
    commands = parser.add_subparsers(dest='command', required=True)

    diff = commands.add_parser('diff', help='Compare two release inventories')
    diff.add_argument('after', type=Path)
    diff.add_argument('--before', type=Path)
    diff.add_argument('--output', type=Path)

    check = commands.add_parser('check', help='Validate a candidate release directory')
    check.add_argument('directory', type=Path)
    check.add_argument('--before', type=Path)

    arguments = parser.parse_args()
    try:
        if arguments.command == 'diff':
            changes, summary = compare(load_inventory(arguments.before), load_inventory(arguments.after))
            if arguments.output is not None:
                inputs = [path.resolve() for path in (arguments.before, arguments.after) if path is not None]
                require(arguments.output.resolve() not in inputs, 'Output must not overwrite an inventory')
                write_changes(arguments.output, changes)
        else:
            summary = check_candidate(arguments.directory, arguments.before)
    except (OSError, ValueError) as error:
        parser.exit(1, f'Error: {error}\n')
    print(json.dumps(summary, ensure_ascii=sys.stdout.encoding != 'utf-8'))


if __name__ == '__main__':
    main()

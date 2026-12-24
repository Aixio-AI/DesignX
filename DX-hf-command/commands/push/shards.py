"""Allocate stable template positions and check the sequential Hugging Face release format."""
from collections import Counter
from collections.abc import Iterable
import re


LEGACY_MANIFEST = 'shards.json'
CAPACITY = 4000
_LOOKUP = 'browse/templates.parquet'
_TEMPLATE = re.compile(r'tpl-[0-9a-f]{20}')


def _number(sequence):
    if type(sequence) is not int or sequence < 1:
        raise ValueError('Expected a positive integer template sequence.')
    return (sequence - 1) // CAPACITY + 1


def prefix(sequence):
    return f'shards/{_number(sequence)}/'


def _check_id(item):
    if not isinstance(item, str) or not _TEMPLATE.fullmatch(item):
        raise ValueError(f'Invalid template ID in shard assignment: {item!r}.')


def _counts(sequences):
    if not isinstance(sequences, dict):
        raise ValueError('Expected an ID-to-sequence map in the shard manifest.')
    counts = Counter()
    for item, sequence in sequences.items():
        _check_id(item)
        counts[_number(sequence)] += 1
    if len(set(sequences.values())) != len(sequences):
        raise ValueError('Duplicate template sequence in the shard manifest.')
    return counts


def _group(number, count, pages, high):
    return {
        'number': number, 'path': f'shards/{number}/', 'templates': count, 'pages': pages,
        'first_sequence': (number - 1) * CAPACITY + 1, 'last_sequence': min(number * CAPACITY, high),
    }


def _read(data):
    """Check the manifest independently of browse rows before reusing any assignments."""
    keys = {'capacity', 'templates', 'lookup', 'shards', 'sequence_by_id'}
    if (not isinstance(data, dict) or not keys <= data.keys() <= keys | {'last_sequence', 'repo_id', 'revision'}
            or type(data['capacity']) is not int or data['capacity'] != CAPACITY
            or data['lookup'] != _LOOKUP or not isinstance(data['shards'], list)):
        raise ValueError('Invalid sequential shard manifest header.')
    if 'repo_id' in data and (not isinstance(data['repo_id'], str)
                              or not re.fullmatch(r'[\w.-]+/[\w.-]+', data['repo_id'], re.ASCII)):
        raise ValueError('Invalid repository in shard manifest.')
    if 'revision' in data and ('repo_id' not in data or not isinstance(data['revision'], str)
                               or not re.fullmatch('[0-9a-f]{40}', data['revision'])):
        raise ValueError('Expected a pinned asset commit SHA in the shard manifest.')
    sequences, groups = data['sequence_by_id'], data['shards']
    counts = _counts(sequences)
    if type(data['templates']) is not int or data['templates'] != len(sequences) or len(groups) != len(counts):
        raise ValueError('Incorrect template or shard count in the shard manifest.')
    fields = ('number', 'templates', 'pages', 'first_sequence', 'last_sequence')
    for group in groups:
        if not isinstance(group, dict) or any(type(group.get(key)) is not int for key in fields):
            raise ValueError('Invalid summary in the shard manifest.')
    # The final slot may be vacant, even when its entire shard has been retired.
    high = max(max(sequences.values(), default=0), max((g['last_sequence'] for g in groups), default=0))
    if 'last_sequence' in data:
        if type(data['last_sequence']) is not int or data['last_sequence'] < high:
            raise ValueError('Invalid last_sequence in the shard manifest.')
        high = data['last_sequence']
    for number, group in zip(sorted(counts), groups):
        count = counts[number]
        if group['pages'] < count or group != _group(number, count, group['pages'], high):
            raise ValueError(f'Incorrect summary or range for shard {number}.')
    return sequences, high


def allocate(previous, ids):
    """Keep surviving IDs in place and append unique new IDs in input order."""
    prior, high = _read(previous) if previous is not None else ({}, 0)
    if not isinstance(ids, Iterable) or isinstance(ids, (str, bytes)):
        raise ValueError('Expected a collection of template IDs.')
    active = {}
    for item in ids:
        _check_id(item)
        if item in prior:
            active[item] = prior[item]
        elif item not in active:
            high += 1
            active[item] = high
    return active


def _next_high(previous, sequences):
    if previous is None:
        return max(sequences.values(), default=0)
    prior, high = _read(previous)
    end = high + len(sequences.keys() - prior.keys())
    for item, sequence in sequences.items():
        if item in prior:
            if sequence != prior[item]:
                raise ValueError(f'{item}: existing template sequence may not change.')
        elif not high < sequence <= end:
            raise ValueError(f'{item}: new sequences must be consecutive after {high}.')
    return end


def _page_totals(sequences, rows, *, check_paths):
    if not isinstance(rows, Iterable) or isinstance(rows, (dict, str, bytes)):
        raise ValueError('Expected a collection of browse rows.')
    totals, seen = Counter(), set()
    for row in rows:
        item = row.get('id') if isinstance(row, dict) else None
        if not isinstance(item, str) or item not in sequences or item in seen:
            raise ValueError(f'Unexpected or duplicate template in shard browse rows: {item!r}.')
        seen.add(item)
        if type(row.get('pages')) is not int or row['pages'] < 1:
            raise ValueError(f'{item}: invalid browse page count.')
        sequence = sequences[item]
        totals[_number(sequence)] += row['pages']
        if check_paths:
            folder = prefix(sequence)
            if (row.get('download') != f'{folder}bundles/{item}.zip'
                    or row.get('preview') != f'{folder}previews/{item}/001.webp'):
                raise ValueError(f'{item}: incorrect shard download or preview path.')
    if len(seen) != len(sequences):
        raise ValueError('Browse rows are missing templates from the shard manifest.')
    return totals


def build_manifest(previous, sequences, rows, *, repo_id=None):
    """Summarize active templates without depending on browse ordering or asset paths."""
    counts = _counts(sequences)
    high = _next_high(previous, sequences)
    pages = _page_totals(sequences, rows, check_paths=False)
    groups = [_group(n, counts[n], pages[n], high) for n in sorted(counts)]
    data = {'capacity': CAPACITY, 'templates': len(sequences), 'lookup': _LOOKUP,
            'shards': groups, 'sequence_by_id': dict(sequences)}
    if repo_id is not None:
        data = {'repo_id': repo_id, **data}
    if high and (not groups or groups[-1]['last_sequence'] < high):
        data['last_sequence'] = high
    return data


def validate_manifest(data, rows, previous=None):
    """Allow sparse initial imports. For updates, verify the previous allocation boundary."""
    sequences, high = _read(data)
    if previous is not None:
        if high != _next_high(previous, sequences):
            raise ValueError('Incorrect final allocated sequence in the shard manifest.')
        if 'repo_id' in previous and previous['repo_id'].casefold() != data.get('repo_id', '').casefold():
            raise ValueError('Cannot reuse a shard sequence from another repository.')
    pages = _page_totals(sequences, rows, check_paths=True)
    if any(group['pages'] != pages[group['number']] for group in data['shards']):
        raise ValueError('Shard page counts differ from the root browse index.')

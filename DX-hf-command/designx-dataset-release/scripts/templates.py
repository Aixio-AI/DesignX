import argparse
from collections import Counter, defaultdict
import hashlib
import json
import sys
from pathlib import Path
import re

from fetch_catalog import DEFAULT_SOURCE
from iteration import is_relative_path, load_inventory, read_object, read_rows, require
from portable_files import checked_child, is_portable_path, portable_path_key


NAME = r'[A-Za-z0-9][A-Za-z0-9._-]*'
TEMPLATE_ID = r'tpl-[0-9a-f]{20}'
TARGET = DEFAULT_SOURCE


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def canonical_sha256(value):
    encoded = json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True, allow_nan=False)
    return hashlib.sha256(encoded.encode('utf-8')).hexdigest()


def asset_sha256(hashes):
    return canonical_sha256({'images': list(hashes), 'schema': 'designx-assets-v1'})


def hash_images(arguments):
    root = arguments.root.resolve(strict=True)
    require(root.is_dir(), 'Image root is not a directory')
    images = []
    for value in arguments.images:
        name = Path(value).as_posix()
        path = checked_child(root, name).resolve(strict=True)
        path.relative_to(root)
        require(path.is_file(), f'Expected an image file at {name!r}')
        digest = hashlib.sha256()
        with path.open('rb') as image:
            for chunk in iter(lambda: image.read(1024 * 1024), b''):
                digest.update(chunk)
        images.append({'path': name, 'sha256': digest.hexdigest()})
    digest = asset_sha256(image_hashes(images).values())
    return {'images': images, 'asset_sha256': digest, 'designx_ori_item_id': f'tpl-{digest[:20]}'}


def image_hashes(images):
    require(isinstance(images, list) and images, 'Each operation needs at least one image hash')
    result = {}
    keys = set()
    for image in images:
        require(isinstance(image, dict), 'Image entry must be an object')
        path = image.get('path')
        digest = image.get('sha256')
        require(is_portable_path(path), f'Invalid image path {path!r}')
        require(matches(digest, r'[0-9a-f]{64}'), f'Invalid SHA-256 for {path!r}')
        key = portable_path_key(path)
        require(key not in keys, f'Duplicate or colliding image path {path!r}')
        keys.add(key)
        result[path] = digest
    return result


def load_proposal(path):
    proposal = read_object(path.read_text(encoding='utf-8'))
    require(proposal.get('protocol') == 'designx-items-proposal/1', 'Invalid proposal protocol')
    require(matches(proposal.get('proposal_id'), NAME), 'Invalid proposal ID')
    source = proposal.get('source')
    target = proposal.get('target')
    require(isinstance(source, dict) and matches(source.get('repo_id'), f'{NAME}/{NAME}'), 'Invalid source repo')
    require(matches(source.get('revision'), r'[0-9a-f]{40}'), 'Source needs a full commit SHA')
    require(is_relative_path(source.get('items_path', 'items/metadata.jsonl')), 'Invalid source items path')
    require(isinstance(target, dict) and target.get('repo_id') == TARGET, f'Target must be {TARGET}')
    require(matches(target.get('base_revision'), r'[0-9a-f]{40}'), 'Target needs a full baseline SHA')
    operations = proposal.get('operations')
    require(isinstance(operations, list) and operations, 'Proposal is missing operations')
    seen = set()
    for operation in operations:
        require(isinstance(operation, dict), 'Operation must be an object')
        op_id = operation.get('op_id')
        require(matches(op_id, NAME) and op_id not in seen, f'Invalid or duplicate operation ID {op_id!r}')
        seen.add(op_id)
        require(matches(operation.get('item_id'), TEMPLATE_ID), f'{op_id}: Expected a 20-character DesignX item ID')
        require(operation.get('op') in ('add', 'delete'), f'{op_id}: Expected add or delete')
        require(isinstance(operation.get('reason'), str) and operation['reason'].strip(), f'{op_id}: Missing reason')
        if operation['op'] == 'add':
            require(matches(operation.get('source_item_id'), NAME), f'{op_id}: Invalid source item ID')
            require(isinstance(operation.get('license'), str) and operation['license'].strip(), f'{op_id}: Missing license')
        images = image_hashes(operation.get('images'))
        if operation['op'] == 'add':
            digest = asset_sha256(images.values())
            require(operation['item_id'] == f'tpl-{digest[:20]}', f'{op_id}: Item ID disagrees with the asset SHA-256')
    return proposal


def index_rows(path, key):
    indexed = {}
    if path is not None:
        for row in read_rows(path):
            value = row.get(key)
            require(isinstance(value, str) and value and value not in indexed, f'{path}: Invalid or duplicate {key}')
            indexed[value] = row
    return indexed


def item_image_hashes(row, inventory):
    names = []
    for field, value in row.items():
        if value is None:
            continue
        if field == 'file_name' or field.endswith('_file_name'):
            names.append(value)
        if field == 'file_names' or field.endswith('_file_names'):
            require(isinstance(value, list), f'{row["item_id"]}: Invalid {field}')
            names.extend(value)
    require(names, f'{row["item_id"]}: No image references')
    images = {}
    for name in names:
        require(is_relative_path(name), f'{row["item_id"]}: Invalid image path {name!r}')
        image_path = f'items/{name}'
        require(image_path in inventory, f'{row["item_id"]}: {image_path} not listed in inventory')
        images[image_path] = inventory[image_path]['sha256']
    return images


def plan(arguments):
    proposal = load_proposal(arguments.proposal)
    operations = proposal['operations']
    selected = set(arguments.select)
    unknown = selected.difference(row['op_id'] for row in operations)
    require(not unknown, f'Unknown operation IDs: {", ".join(sorted(unknown))}')
    ledger = index_rows(arguments.ledger, 'event_id')
    base = index_rows(arguments.base_items, 'item_id')
    current = index_rows(arguments.current_items, 'item_id')
    base_files = load_inventory(arguments.base_inventory)
    files = load_inventory(arguments.current_inventory)
    current_hashes = {item_id: item_image_hashes(row, files) for item_id, row in current.items()}
    duplicates = defaultdict(set)
    for item_id, images in current_hashes.items():
        for digest in images.values():
            duplicates[digest].add(item_id)

    proposal_sha = canonical_sha256(proposal)
    event_prefix = f'{proposal["source"]["repo_id"]}/{proposal["proposal_id"]}/'
    targets = Counter(row['item_id'] for row in operations
                      if row['op_id'] in selected and event_prefix + row['op_id'] not in ledger)
    result = []
    for operation in operations:
        op_id = operation['op_id']
        item_id = operation['item_id']
        event_id = event_prefix + op_id
        images = image_hashes(operation['images'])
        matches_by_hash = [
            {'sha256': digest, 'item_ids': sorted(duplicates[digest] - {item_id})}
            for digest in sorted(set(images.values())) if duplicates[digest] - {item_id}
        ]
        row = {'op_id': op_id, 'event_id': event_id, 'op': operation['op'], 'item_id': item_id,
               'selected': op_id in selected, 'asset_sha256': asset_sha256(images.values()),
               'matches_by_hash': matches_by_hash}
        if event_id in ledger:
            if ledger[event_id].get('proposal_sha256') == proposal_sha:
                row['status'] = 'already-applied'
            else:
                row.update(status='conflict', reason='proposal-id-reused-for-changed-content')
        elif op_id in selected and targets[item_id] > 1:
            row.update(status='conflict', reason='multiple-selected-operations-for-this-item')
        elif operation['op'] == 'add' and item_id in current:
            same_assets = asset_sha256(current_hashes[item_id].values()) == row['asset_sha256']
            reason = 'template-assets-already-present' if same_assets else 'central-id-collision'
            row.update(status='conflict', reason=reason)
        elif operation['op'] == 'delete':
            if item_id not in base or images != item_image_hashes(base[item_id], base_files):
                row.update(status='conflict', reason='delete-does-not-match-the-pinned-baseline')
            elif current.get(item_id) != base[item_id] or current_hashes.get(item_id) != images:
                row.update(status='conflict', reason='central-item-changed-after-baseline')
        row.setdefault('status', 'ready' if row['selected'] else 'pending')
        result.append(row)
    return {'proposal_sha256': proposal_sha, 'operations': result}


def replay(arguments):
    items = index_rows(arguments.initial, 'item_id')
    ledger = index_rows(arguments.ledger, 'event_id')
    for event in ledger.values():
        event_id = event['event_id']
        item_id = event.get('item_id')
        operation = event.get('op')
        before, after = event.get('before'), event.get('after')
        require('before' in event and 'after' in event, f'{event_id}: Missing item snapshot')
        require(isinstance(item_id, str) and item_id, f'{event_id}: Missing item ID')
        require(operation in ('add', 'delete', 'update'), f'{event_id}: Invalid operation')
        require(before == items.get(item_id), f'{event_id}: Item state differs from before')
        require((before is None) == (operation == 'add'), f'{event_id}: Invalid before state')
        if operation == 'delete':
            require(after is None, f'{event_id}: Delete must have no after state')
            image_hashes(event.get('images'))
            del items[item_id]
        else:
            require(isinstance(after, dict) and after.get('item_id') == item_id, f'{event_id}: Invalid after state')
            if operation == 'update':
                image_hashes(event.get('images_before'))
                image_hashes(event.get('images_after'))
            else:
                image_hashes(event.get('images'))
            items[item_id] = after
    return (items[item_id] for item_id in sorted(items))


def main():
    parser = argparse.ArgumentParser(description='Review and replay DesignX template operations.')
    commands = parser.add_subparsers(dest='command', required=True)
    hashes = commands.add_parser('hash', help='Hash each listed image and the ordered template')
    hashes.add_argument('--root', type=Path, default=Path('.'))
    hashes.add_argument('images', nargs='+')
    review = commands.add_parser('plan', help='Preview selected operations without changing files')
    review.add_argument('proposal', type=Path)
    review.add_argument('--select', action='append', default=[])
    for option in ('base-items', 'base-inventory', 'current-items', 'current-inventory', 'ledger'):
        review.add_argument(f'--{option}', type=Path, required=True)
    history = commands.add_parser('replay', help='Rebuild the active item index from applied events')
    history.add_argument('ledger', type=Path)
    history.add_argument('--initial', type=Path)
    arguments = parser.parse_args()
    try:
        if arguments.command == 'hash':
            print(json.dumps(hash_images(arguments), ensure_ascii=sys.stdout.encoding != 'utf-8', indent=2))
        elif arguments.command == 'plan':
            print(json.dumps(plan(arguments), ensure_ascii=sys.stdout.encoding != 'utf-8', indent=2))
        else:
            for row in replay(arguments):
                print(json.dumps(row, ensure_ascii=sys.stdout.encoding != 'utf-8'))
    except (OSError, ValueError) as error:
        parser.exit(1, f'Error: {error}\n')


if __name__ == '__main__':
    main()

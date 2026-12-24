"""Sequential shard allocation and root browse consistency, independent of either Hub SDK."""
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('hf_shards', ROOT / 'DX-hf-command/commands/push/shards.py')
shards = module_from_spec(spec)
spec.loader.exec_module(shards)
A, B, C, D = (f'tpl-{n:020x}' for n in range(4))


def rows(sequences):
    return [
        {'id': item, 'pages': 3 if item == A else 1,
         'download': f'shards/{(seq - 1) // 4000 + 1}/bundles/{item}.zip',
         'preview': f'shards/{(seq - 1) // 4000 + 1}/previews/{item}/001.webp'}
        for item, seq in sequences.items()
    ]


def manifest(sequences, previous=None):
    return shards.build_manifest(previous, sequences, rows(sequences))


class ShardTest(unittest.TestCase):
    def test_first_release(self):
        sequences = shards.allocate(None, iter([B, A, B]))
        self.assertEqual(sequences, {B: 1, A: 2})
        data = shards.build_manifest(None, sequences, [{'id': A, 'pages': 3}, {'id': B, 'pages': 1}])
        self.assertEqual(data, {
            'capacity': 4000, 'templates': 2, 'lookup': 'browse/templates.parquet',
            'shards': [{'number': 1, 'path': 'shards/1/', 'templates': 2, 'pages': 4,
                        'first_sequence': 1, 'last_sequence': 2}],
            'sequence_by_id': {B: 1, A: 2},
        })
        shards.validate_manifest(data, rows(sequences))

    def test_sparse_import_and_append(self):
        original = {A: 2, B: 39999}
        previous = manifest(original)
        shards.validate_manifest(previous, rows(original))
        updated = shards.allocate(previous, [C, C, A, D])
        self.assertEqual(updated, {A: 2, C: 40000, D: 40001})
        self.assertEqual(previous, manifest(original))
        data = manifest(updated, previous)
        self.assertEqual([g['number'] for g in data['shards']], [1, 10, 11])
        self.assertEqual([g['last_sequence'] for g in data['shards']], [4000, 40000, 40001])
        shards.validate_manifest(data, rows(updated)[::-1], previous)
        self.assertEqual(shards.prefix(40000), 'shards/10/')
        self.assertEqual(shards.prefix(40001), 'shards/11/')

    def test_named_manifest_source(self):
        active = {A: 1}
        before = shards.build_manifest(None, active, rows(active), repo_id='author/my-templates')
        self.assertEqual(before['repo_id'], 'author/my-templates')
        shards.validate_manifest({**before, 'revision': 'b' * 40}, rows(active), before)
        for patch in ({'repo_id': 'other/templates'}, {'revision': 'main'}, {'repo_id': None}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                shards.validate_manifest({**before, **patch}, rows(active), before)

    def test_retire_last_slot_then_entire_shard(self):
        before = manifest({A: 1, B: 4001, C: 4002})
        partial = manifest({A: 1, B: 4001}, before)
        self.assertEqual(partial['shards'][-1]['last_sequence'], 4002)
        self.assertNotIn('last_sequence', partial)
        after = manifest({A: 1}, partial)
        self.assertEqual(after['last_sequence'], 4002)
        shards.validate_manifest(after, rows({A: 1}), partial)
        empty = manifest({}, after)
        shards.validate_manifest(empty, [], after)
        self.assertEqual(shards.allocate(empty, [B]), {B: 4003})
        with self.assertRaises(ValueError):
            shards.validate_manifest(manifest({A: 1}), rows({A: 1}), partial)

    def test_reject_moved_previous_ids_reused_slots_and_gaps(self):
        previous = manifest({A: 1, B: 3})
        for active in ({A: 2}, {C: 2}, {C: 3}, {A: 1, C: 5}, {C: 4, D: 6}):
            with self.subTest(active=active), self.assertRaises(ValueError):
                shards.validate_manifest(manifest(active), rows(active), previous)
        with self.assertRaises(ValueError):
            manifest({A: 2}, previous)

    def test_reject_invalid_assignments(self):
        for seq in (True, 1.0, '1', None, 0, -1):
            with self.subTest(seq=seq), self.assertRaises(ValueError):
                shards.prefix(seq)
        for item in (None, [], 'tpl-' + 'A' * 20, 'tpl-123', '../' + A):
            with self.subTest(item=item), self.assertRaises(ValueError):
                shards.allocate(None, [item])
        with self.assertRaises(ValueError):
            manifest({A: 1, B: 1})

    def test_reject_inconsistent_metadata(self):
        active = {A: 1, B: 4001}
        original = manifest(active)
        for patch in ({'capacity': 4000.0}, {'capacity': 3999}, {'templates': 1}, {'lookup': 'other'},
                      {'last_sequence': 2}, {'shards': original['shards'][::-1]},
                      {'sequence_by_id': {A: 1, B: 1}}, {'sequence_by_id': {A: True, B: 4001}}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                shards.allocate({**original, **patch}, [A])
        for patch in ({'number': True}, {'first_sequence': 0}, {'last_sequence': 3999},
                      {'path': 'shards/01/'}, {'pages': 4}, {'pages': 3.0}, {'templates': 2}):
            data = deepcopy(original)
            data['shards'][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                shards.validate_manifest(data, rows(active))

    def test_reject_inconsistent_root_browse_rows(self):
        data = manifest({A: 1})
        row, = rows({A: 1})
        for patch in ({'id': B}, {'pages': True}, {'pages': 0}, {'pages': 4},
                      {'preview': f'shards/1/previews/{A}/002.webp'},
                      {'download': f'shards/2/bundles/{A}.zip'}, {'preview': f'previews/{A}/001.webp'}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                shards.validate_manifest(data, [{**row, **patch}])
        for bad in ([], [row, row], [None]):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                shards.validate_manifest(data, bad)


if __name__ == '__main__':
    unittest.main()

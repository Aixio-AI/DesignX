"""Retrieve selected templates from local archives and pinned, offline Dataset snapshots."""
import hashlib
from importlib.util import find_spec
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import call, patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
DEV = ('hf', 'tester/DesignX-dev', 'a' * 40, PurePosixPath('.'))
OFFICIAL = ('hf', 'AIXIO/DesignX', 'b' * 40, PurePosixPath('shards/3'))
BROWSE = 'browse/templates.json'


def pin(source):
    _, repo, sha, folder = source
    return {'repo_id': repo, 'revision': sha, 'path': str(folder / 'catalog.json')}


@unittest.skipUnless(find_spec('PIL'), 'Requires Pillow')
class RetrieveTest(unittest.TestCase):
    def test_retrieve(self):
        # Keep the Hub command packages out of the other platform's import cache.
        run = subprocess.run([sys.executable, '-B', __file__, '--offline'], capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)

    def library(self, name, *, dev=True):
        library = self.root / name
        library.mkdir()
        if dev:
            (library / '.designx').mkdir()
            (library / '.designx/sync-base.json').write_bytes(json.dumps(pin(DEV)).encode())
        tree = [self.skill]
        for label in ('Blue', 'Flat', 'Shenzhen', 'Travel', 'Advertising', 'Event'):
            tree = [{label: tree}]
        meta = {'schema_version': '5.0', 'designx_item_sources': {self.item: pin(OFFICIAL)}}
        (library / 'catalog.json').write_bytes(json.dumps({'_meta': meta, 'Poster': tree}).encode())
        return library

    def bundle(self, source, *, missing_page=False):
        label, prefix = ('dev', 'shards/11/') if source == DEV else ('official', '')
        archive = self.root / (label + '.zip')
        with ZipFile(archive, 'w') as out:
            out.writestr(self.skill + '/SKILL.en.md', label)
            out.writestr(self.skill + '/metadata.json', json.dumps(self.metadata))
            for ref in self.metadata['reference_assets']:
                if missing_page and ref == 'back.png':
                    continue
                out.write(self.root / ref, f'{self.skill}/assets/{ref}')
        name = f'{prefix}bundles/{self.item}.zip'
        row = {
            'id': self.item, 'title': 'Shenzhen', 'type': 'Poster', 'scenario': 'Event',
            'purpose': 'Advertising', 'domain': 'Travel', 'subject': 'Shenzhen', 'style': 'Flat',
            'palette': 'Blue', 'orientation': 'portrait', 'keywords': [], 'pages': 2,
            'download': name, 'preview': f'{prefix}previews/{self.item}/001.webp',
            'source_path': self.skill, 'bytes': archive.stat().st_size,
            'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
        }
        index = self.root / (label + '.json')
        index.write_bytes(json.dumps([row]).encode())
        self.files[source, BROWSE] = index
        self.files[source, name] = archive
        return [call(source, BROWSE), call(source, name)]

    def exercise(self):
        from PIL import Image
        sys.path.insert(0, str(ROOT / 'classify-design-figure/scripts'))
        import search_previews
        from archive_template import asset_digest

        with TemporaryDirectory() as tmp, patch.object(search_previews, 'download') as download:
            from retrieve_template import retrieve
            from shard_sources import save_local_manifest

            self.root = Path(tmp).resolve()
            refs = ['cover.png', 'back.png']
            for ref, color in zip(refs, ('blue', 'yellow')):
                Image.new('RGB', (8, 12), color).save(self.root / ref)
            digest = asset_digest((name, self.root / name) for name in refs)
            self.item = 'tpl-' + digest[:20]
            self.skill = 'items/poster/' + self.item
            self.metadata = {'id': self.item, 'reference_assets': refs, 'sha256': digest}
            self.files = {}
            dev, official = self.bundle(DEV), self.bundle(OFFICIAL)
            download.side_effect = lambda source, name: self.files[source, name]

            library = self.library('personal')
            with self.assertRaises(ValueError):
                retrieve(library, self.item, local_only=True)
            download.assert_not_called()
            result = retrieve(library, self.item)
            target = library / self.skill
            self.assertEqual(result['skill_path'], self.skill)
            self.assertEqual(result['directory'], str(target))
            self.assertEqual((target / 'SKILL.en.md').read_bytes(), b'dev')
            for ref in refs:
                self.assertEqual((target / 'assets' / ref).read_bytes(), (self.root / ref).read_bytes())
            self.assertEqual(download.call_args_list, dev)
            download.reset_mock()
            (target / 'SKILL.en.md').write_bytes(b'local edits')
            for local_only in (False, True):
                self.assertEqual(retrieve(library, self.skill, local_only=local_only)['directory'], str(target))
            self.assertEqual(retrieve(library, f'items/advertisement/{self.item}')['directory'], str(target))
            self.assertEqual((target / 'SKILL.en.md').read_bytes(), b'local edits')
            download.assert_not_called()

            # An incomplete local copy may contain edits. Keep it and use a separate verified archive.
            (target / 'assets/back.png').unlink()
            cached = Path(retrieve(library, self.item)['directory'])
            self.assertEqual(download.call_args_list, dev)
            self.assertTrue(cached.is_relative_to(library / '.designx-cache'))
            self.assertEqual((cached / 'assets/back.png').read_bytes(), (self.root / 'back.png').read_bytes())
            self.assertEqual((cached / 'SKILL.en.md').read_bytes(), b'dev')
            self.assertFalse((target / 'assets/back.png').exists())
            self.assertEqual((target / 'SKILL.en.md').read_bytes(), b'local edits')
            download.reset_mock()
            self.assertEqual(retrieve(library, self.skill)['directory'], str(cached))
            download.assert_not_called()
            (library / '.designx/sync-base.json').unlink()
            self.assertEqual(retrieve(library, self.item, local_only=True)['directory'], str(cached))
            download.assert_not_called()

            # An already transferred official ZIP is local even with Dev configured.
            library = self.library('transferred')
            cache = library / '.designx-cache' / OFFICIAL[2] / OFFICIAL[3]
            for request in official:
                dest = cache / request.args[1]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(self.files[request.args].read_bytes())
            retrieve(library, self.item)
            self.assertEqual((library / self.skill / 'SKILL.en.md').read_bytes(), b'official')
            download.assert_not_called()

            # The same item is in different shards on the two repositories. A
            # clean catalog without item sources must support both retrievals.
            library = self.library('named-inventories')
            catalog = library / 'catalog.json'
            data = json.loads(catalog.read_bytes())
            del data['_meta']['designx_item_sources']
            catalog.write_bytes(json.dumps(data).encode())
            private = (*DEV[:3], PurePosixPath('shards/11'))
            for source, sequence in ((private, 40001), (OFFICIAL, 8001)):
                save_local_manifest(library, {
                    'repo_id': source[1], 'revision': source[2], 'capacity': 4000,
                    'templates': 1, 'sequence_by_id': {self.item: sequence},
                })
            # Each shard has its own browse index with relative asset paths.
            row, = json.loads(self.files[DEV, BROWSE].read_bytes())
            for key in ('preview', 'download'):
                row[key] = row[key].removeprefix('shards/11/')
            self.files[private, BROWSE] = self.root / 'dev-shard.json'
            self.files[private, BROWSE].write_bytes(json.dumps([row]).encode())
            self.files[private, row['download']] = self.files[DEV, 'shards/11/' + row['download']]
            self.assertEqual(retrieve(library, self.item)['source'], DEV[1])
            self.assertEqual(download.call_args_list, [call(private, BROWSE), call(private, row['download'])])
            download.reset_mock()
            del self.files[private, BROWSE]
            fallback = self.root / 'named-fallback'
            fallback.mkdir()
            for record in (catalog, *library.glob('*-shards.json')):
                (fallback / record.name).write_bytes(record.read_bytes())
            self.assertEqual(retrieve(fallback, self.item)['source'], OFFICIAL[1])
            self.assertEqual(download.call_args_list, [call(private, BROWSE), *official])
            download.reset_mock()

            (self.root / 'dev.zip').write_bytes(b'truncated ZIP')
            for has_dev in (True, False):
                library = self.library('fallback' if has_dev else 'official', dev=has_dev)
                retrieve(library, self.skill)
                self.assertEqual((library / self.skill / 'SKILL.en.md').read_bytes(), b'official')
                self.assertEqual(download.call_args_list, dev + official if has_dev else official)
                download.reset_mock()

            # A personal clone without an official pin resolves the public branch
            # once, then uses the same commit for both the root browse row and ZIP.
            library = self.library('no-upstream')
            (library / 'catalog.json').unlink()
            public = (*OFFICIAL[:3], PurePosixPath('.'))
            for request in official:
                self.files[public, request.args[1]] = self.files[request.args]
            with patch('template_sources.resolve_head', return_value=public[2]) as head:
                retrieve(library, self.skill)
            head.assert_called_once_with('hf', 'AIXIO/DesignX')
            self.assertEqual(download.call_args_list, dev + [call(public, c.args[1]) for c in official])
            self.assertEqual((library / self.skill / 'SKILL.en.md').read_bytes(), b'official')
            download.reset_mock()

            # This ZIP has a matching digest but lacks a declared page.
            self.bundle(OFFICIAL, missing_page=True)
            library = self.library('missing-page', dev=False)
            with self.assertRaises(ValueError):
                retrieve(library, self.item)
            self.assertFalse((library / self.skill).exists())


if __name__ == '__main__':
    if sys.argv[-1] == '--offline':
        RetrieveTest().exercise()
    else:
        unittest.main()

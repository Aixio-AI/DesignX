"""Offline exercises for a non-UTF-8 host and a shared DesignX checkout."""
from contextlib import closing, redirect_stdout
import hashlib
from importlib.util import find_spec
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'classify-design-figure/scripts'
MEMORY = ROOT / 'summarize-design-preferences/scripts/preference_memory.py'
INSPECT = ROOT / 'rewrite-reverse-image-prompt/scripts/inspect_images.py'


class LocalPortabilityTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix='DesignX 📁 中文 ')
        self.addCleanup(temp.cleanup)
        self.library = Path(temp.name).resolve()
        self.catalog = self.library / 'catalog.json'

    def cli(self, script, *args, payload=None, stdlib=False):
        process = subprocess.run(
            [sys.executable, '-B', *(['-S'] if stdlib else []), str(script), *map(str, args)],
            cwd=self.library, input=payload, capture_output=True,
            env=dict(os.environ, PYTHONIOENCODING='ascii', PYTHONUTF8='0'), timeout=30,
        )
        self.assertEqual(process.returncode, 0, process.stderr.decode('utf-8', 'replace'))
        return json.loads(process.stdout.decode('utf-8'))

    def make_catalog(self, paths):
        tree = paths
        for label in ('Blue', 'Modern', '深圳', 'Travel', 'City', 'Tourism'):
            tree = [{label: tree}]
        raw = json.dumps({'_meta': {'schema_version': '5.0'}, 'Poster': tree},
                         ensure_ascii=False).encode('utf-8-sig')
        self.catalog.write_bytes(raw)
        with closing(sqlite3.connect(self.library / 'search-index.sqlite3')) as db:
            db.execute('CREATE TABLE header(key TEXT PRIMARY KEY, value TEXT)')
            db.executemany('INSERT INTO header VALUES (?,?)', [
                ('schema_version', 'designx-search-index-v1'),
                ('catalog_sha256', hashlib.sha256(raw).hexdigest())])
            db.execute('CREATE TABLE templates(path TEXT PRIMARY KEY, document TEXT)')
            db.executemany('INSERT INTO templates VALUES (?,?)',
                           [(name, '{"content_keywords":["station"]}') for name in paths])
            db.commit()

    def test_catalog_boundaries_even_when_indexed(self):
        allowed = 'items/poster/tpl-123'
        self.make_catalog([allowed, '../outside', '/items/a/b', 'items/../outside',
                           'items/NUL/foo', 'items/a/.. ', 'items/a/d:secret',
                           'items/folder\\..\\sneak/name', 'items/a/symlink'])
        link = self.library / 'items/a/symlink'
        link.parent.mkdir(parents=True)
        target = self.library / 'outside'
        target.mkdir()
        if os.name == 'nt':
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        else:
            link.symlink_to(target, target_is_directory=True)
        data = self.cli(SCRIPTS / 'search_catalog.py', '--catalog', self.catalog,
                        '--query', '深圳 station', '--limit', 30, stdlib=True)
        self.assertEqual([match['skill_path'] for match in data['results']], [allowed])
        self.assertEqual(data['results'][0]['matched']['content_keywords'], ['station'])

    def test_ranking_from_stdin_and_file(self):
        raw = json.dumps({'request_ranked': [{'id': '海报', 'full_match': True}]},
                         ensure_ascii=False).encode('utf-8-sig')
        source = self.library / '排序.json'
        source.write_bytes(raw)
        command = SCRIPTS / 'compose_recommendations.py'
        result = self.cli(command, payload=raw, stdlib=True)
        self.assertEqual(result['best_recommendation'], '海报')
        self.assertEqual(result, self.cli(command, '--input', source, stdlib=True))

    def test_both_actions_follow_displayed_templates(self):
        for size in (0, 1, 4, 10, 17):
            with self.subTest(size=size):
                rows = [{'id': f'模板-{n}', 'full_match': True} for n in range(size)]
                result = self.cli(SCRIPTS / 'compose_recommendations.py',
                                  payload=json.dumps({'request_ranked': rows}).encode(), stdlib=True)
                shown = rows[:10]
                self.assertEqual([row['id'] for row in result['recommendations']],
                                 [row['id'] for row in shown])
                self.assertEqual(result['request_count'] + result['preference_count'], len(shown))
                again = {'number': len(shown) + 1, 'action': 'recommend_again'} if shown else None
                original = {'number': len(shown) + 2, 'action': 'generate_original'} if shown else None
                self.assertEqual(result['recommend_again_option'], again)
                self.assertEqual(result['original_option'], original)

    def test_choice_language_does_not_change_ranking(self):
        def choices(lang):
            payload = {'language': lang, 'request_ranked': [{'id': 'Poster', 'full_match': True}]}
            return self.cli(SCRIPTS / 'compose_recommendations.py',
                            payload=json.dumps(payload).encode(), stdlib=True)

        chinese = choices('zh-CN')
        self.assertEqual(chinese['recommend_again_option'], {
            'number': 2, 'action': 'recommend_again', 'label': '以上模板都不好，重新推荐',
        })
        self.assertEqual(chinese['original_option'], {
            'number': 3, 'action': 'generate_original', 'label': '以上模板都不好，原创生成',
        })
        self.assertEqual(choices('zh_TW')['recommend_again_option']['label'], '以上模板都不好，重新推薦')
        english = choices('en-US')
        self.assertEqual(english['recommendations'], chinese['recommendations'])
        self.assertEqual(english['original_option']['action'], chinese['original_option']['action'])
        self.assertIn('Create an original', english['original_option']['label'])
        self.assertNotIn('label', choices('es')['original_option'])

    def test_repeat_search_excludes_every_prior_round_before_limit(self):
        paths = [f'items/poster/tpl-{n:020x}' for n in range(5)]
        self.make_catalog(paths)
        seen = []
        for start in (0, 2, 4, 5):
            data = self.cli(SCRIPTS / 'search_catalog.py', '--catalog', self.catalog,
                            '--query', 'station', '--no-previews', '--limit', 2, '--exclude-stdin',
                            payload=json.dumps(seen).encode(), stdlib=True)
            batch = [match['skill_path'] for match in data['results']]
            self.assertEqual(batch, paths[start:start + 2])
            seen.extend(batch)

    def test_rank_one_path_per_id_before_limit(self):
        item = 'tpl-' + 'a' * 20
        first, second, best = (f'items/{kind}/{item}' for kind in ('b', 'c', 'z'))
        other = 'items/d/tpl-' + 'b' * 20
        self.make_catalog([second, first, other, best])
        with closing(sqlite3.connect(self.library / 'search-index.sqlite3')) as db, db:
            db.execute('UPDATE templates SET document=? WHERE path=?',
                       ('{"content_keywords":["station","skyline"]}', best))

        def search(query, *args):
            data = self.cli(SCRIPTS / 'search_catalog.py', '--catalog', self.catalog,
                            '--no-previews', '--query', query, '--limit', 2, *args, stdlib=True)
            return [row['skill_path'] for row in data['results']]

        self.assertEqual(search('station'), [first, other])
        self.assertEqual(search('station skyline'), [best, other])
        self.assertEqual(search('station skyline', '--exclude', second), [other])

    def test_archive_checks_same_id_in_other_category_before_writing(self):
        with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
            from archive_template import archive, asset_digest
        image = self.library / 'page.png'
        image.write_bytes(b'ordered reference')
        images = [(image.name, image)]
        digest = asset_digest(images)
        original = 'items/advertisement/tpl-' + digest[:20]
        self.make_catalog([original])
        raw = self.catalog.read_bytes()

        def add():
            archive(self.library, images, {'type': 'Poster'}, None, None, None)

        with self.assertRaisesRegex(SystemExit, 'already exists'):
            add()
        folder = self.library / original
        folder.mkdir(parents=True)
        record = {'sha256_schema': 'designx-assets-v1', 'sha256': digest[:20] + '0' * 44}
        (folder / 'metadata.json').write_bytes(json.dumps(record).encode())
        with self.assertRaisesRegex(SystemExit, 'Conflicting image digests'):
            add()
        record['sha256'] = digest
        (folder / 'metadata.json').write_bytes(json.dumps(record).encode())
        with redirect_stdout(StringIO()) as output:
            add()
        self.assertEqual(json.loads(output.getvalue()), {'status': 'duplicate', 'skill_path': original})
        self.assertEqual(self.catalog.read_bytes(), raw)
        self.assertFalse((self.library / 'items/poster').exists())

    def test_repeat_recommendations_do_not_recycle_favorites(self):
        paths = [f'items/poster/tpl-{n:020x}' for n in range(23)]
        payload = {
            'request_ranked': [{'id': path, 'full_match': True} for path in paths],
            'preference_summary': {
                'selection_count': 1, 'traits': {},
                'templates': [{'template_path': paths[-1], 'count': 1}],
            },
        }
        seen = set()
        for count in (10, 10, 3, 0):
            result = self.cli(SCRIPTS / 'compose_recommendations.py',
                              payload=json.dumps(payload).encode(), stdlib=True)
            batch = {row['id'] for row in result['recommendations']}
            self.assertEqual(len(batch), count)
            self.assertFalse(batch & seen)
            if not seen:
                self.assertIn(paths[-1], batch)
            seen.update(batch)
            self.assertEqual(set(result['shown_ids']), seen)
            payload['shown_ids'] = result['shown_ids']
        self.assertEqual(seen, set(paths))
        self.assertIsNone(result['best_recommendation'])

    def test_explicit_choice_in_private_storage(self):
        template = 'items/poster/tpl-abc'
        folder = self.library / template
        folder.mkdir(parents=True)
        (folder / 'metadata.json').write_text('{"id":"tpl-abc","visual_styles":["水彩"]}', encoding='utf-8-sig')
        (folder / 'SKILL.en.md').write_text('Reference', encoding='utf-8')
        memory = self.library / '.designx-state/preferences.sqlite3'
        options = ['--library', self.library, '--db', memory]
        scope = ['--type', '海报', '--scenario', '旅游', '--purpose', '城市推广']
        record = [*options, 'record', *scope, '--event-id', 'choice1', '--template-path', template]
        self.assertTrue(self.cli(MEMORY, *record)['recorded'])
        self.assertFalse(self.cli(MEMORY, *record)['recorded'])
        summary = self.cli(MEMORY, *options, 'read', *scope)
        self.assertEqual(summary['selection_count'], 1)
        self.assertEqual(summary['traits']['visual_style'][0]['value'], '水彩')
        if os.name == 'nt':
            self.windows_acl(memory, r'''
                $sid = [System.Security.Principal.SecurityIdentifier]
                $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
                $dirAcl = [IO.Directory]::GetAccessControl($env:TEST_STATE_DIR)
                $fileAcl = [IO.File]::GetAccessControl($env:TEST_DB)
                foreach ($acl in $dirAcl, $fileAcl) {
                    if (!$acl.AreAccessRulesProtected -or $acl.GetOwner($sid).Value -ne $user) { exit 1 }
                    foreach ($rule in $acl.GetAccessRules($true, $true, $sid)) {
                        if ($rule.IdentityReference.Value -ne $user) { exit 2 }
                    }
                }
            ''')

    def windows_acl(self, database, script):
        ps = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        subprocess.run([ps, '-NoProfile', '-NonInteractive', '-Command', '$ErrorActionPreference = "Stop"\n' + script],
                       env=dict(os.environ, TEST_STATE_DIR=str(database.parent), TEST_DB=str(database)),
                       check=True, timeout=30)

    @unittest.skipUnless(os.name == 'nt', 'Windows ACLs')
    def test_refuse_existing_shared_state(self):
        # Only the empty test fixture is shared. Recording must stop before file creation.
        memory = self.library / 'shared/preferences.sqlite3'
        self.windows_acl(memory, r'''
            $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
            $security = [System.Security.AccessControl.DirectorySecurity]::new()
            $security.SetSecurityDescriptorSddlForm("O:$($user)D:P(A;OICI;FA;;;$user)(A;OICI;FR;;;BU)")
            [void][IO.Directory]::CreateDirectory($env:TEST_STATE_DIR, $security)
        ''')
        result = subprocess.run(
            [sys.executable, '-B', str(MEMORY), '--db', str(memory), '--library', str(self.library),
             'record', '--type', 'poster', '--scenario', 'travel', '--purpose', 'tourism',
             '--event-id', 'test', '--template-path', 'items/poster/tpl-abc'],
            capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'shared access', result.stderr)
        self.assertFalse(memory.exists())

    @unittest.skipUnless(find_spec('PIL'), 'Requires Pillow')
    def test_display_orientation_and_ocr_input(self):
        from PIL import Image
        with patch.object(sys, 'path', [str(SCRIPTS), *sys.path]):
            import extract_ocr

        image = Image.new('RGB', (80, 40), 'navy')
        exif = image.getexif()
        exif[274] = 6
        path = self.library / '深圳.jpg'
        image.save(path, exif=exif)
        report = self.cli(INSPECT, path, '--compact')
        self.assertEqual(report['images'][0]['aspect_fraction'], '1:2')
        response = subprocess.CompletedProcess([], 0, stdout='深圳\nCity'.encode('utf-8'))
        with patch.object(extract_ocr.subprocess, 'run', return_value=response) as engine:
            row = extract_ocr.recognize(str(path), 'tesseract', 'chi_sim+eng', .25)
        self.assertEqual(row['text'], '深圳 City')
        with Image.open(BytesIO(engine.call_args.kwargs['input'])) as cropped:
            self.assertEqual(cropped.size, (40, 20))


if __name__ == '__main__':
    unittest.main()

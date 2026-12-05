import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from acbrlibgenerator.sources import STATE_FILE, SOURCE_FOLDERS, export, main, resolve, source_info, validate, verify


def run(*args):
    return subprocess.check_output(list(map(str, args)), stderr=subprocess.STDOUT)


@unittest.skipUnless(shutil.which('svnadmin') and shutil.which('svn'), 'requer Subversion')
class SourceIntegrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='svn-sources-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / 'repo'
        run('svnadmin', 'create', self.repo)
        self.url = self.repo.as_uri() + '/trunk'
        run('svn', 'mkdir', self.url, '-m', 'create trunk')
        self.wc = self.root / 'wc'
        run('svn', 'checkout', self.url, self.wc)
        for folder in (*SOURCE_FOLDERS, 'DLLs'):
            (self.wc / folder).mkdir(parents=True, exist_ok=True)
        self.payloads = {
            'Fontes/ansi.pas': "const Texto = 'ação e conversão';\n".encode('cp1252'),
            'Fontes/utf8.pas': b'\xef\xbb\xbf' + "const Texto = 'ação';\r\n".encode('utf8'),
            'Fontes/binary.bin': bytes(range(256)),
            'Fontes/keywords.pas': b'// $Id$\n',
            'DLLs/test.dll': b'\x00\xffDLL',
        }
        for name, data in self.payloads.items():
            (self.wc / name).write_bytes(data)
        run('svn', 'add', '--force', self.wc)
        run('svn', 'propset', 'svn:keywords', 'Id', self.wc / 'Fontes/keywords.pas')
        run('svn', 'commit', self.wc, '-m', 'mixed source encodings')
        self.lock = resolve(self.url)
        self.runner = Mock()
        self.runner.run.side_effect = lambda args: run(*args)

    def test_same_revision_is_used_after_head_changes_and_bytes_are_preserved(self):
        self.assertEqual(self.lock['revision'], '2')
        (self.wc / 'Fontes/ansi.pas').write_bytes(b'newer source\n')
        run('svn', 'commit', self.wc, '-m', 'new HEAD')
        self.assertEqual(resolve(self.url)['revision'], '3')
        for name, dlls in [('windows', True), ('linux', False), ('packages', False)]:
            destination = self.root / name
            export(destination, self.lock, self.runner, include_dlls=dlls)
            verify(destination, self.lock)
            self.assertEqual(source_info(destination)['revision'], '2')
            self.assertFalse((destination / '.svn').exists())
            for relative, data in self.payloads.items():
                if relative.startswith('DLLs/') and not dlls:
                    self.assertFalse((destination / relative).exists())
                else:
                    self.assertEqual((destination / relative).read_bytes(), data)
        for call in self.runner.run.call_args_list:
            args = list(map(str, call.args[0]))
            self.assertEqual(args[args.index('-r') + 1], '2')
            self.assertNotIn('HEAD', ' '.join(args))

    def test_existing_sources_are_not_overwritten(self):
        destination = self.root / 'existing'
        destination.mkdir()
        (destination / 'keep').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'vazia'):
            export(destination, self.lock, self.runner)
        self.runner.run.assert_not_called()
        self.assertEqual((destination / 'keep').read_bytes(), b'keep')

    def test_repository_identity_mismatch_stops_download(self):
        with self.assertRaisesRegex(ValueError, 'UUID'):
            export(self.root / 'wrong', {**self.lock, 'uuid': 'other-repository'}, self.runner)
        self.runner.run.assert_not_called()

    def test_failed_export_has_no_valid_provenance(self):
        self.runner.run.side_effect = subprocess.CalledProcessError(1, ['svn', 'export'])
        destination = self.root / 'failed'
        with self.assertRaises(subprocess.CalledProcessError):
            export(destination, self.lock, self.runner)
        self.assertFalse((destination / STATE_FILE).exists())
        with self.assertRaises(ValueError):
            verify(destination, self.lock)

    def test_verification_rejects_another_revision_url_or_uuid(self):
        destination = self.root / 'sources'
        export(destination, self.lock, self.runner)
        for change in [{'revision': '3'}, {'svn_url': 'https://other.example/trunk'}, {'uuid': 'other'}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify(destination, {**self.lock, **change})

    def test_cli_pins_only_revision_url_and_uuid(self):
        cfg = self.root / 'toolchain.json'
        cfg.write_text(json.dumps({'acbr_svn_url': self.url}), encoding='utf8')
        output = self.root / 'dist/source-lock.json'
        github_output = self.root / 'github-output'
        with patch.dict(os.environ, {'GITHUB_OUTPUT': str(github_output)}):
            main(['--config', str(cfg), '--output', str(output)])
        self.assertEqual(json.loads(output.read_text()), self.lock)
        self.assertEqual(github_output.read_text(), 'revision=2\n')
        self.assertEqual(set(self.lock), {'svn_url', 'revision', 'uuid'})


class SourceValidationTests(unittest.TestCase):
    def test_symbolic_and_invalid_revisions_are_rejected(self):
        for revision in ['HEAD', '0', '-1', '1:2', '1@HEAD', None]:
            with self.subTest(revision=revision), self.assertRaises(ValueError):
                validate({'svn_url': 'https://svn.example/trunk', 'revision': revision, 'uuid': 'repo'})

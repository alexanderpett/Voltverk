"""Protect the signing boundary from stale artifacts, wrong branches and renamed tags."""

from io import BytesIO
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import sign_release as signing


def zip_bytes(files):
    data = BytesIO()
    with ZipFile(data, 'w') as output:
        for key, content in files.items():
            output.writestr(key, content)
    return data.getvalue()


def digest(content):
    return 'sha256:' + hashlib.sha256(content).hexdigest()


class SigningChecks(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.folder = root / 'output'
        self.enterContext(patch.dict(os.environ, {'GITHUB_OUTPUT': str(root / 'results.txt')}))
        self.tag = 'v2026.12.5'
        self.package = 'Voltverk-2026.12.5-Windows-x64.zip'
        self.exe = b'synthetic launcher'
        body = zip_bytes({'Voltverk/Voltverk.exe': self.exe})
        checksum = (digest(body)[7:] + '  ' + self.package + '\r\n').encode()
        files = {self.package: body, 'SHA256SUMS.txt': checksum}
        self.payload = zip_bytes(files)
        repo = {'full_name': signing.REPO}
        self.run = dict(head_branch='main', head_sha='a'*40, repository=repo, head_repository=repo,
                        path=signing.WORKFLOW, event='workflow_dispatch', conclusion='success')
        self.release = dict(draft=False, prerelease=False, tag_name=self.tag, assets=[
            dict(name=name, state='uploaded', digest=digest(value)) for name, value in files.items()])
        self.artifact = dict(name='verified-windows', expired=False, digest=digest(self.payload), id=15)
        endpoints = {
            'actions/runs/99': self.run, 'commits/' + self.tag: {'sha': self.run['head_sha']},
            'releases/tags/' + self.tag: self.release, 'actions/runs/99/artifacts': {'artifacts': [self.artifact]},
        }
        self.api = self.enterContext(patch.object(signing, 'api', side_effect=endpoints.__getitem__))
        self.download = self.enterContext(patch.object(signing.subprocess, 'run',
            side_effect=lambda cmd, stdout, check: stdout.write(self.payload)))

    def test_only_matched_public_zip_exposes_the_launcher(self):
        signing.prepare('99', self.tag, self.folder)
        self.assertEqual((self.folder / 'Voltverk.exe').read_bytes(), self.exe)

    def test_reject_untrusted_build_before_download(self):
        for field, value in [('head_branch', 'test'), ('event', 'pull_request'), ('conclusion', 'failure'),
                             ('head_repository', dict(full_name='example/fork')), ('head_sha', 'b'*40),
                             ('path', '.github/workflows/other.yml')]:
            with self.subTest(field=field), patch.dict(self.run, {field: value}), self.assertRaises(ValueError):
                signing.prepare('99', self.tag, self.folder)
        self.download.assert_not_called()

    def test_reject_other_tag_and_run_input(self):
        for run, tag in [('99', 'v2026.12.5-rc.1'), ('99/../', self.tag), ('99','v2026.12.5\n')]:
            with self.assertRaises(ValueError):
                signing.resolve(run, tag)
        self.api.assert_not_called()

    def test_reject_changed_public_zip(self):
        self.release['assets'][0]['digest'] = digest(b'different build')
        with self.assertRaisesRegex(ValueError, 'differs from build'):
            signing.prepare('99', self.tag, self.folder)
        self.assertFalse((self.folder / 'Voltverk.exe').exists())

    def test_reject_unexpected_artifact(self):
        self.payload += b'changed'
        with self.assertRaisesRegex(ValueError, 'Unexpected artifact digest'):
            signing.prepare('99', self.tag, self.folder)
        self.assertFalse(self.folder.joinpath(self.package).exists())


if __name__ == '__main__':
    unittest.main()

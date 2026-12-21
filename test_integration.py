"""End-to-end checks using isolated local data and actual CLI processes."""
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

from adapters import render
from checkpoint import snapshot, inspect
from replay import replay

ROOT = Path(__file__).resolve().parent


class Integration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = {**os.environ, 'SUPER_AGENCY_PROFILE': str(self.root)}

    def cli(self, *args, stdin=None):
        return subprocess.check_output([sys.executable, '-I', '-B', str(ROOT/'agency.py'), *args],
                                       cwd=self.root, env=self.env, input=stdin, encoding='utf8')

    def test_profile(self):
        skill = self.root/'skills'/'demo'/'widget'
        skill.mkdir(parents=True)
        (skill/'SKILL.md').write_text('---\ndescription: Test example\n---\n')
        (self.root/'HOUSE-RULES.md').write_text('local policy')
        self.assertEqual(self.cli('rules').strip(), 'local policy')
        self.assertEqual(json.loads(self.cli('library'))[0][0], 'demo/widget')
        self.assertEqual(json.loads(self.cli('recall','widget'))['playbooks'][0]['id'], 'demo/widget')

    def test_adapter(self):
        for host in ('muse','opencode','generic'):
            self.assertIn('--ready', render(host, 'agency.py'))
        data = json.loads(self.cli('prepare','WCAG keyboard accessibility audit','--ready','40','--run','nova-test'))
        self.assertEqual(data['lead'], 'Reed')
        self.assertEqual(list(map(len, data['teams'].values())), [7,7,7,6])
        self.assertEqual(data['specialist'], 'Accessibility Auditor')
        self.assertIn('keyboard', data['brief'].lower())

    def test_recovery(self):
        project = self.root/'work'
        project.mkdir()
        file = project/'index.md'
        file.write_text('v1')
        bundle = self.root/'point'
        stamp = snapshot(project, bundle, ['index.md'], 'fixture', 'reread')
        command = [sys.executable, '-I', '-B', '-c', 'print(42)']
        first = replay(project, ['index.md'], command)
        self.assertTrue(first['passed'])
        self.assertEqual(first, replay(project, ['index.md'], command, first['digest']))
        self.assertFalse(replay(project, ['index.md'], command[:-1]+['raise SystemExit(9)'])['passed'])
        file.write_text('v2')
        with self.assertRaises(ValueError):
            replay(project, ['index.md'], command, first['digest'])
        dest = self.root/'extract'
        self.assertEqual(inspect(project, bundle, stamp, dest)['changed'], ['index.md'])
        self.assertEqual((dest/'index.md').read_text(), 'v1')
        self.assertEqual(file.read_text(), 'v2')
        with self.assertRaises(ValueError):
            inspect(project, bundle, 'invalid')

    def test_reconstructed_dispatch(self):
        start = dict(run='session',jobs=[dict(id='a',task='frontend developer',check='test'),
                                         dict(id='b',task='backend architect',check='test',after=['a'])])
        events = [start,dict(id='a',state='unknown'),dict(id='a',state='passed',terminal=True,evidence='test')]
        def run(events):
            return [json.loads(line) for line in self.cli('dispatch',stdin=''.join(json.dumps(e)+'\n' for e in events)).splitlines()]
        first = run(events[:2])
        continued = run(events)
        self.assertEqual(first,continued[:2])
        self.assertEqual(first[-1]['active'],['a'])
        self.assertEqual(continued[-1]['active'],['b'])

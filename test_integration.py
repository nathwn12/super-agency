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
        self.assertIn('against 30', render('opencode', 'agency.py'))
        self.assertIn('cap-30 counting', render('muse', 'agency.py'))
        data = json.loads(self.cli('prepare','WCAG keyboard accessibility audit','--ready','40','--run','nova-test'))
        self.assertEqual(data['lead'], 'Reed')
        self.assertEqual(list(map(len, data['teams'].values())), [7,6,6,6])
        seats = [data['lead'], *data['teams'], *sum(data['teams'].values(), [])]
        self.assertEqual(len(seats), 30)
        self.assertEqual(len(seats), len(set(seats)))
        self.assertEqual(data['specialist'], 'Accessibility Auditor')
        self.assertIn('keyboard', data['brief'].lower())
        fleet = json.loads(self.cli('fleet','40','--run','nova-test'))
        self.assertEqual(fleet, {'lead': data['lead'], 'teams': data['teams']})
        with self.assertRaises(subprocess.CalledProcessError):
            self.cli('fleet','40','--run','nova-test','--capacity','31')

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

    def test_folded(self):
        p = self.root/'skills'/'sample'/'demo'/'SKILL.md'
        p.parent.mkdir(parents=True)
        p.write_text('---\ndescription: >-\n  First line\n\n  second paragraph\nmode: manual\n---\n')
        self.assertEqual(json.loads(self.cli('library'))[0][1], 'First line second paragraph')

    def test_folded_specialist(self):
        import agency
        from unittest.mock import patch
        (self.root/'divisions.json').write_text('{"divisions":["demo"]}')
        folder = self.root/'demo'
        folder.mkdir()
        (folder/'role.md').write_text('---\nname: Role\ndescription: >-\n  First line\n\n  second paragraph\nmode: manual\n---\n')
        with patch.object(agency, 'ROOT', self.root):
            self.assertEqual(json.loads(agency.compile_index())[0][2], 'First line second paragraph')

    def test_transient_write(self):
        file = self.root/'a.txt'
        file.write_text('abc')
        change = "from pathlib import Path;p=Path('a.txt');p.write_text('xyz');p.write_text('abc')"
        try:
            result = replay(self.root, ['a.txt'], [sys.executable, '-I', '-B', '-c', change])
        except ValueError as exc:
            self.assertIn('changed', str(exc))
        else:
            self.assertFalse(result['passed'])
        self.assertEqual(file.read_text(), 'abc')

    def test_blocked_chain(self):
        from dispatch import Mission
        for state in ['failed', 'cancelled']:
            jobs = [dict(id=k, task='review', check='test', after=deps)
                    for k, deps in [('c',['b']), ('b',['a']), ('a',[]), ('d',[])]]
            mission = Mission('test', jobs)
            mission.advance()
            mission.advance(dict(state='pause'))
            out = mission.advance(dict(id='a',state=state,terminal=True,evidence='test'))
            self.assertEqual(out['blocked'], {'b':'a','c':'b'})
            self.assertEqual(out['waiting'], [])
            self.assertFalse(out['settled'])
            out = mission.advance(dict(id='d',state='passed',terminal=True,evidence='test'))
            self.assertTrue(out['settled'])
            self.assertFalse(out['complete'])

    def test_brief_parity(self):
        from agency import brief
        text = '---\nname: Example\n---\n' + 'Example prose. '*400
        self.assertEqual(brief(text, 'example'), text.split('---')[2].strip()[:2400])
        query = 'backend architect'
        expected = json.loads(self.cli('prepare', query))['brief']
        self.assertEqual(json.loads(self.cli('batch', stdin=json.dumps(query)+'\n'))['brief'], expected)
        self.assertEqual(self.cli('brief', query).split('\n',1)[1].rstrip(), expected.rstrip())

    def test_malformed_dependencies(self):
        from dispatch import Mission
        for after in ('10', [''], [1], None):
            jobs = [dict(id=k, task='review', check='test') for k in ('1','0','10','b')]
            jobs[-1]['after'] = after
            with self.assertRaises(ValueError):
                Mission('probe', jobs)

    def test_mixed_fences(self):
        from agency import brief
        marker = chr(96)
        text = '---\nname: demo\n---\n'+marker*4+'\n~~~\n- hidden\n'+marker*3+'\n- still hidden\n'+marker*4+'\nVisible'
        self.assertEqual(brief(text,'hidden'), 'Visible')

    def test_ambiguous_selection(self):
        from agency import ambiguous
        self.assertTrue(ambiguous([(1000, 'a'), (1000, 'b')]))
        self.assertFalse(ambiguous([(1000, 'a')]))

    def test_timeout_receipt(self):
        (self.root/'test.txt').write_text('stable')
        receipt = replay(self.root, ['test.txt'], [sys.executable, '-I','-B','-c','import time; time.sleep(4)'], timeout=.2)
        self.assertTrue(receipt['timed_out'])
        self.assertFalse(receipt['passed'])
        self.assertIsNone(receipt['exit'])

    def test_actual_lexical_tie(self):
        rows = json.loads(self.cli('route', 'api'))
        self.assertEqual(rows[0]['score'], rows[1]['score'])
        for action in ('prepare','brief','full'):
            with self.assertRaises(subprocess.CalledProcessError) as exc:
                subprocess.check_output([sys.executable, '-I', '-B', str(ROOT/'agency.py'), action, 'api'],
                                        cwd=self.root, env=self.env, stderr=subprocess.STDOUT)
            self.assertIn(b'ambiguous specialist', exc.exception.output)
        batch = json.loads(self.cli('batch', stdin='"api"\n'))
        self.assertNotIn('brief', batch)
        self.assertEqual(batch['paths'], [r['path'] for r in rows])
        self.assertEqual(json.loads(self.cli('prepare', rows[1]['path']))['path'], rows[1]['path'])

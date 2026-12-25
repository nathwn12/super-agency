import unittest
from pathlib import Path
from proof import snapshot, verify
from agency import INDEX, brief, catalog, compile_index, read_source, roster, route
from dispatch import Mission


def jobs(n):
    return [dict(id=str(i), task='frontend developer', check='render') for i in range(n)]


def receipt(i, state='passed'):
    return dict(id=str(i), state=state, terminal=True, evidence='checked')


class Tests(unittest.TestCase):
    def test_proof(self):
        root = Path(__file__).resolve().parent
        contract = {'a':dict(check='review', files=['agency.py'])}
        digest = snapshot(root, contract)
        receipts = {'a':dict(evidence='test', passed=True, digest=digest)}
        verify(root, contract, digest, receipts)
        for invalid in ({}, {'a':dict(receipts['a'], passed=False)}):
            with self.assertRaises(ValueError):
                verify(root, contract, digest, invalid)
        contract['a']['check'] = 'changed'
        with self.assertRaises(ValueError):
            verify(root, contract, digest, receipts)

    def test_sources(self):
        self.assertEqual(INDEX.read_text('utf8'), compile_index())
        for path, _, _, _, digest in catalog()[0]:
            self.assertEqual(route(path)[0][1], path)
            text = read_source(path, digest)
            self.assertTrue(text)
            self.assertLessEqual(len(brief(text, path)), 2400)

    def test_intent(self):
        for query, expected in [('WCAG keyboard accessibility audit','Accessibility Auditor'),
                                ('backend architect','Backend Architect'),
                                ('frontend developer','Frontend Developer'),
                                ('section 508','Section 508 Accessibility Specialist')]:
            self.assertEqual(route(query)[0][2], expected)
        self.assertFalse(route('zzzzzzzzzz'))

    def test_capacity(self):
        for c in range(3, 31):
            for n in range(1, 45):
                r = roster(n, 'demo', c)
                names = [r['lead'], *r['teams'], *sum(r['teams'].values(), [])]
                self.assertLessEqual(len(names), c)
                self.assertEqual(len(set(names)), len(names))

    def test_capacity_bounds(self):
        def seats(r):
            return [r['lead'], *r['teams'], *sum(r['teams'].values(), [])]
        self.assertEqual(len(seats(roster(40, 'demo'))), 30)
        self.assertEqual(len(seats(roster(40, 'demo', 30))), 30)
        for bad in (2, 31, 100):
            with self.assertRaises(ValueError):
                roster(40, 'demo', bad)

    def test_ready_priority_and_deferred_writer(self):
        work = jobs(5)
        work[0]['after'] = ['1', '2']
        work[1]['writes'] = ['shared']
        work[3]['writes'] = ['SHARED']
        m = Mission('ready', work, capacity=4)
        self.assertEqual(m.advance()['active'], ['1', '2'])
        self.assertEqual(m.advance(receipt(2))['active'], ['1', '4'])
        self.assertEqual(m.advance(receipt(1))['active'], ['4', '0'])
        self.assertEqual(m.advance(receipt(4))['active'], ['0', '3'])
        self.assertEqual(m.advance(receipt(3))['waiting'], [])
        self.assertTrue(m.advance(receipt(0))['complete'])

    def test_refill(self):
        with self.assertRaises(ValueError):
            Mission('demo', jobs(70), 31)
        self.assertEqual(len(Mission('demo', jobs(70)).advance()['assign']), 25)
        m = Mission('demo', jobs(70), 30)
        self.assertEqual(len(m.advance()['assign']), 25)
        self.assertFalse(m.advance(dict(id='0',state='unknown'))['assign'])
        self.assertEqual(len(m.advance(receipt(0))['assign']), 1)
        with self.assertRaises(ValueError):
            m.advance(receipt(0))
        for i in range(1,70):
            result = m.advance(receipt(i))
        self.assertTrue(result['complete'])

    def test_gates(self):
        j = jobs(3)
        j[0]['writes'] = ['UI']
        j[1]['writes'] = ['ui']
        j[2]['after'] = ['0']
        m = Mission('x', j)
        self.assertEqual(m.advance()['active'], ['0'])
        m.advance(dict(state='pause'))
        self.assertFalse(m.advance(receipt(0,'failed'))['assign'])
        self.assertEqual(m.advance(dict(state='resume'))['active'], ['1'])
        self.assertFalse(m.advance(receipt(1))['complete'])
        j[0]['after'] = ['2']
        with self.assertRaises(ValueError):
            Mission('x', j)


if __name__ == '__main__':
    unittest.main()

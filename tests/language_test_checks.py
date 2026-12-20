"""Focused CLI checks for Fairbear's own test syntax."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LanguageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.source = self.folder / 'sample.farrin'

    def cli(self, *args, status=0):
        result = subprocess.run([sys.executable, ROOT / 'fairbear.py', *args],
                                cwd=self.folder, capture_output=True, encoding='utf-8')
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, status, output)
        self.assertNotIn('Traceback', output)
        return output

    def test_normal_run_ignores_tests(self):
        self.source.write_text('let test = 8\nprint test\ntest "hidden":\n    expect false\n')
        self.assertEqual(self.cli('run', '--interpret', self.source), '8\n')

    def test_isolation_and_failures(self):
        self.source.write_text('''fail "main should not run"
test "wrong answer":
    let test = 2 + 2
    expect test is 5
    fail "not reached"
test "runtime":
    fail "broken helper"
test "boolean":
    expect false
test "still works":
    let test = 7
    expect test > 3
''')
        for backend in ('--interpret', '--native'):
            with self.subTest(backend=backend):
                out = self.cli('test', backend, self.source, status=1)
                for part in ('wrong answer', 'line 4', 'expected: 5', 'actual: 4',
                             'broken helper', 'PASS still works', '1 passed, 3 failed'):
                    self.assertIn(part.lower(), out.lower())
                self.assertNotIn('main should not run', out)
                self.assertNotIn('not reached', out)

    def test_discovery_and_modules(self):
        sub = self.folder / 'nested'
        sub.mkdir()
        lib = sub / 'math.farrin'
        lib.write_text('function test(n as Number) -> Number:\n    return n + 1\n'
                       'test "library":\n    expect test(1) is 2\n')
        self.source.write_text('use "nested/math"\ntest "caller":\n    expect test(3) is 4\n')
        (self.folder / 'helper.farrin').write_text('function helper():\n    print 1\n')
        for paths in ((), (self.source,), (self.folder, lib)):
            out = self.cli('test', *paths)
            self.assertIn('2 passed, 0 failed', out)
            self.assertEqual(out.count('PASS library'), 1)

    def test_bad_input(self):
        self.assertIn('missing.farrin', self.cli('test', 'missing.farrin', status=1))
        self.assertIn('No tests', self.cli('test', self.folder, status=1))
        for source, hint in [('expect true', 'inside'), ('test "number":\n    expect 42', 'true or false'),
                             ('let outside = 8\ntest "alone":\n    expect outside is 8', 'outside')]:
            self.source.write_text(source + '\n')
            self.assertIn(hint, self.cli('test', self.source, status=1))

    def test_equality_evaluates_once_and_shows_values(self):
        self.source.write_text('function answer() -> Text:\n    print "called"\n    return "red"\n'
                               'test "values":\n    expect [answer()] is ["blue"]\n'
                               'test "mixed":\n    expect 1 is 1.0\n')
        for backend in ('--interpret', '--native'):
            with self.subTest(backend=backend):
                out = self.cli('test', backend, self.source, status=1)
                self.assertEqual(out.count('called'), 1, out)
                self.assertIn('Expected: ["blue"]; actual: ["red"]', out)
                self.assertIn('PASS mixed', out)

    def test_unrelated_files_do_not_run(self):
        self.source.write_text('test "found":\n    expect true\n')
        (self.folder / 'other.farrin').write_text('test(3)\n')
        self.assertIn('1 passed, 0 failed', self.cli('test'))


if __name__ == '__main__':
    unittest.main()
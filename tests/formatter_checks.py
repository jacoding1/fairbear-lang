"""Run with python tests/formatter_checks.py from the project root."""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fairbear import formatter


class FormatterChecks(unittest.TestCase):
    def test_layout(self):
        source = ('if  true :  \n  # a note  \n  let  x=[1_000,- 2,3+4]\n'
                  '  print  "#  {x[1]+2}"#  unchanged\n\n  print x [ 1 ]-2   ')
        expected = ('if true:\n    # a note\n    let x = [1_000, -2, 3 + 4]\n'
                    '    print "#  {x[1]+2}"  #  unchanged\n\n    print x[1] - 2\n')
        self.assertEqual(formatter.format_source(source), expected)
        self.assertEqual(formatter.format_source(expected), expected)


    def test_multiline_and_encoding(self):
        source = ('\ufeffif true:\r\n\tlet  pets = [\r\n# note\r\n'
                  'Pet ( "Rex" , {"a":1} )\r\n ]\r\n\t# end')
        expected = ('\ufeffif true:\r\n    let pets = [\r\n        # note\r\n'
                    '        Pet("Rex", {"a": 1})\r\n    ]\r\n    # end\r\n')
        self.assertEqual(formatter.format_source(source), expected)
        self.assertEqual(formatter.format_source(expected), expected)

    def test_rejects_changed_tokens_even_if_both_parse(self):
        from unittest.mock import patch
        with patch.object(formatter, "_layout", return_value='print "wrong"\n'):
            with self.assertRaises(ValueError):
                formatter.format_source('print "right"\n')

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(directory.name)

    def fmt(self, *files, check=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = formatter.cmd_fmt(SimpleNamespace(files=list(files), check=check))
        return status, out.getvalue(), err.getvalue()

    def test_check_then_format_directory(self):
        Path("nested").mkdir()
        paths = [Path("main.farrin"), Path("nested/pets.farrin")]
        other = Path("nested/notes.txt")
        for path in paths + [other]:
            path.write_bytes(b"print    1")
        status, out, err = self.fmt(check=True)
        self.assertEqual(status, 1, err)
        for path in paths:
            self.assertIn(path.name, out)
            self.assertEqual(path.read_bytes(), b"print    1")
        self.assertEqual(self.fmt(".", "nested", "main.farrin")[0], 0)
        for path in paths:
            self.assertEqual(path.read_bytes(), b"print 1\n")
        self.assertEqual(other.read_bytes(), b"print    1")
        self.assertEqual(self.fmt(check=True)[0], 0)
        self.assertEqual(self.fmt()[1], "")

    @unittest.skipUnless(os.name == 'nt', 'Windows junctions only')
    def test_windows_junction(self):
        import subprocess
        Path('selected').mkdir()
        Path('outside').mkdir()
        sample = Path('outside/source.farrin')
        sample.write_bytes(b'print   1')
        junction = Path('selected/link')
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(sample.parent.absolute())], check=True)
        try:
            self.assertEqual(self.fmt('selected')[0], 0)
            self.assertEqual(sample.read_bytes(), b'print   1')
            self.assertEqual(self.fmt(str(junction))[0], 1)
        finally:
            junction.rmdir()

    def test_skip_directory_reparse_points(self):
        from unittest.mock import patch
        # Simulate Windows lstat metadata without requiring a junction on Linux.
        folder = Path('junction')
        folder.mkdir()
        outside = folder / 'outside.farrin'
        outside.write_bytes(b'print   1')
        original = Path.lstat
        def metadata(path):
            if path == folder:
                return SimpleNamespace(st_mode=original(path).st_mode, st_file_attributes=0x400)
            return original(path)
        with patch.object(Path, 'lstat', metadata):
            self.assertEqual(self.fmt('.')[0], 0)
            self.assertEqual(outside.read_bytes(), b'print   1')
            self.assertEqual(self.fmt(str(folder))[0], 1)

    def test_invalid_input_is_not_overwritten(self):
        for data in (b"let  missing =", b"\xff", b'print "oops'):
            path = Path("bad.farrin")
            path.write_bytes(data)
            status, _, err = self.fmt(str(path))
            self.assertNotEqual(status, 0)
            self.assertIn(path.name, err)
            self.assertEqual(path.read_bytes(), data)
        self.assertNotEqual(self.fmt("missing.farrin")[0], 0)

    def test_soft_words_and_new_syntax(self):
        source = ('function add (x as Number,y as Number)->Number:\n  return x+y\n'
                  'test "pet":\n  let p=Pet(name:"Rex")\n  print p . name,add (1,2)\n'
                  '  expect p.name is "Rex"\n  add [1,2] to items\n')
        expected = ('function add(x as Number, y as Number) -> Number:\n    return x + y\n'
                    'test "pet":\n    let p = Pet(name: "Rex")\n    print p.name, add(1, 2)\n'
                    '    expect p.name is "Rex"\n    add [1, 2] to items\n')
        self.assertEqual(formatter.format_source(source), expected)

    def test_real_cli(self):
        import subprocess
        cli = [sys.executable, str(Path(__file__).resolve().parents[1] / "fairbear.py"), "fmt"]
        path = Path("hello.farrin")
        path.write_bytes(b"print  2+3")
        for flags, expected in [(["--check"], 1), ([path.name], 0), (["--check"], 0)]:
            result = subprocess.run(cli + flags, capture_output=True)
            self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(path.read_bytes(), b"print 2 + 3\n")
        path.write_bytes(b"print ;")
        result = subprocess.run(cli + ["--expert"], capture_output=True)
        self.assertIn(b"FB001", result.stderr)

if __name__ == "__main__":
    unittest.main()

"""Check that tracing preserves stdout and shows nested source locations."""
from pathlib import Path
import subprocess
import sys
import tempfile

cli = Path(__file__).resolve().parents[1] / 'fairbear.py'
with tempfile.TemporaryDirectory() as folder:
    p = Path(folder) / 'main.farrin'
    (p.parent/'math.farrin').write_text('function bump(n as Number) -> Number:\n    return n + 1\n')
    p.write_text('use "math"\nlet total = 0\nrepeat 2 times:\n    set total to bump(total)\nprint total\n')
    def run():
        result = subprocess.run([sys.executable, cli, 'run', '--steps', p], text=True,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        assert result.returncode == 0, result.stderr
        return result.stdout, result.stderr
    out, trace = run()
    assert out == '2\n', out
    for part in ['main.farrin:2', 'math.farrin:2','return n + 1','n = 0','total = 1','total = 2']:
        assert part in trace, trace
    p.write_text('let s = "hello" # \x1b[31m\nlet xs = [1, 2]\nprint s\n')
    out, trace = run()
    assert '\x1b' not in trace and 'xs = [1, 2]' in trace, trace
    print('PASS: CLI stepping, nested calls, loop, stdout and terminal-safe trace')

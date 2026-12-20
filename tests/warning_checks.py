"""End-to-end checks on the CLI contract used by editors."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = [sys.executable, str(Path(__file__).resolve().parents[1] / 'fairbear.py'), 'check']


def check(source, status=0, flags=('--warn',)):
    result = subprocess.run(CLI + ['--json', '--stdin', *flags, 'demo.farrin'],
                            input=source.encode(), capture_output=True)
    assert result.returncode == status, (source, result)
    return json.loads(result.stdout)


for action in ('set xs to [9]', 'set xs[1] to 8', 'increase xs[1] by 1',
               'add 4 to xs', 'remove item 1 from xs', 'sort xs', 'reverse xs'):
    issues = check('constant xs = [1, 2]\n' + action, 1, ())
    assert [p['code'] for p in issues] == ['FB214'], issues
assert check('constant n as Number', 1)[0]['code'] == 'FB115'
assert check('constant d = {1: 2}\nremove 1 from d', 1)[0]['code'] == 'FB214'
source = """function choose(ok as Boolean) -> Number:
    if ok:
        return 1
    else:
        return 2
    print 99
let lost = 7
let result = choose(true)
print result
"""
assert check(source, flags=()) == []
notes = check(source)
assert [(p['line'], p['code']) for p in notes] == [(6, 'FBW02'), (7, 'FBW01'), (8, 'FBW03')], notes
assert all(p['severity'] == 'warning' and p['hint'] for p in notes)
assert check('let xs = [1]\nif true:\n    add 2 to xs\nprint xs') == []
assert check('repeat 2 times:\n    skip\n    print 1')[0]['code'] == 'FBW02'
assert check('constant X = 1\nprint X') == []
assert check('match true:\n    when true:\n        print 1', 1)[0]['code'] == 'FB243'
assert check('match true:\n    when true:\n        print 1\n    when false:\n        print 2\n    otherwise:\n        print 3')[0]['code'] == 'FBW04'
with tempfile.TemporaryDirectory() as directory:
    folder = Path(directory)
    (folder / 'lib.farrin').write_text('function f() -> Number:\n    let x = 1\n    return 2\n')
    main = folder / 'main.farrin'
    main.write_text('use "lib.farrin"\nprint f()\n')
    r = subprocess.run(CLI + ['--warn', str(main)], capture_output=True, text=True, check=True)
    assert 'lib.farrin:2' in r.stderr and 'FBW01' in r.stderr, r
print('PASS: constants, nested mutations, warnings, imports, JSON and strict match checks')

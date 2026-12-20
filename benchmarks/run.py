"""Compile once, check outputs, then interleave timed runs. No third-party packages."""
import argparse
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
SIZES = dict(numbers=20000000, lists=2000000, structures=10000000,
             dictionaries=3000000, text=50000)


def command(args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE,
                          text=True, timeout=120).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, help='another Fairbear checkout')
    parser.add_argument('--cc', default='gcc')
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--quick', action='store_true', help='small correctness cases, not for timing')
    parser.add_argument('--json', type=Path)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('runs must be positive')
    results = dict(cc=command([args.cc, '--version']).splitlines()[0],
                   python=platform.python_version(), system=platform.platform(), cases={})
    print(results['cc'], results['python'], results['system'], flush=True)
    with tempfile.TemporaryDirectory(prefix='fairbear-bench-') as folder:
        tmp = Path(folder)
        def compile_c(src, label):
            binary = tmp / (label + ('.exe' if os.name == 'nt' else ''))
            command([args.cc, '-std=c11', '-O2', src, '-o', binary, '-lm'] +
                    (['-lshell32'] if os.name == 'nt' else []))
            return binary
        c = compile_c(HERE / 'reference.c', 'ref')
        for name, n in SIZES.items():
            size = str(113 if args.quick else n)
            src = HERE / (name + '.farrin')
            commands = {'C': [c, name, size], 'Python': [sys.executable, HERE/'reference.py', name, size]}
            for label, root in [('baseline', args.baseline), ('Fairbear', HERE.parent)]:
                if root is None:
                    continue
                generated = tmp / (label + '.c')
                command([sys.executable, root/'fairbear.py', 'c', src, '-o', generated])
                commands[label] = [compile_c(generated, label), size]
            answer = command(commands['C'])
            if args.quick:
                commands['interpreter'] = [sys.executable, HERE.parent/'fairbear.py', 'run', '--interpret', src, size]
            times = {key: [] for key in commands}
            labels = list(commands)
            for i in range(0 if args.quick else -1, 1 if args.quick else args.runs):
                for key in labels:
                    start = time.perf_counter_ns()
                    output = command(commands[key])
                    elapsed = (time.perf_counter_ns() - start) / 1e6
                    if output != answer:
                        raise SystemExit(f'{name} {key}: expected {answer}, got {output}')
                    if i >= 0:
                        times[key].append(elapsed)
                labels = labels[1:] + labels[:1]
            ms = {k: round(median(v), 3) for k,v in times.items()}
            results['cases'][name] = dict(n=int(size), output=answer, median_ms=ms, samples_ms=times)
            print(name, size, answer, 'PASS' if args.quick else ms, flush=True)
    if args.json:
        args.json.write_text(json.dumps(results, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    main()

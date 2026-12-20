"""Execute checked tests as independent programs, never running the original main."""
from copy import copy
from pathlib import Path
import re
import subprocess
import sys

from .checker import check
from .diagnostics import (FairbearError, FairbearErrors, FairbearRuntimeError,
                          runtime_message, split_loc)
from .interpreter import ProgramExit, run_program
from .loader import Loader


_TEST_HEADER = re.compile(r"^[ \t]*test[ \t]*['\"]", re.MULTILINE)


def _run(prog, test, path, native):
    from .cli import build_native_cached

    case = copy(prog)  # retain the checker's resolved types and function signatures
    case.main = test.body
    if native:
        exe = build_native_cached(case, path)
        if not exe:
            return False
        sys.stdout.flush()
        status = subprocess.run([exe]).returncode
        if status:
            print(f"Test stopped with exit code {status}.", file=sys.stderr)
        return status == 0
    try:
        run_program(case)
    except FairbearRuntimeError as exc:
        print(runtime_message(exc.line, exc.message, case.file_names), file=sys.stderr)
        return False
    except ProgramExit as exc:
        if exc.code:
            print(f"Test stopped with exit code {exc.code}.", file=sys.stderr)
        return exc.code == 0
    return True


def cmd_test(args) -> int:
    from .cli import find_compiler, NO_COMPILER_HELP, show_problems

    if args.native and not find_compiler():
        print(NO_COMPILER_HELP, file=sys.stderr)
        return 1
    passed = failed = 0
    files = {}
    for name in args.files or ["."]:
        target = Path(name)
        if target.is_dir():
            for child in sorted(target.rglob("*.farrin")):
                if child.is_file() and not any(p.startswith(".") for p in child.relative_to(target).parts):
                    files.setdefault(child.resolve(), False)
        else:
            files[target.resolve()] = True

    seen = set()
    for source, explicit in files.items():
        path = str(source)
        loader = Loader()
        try:
            text = loader.read(path)
            # Avoid treating every library and unrelated example as a standalone program.
            if not explicit and not _TEST_HEADER.search(text.lstrip("\ufeff").replace("\r", "\n")):
                continue
            prog = loader.load(path, text)
            if not prog.tests and not prog.main:
                continue
            check(prog)
        except OSError as exc:
            print(f"Cannot read {path}: {exc.strerror}", file=sys.stderr)
            failed += 1
            continue
        except (FairbearError, FairbearErrors) as exc:
            errors = exc.errors if isinstance(exc, FairbearErrors) else [exc]
            show_problems(errors, loader.files, None, getattr(args, "expert", False))
            failed += 1
            continue
        for test in prog.tests:
            idx, line = split_loc(test.line)
            key = (Path(loader.paths[idx]).resolve(), line)
            if key in seen:
                continue
            seen.add(key)
            try:
                ok = _run(prog, test, path, args.native)
            except (OSError, SystemExit) as exc:
                print(f"Could not run {test.name}: {exc}", file=sys.stderr)
                ok = False
            print(f"{'PASS' if ok else 'FAIL'} {test.name} ({loader.paths[idx]}:{line})", flush=True)
            if ok:
                passed += 1
            else:
                failed += 1
    if not passed and not failed:
        print('No tests found. Add a block like `test "adding works":`.', file=sys.stderr)
        return 1
    print(f"{passed} passed, {failed} failed")
    return int(bool(failed))
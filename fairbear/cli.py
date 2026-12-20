"""The `fairbear` command: one tool for running, building and checking programs.

    fairbear run hello.farrin        run a program (native if a C compiler exists)
    fairbear build hello.farrin      make a stand-alone program (hello / hello.exe)
    fairbear check hello.farrin      look for mistakes without running
    fairbear c hello.farrin          write the generated C code
    fairbear new my_game             start a new project folder
    fairbear doctor                  show what Fairbear found on this computer
    fairbear test                    run Fairbear's own test suite
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from typing import List, Optional, Tuple

from . import __version__
from .checker import check
from .codegen_c import generate_c, link_libs
from .diagnostics import (FairbearError, FairbearErrors, FairbearRuntimeError,
                          format_errors, runtime_message)
from .interpreter import ProgramExit, run_program
from .loader import Loader

IS_WINDOWS = os.name == "nt"


# ------------------------------------------------------------------ output --
def _enable_colors() -> bool:
    if os.environ.get("NO_COLOR") or not sys.stderr.isatty():
        return False
    if IS_WINDOWS:
        try:   # turn on ANSI colours in modern Windows terminals (no shell needed)
            import ctypes
            k32 = ctypes.windll.kernel32
            handle = k32.GetStdHandle(-12)            # STD_ERROR_HANDLE
            mode = ctypes.c_uint32()
            if k32.GetConsoleMode(handle, ctypes.byref(mode)):
                k32.SetConsoleMode(handle, mode.value | 0x0004)   # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        except Exception:
            return False
    return True


def on_big_stack(fn, *args):
    """Run fn on a thread with a big stack, so very deeply nested programs are read
    without crashing Python. Exceptions (including SystemExit) come back to the caller."""
    import threading
    box = {}

    def target():
        try:
            box["result"] = fn(*args)
        except BaseException as exc:      # noqa: B902 - handed back to the main thread
            box["error"] = exc

    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, 200000))
    try:
        old_size = threading.stack_size()
        try:
            threading.stack_size(512 * 1024 * 1024)
        except (ValueError, RuntimeError):
            pass
        t = threading.Thread(target=target, daemon=True)   # Ctrl+C must be able to end it
        t.start()
        while t.is_alive():
            t.join(0.2)                  # short waits keep the main thread responsive to Ctrl+C
        try:
            threading.stack_size(old_size)
        except (ValueError, RuntimeError):
            pass
    finally:
        sys.setrecursionlimit(old_limit)
    if "error" in box:
        raise box["error"]
    return box.get("result")


def paint(text: str, code: str, on: bool) -> str:
    return f"\033[{code}m{text}\033[0m" if on else text


def show_problems(errors: List[FairbearError], files, source, expert: bool):
    text = format_errors(errors, files, source, expert)
    color = _enable_colors()
    if color:
        out = []
        for line in text.split("\n"):
            if line.startswith("Problem in"):
                line = paint(line, "1;31", True)
            elif line.startswith("Hint:"):
                line = paint(line, "33", True)
            elif line.strip() and set(line.strip()) == {"^"}:
                line = paint(line, "1;31", True)
            out.append(line)
        text = "\n".join(out)
    print(text, file=sys.stderr)
    if len(errors) == 1:
        print(file=sys.stderr)
    else:
        print(f"\n{len(errors)} problems found.", file=sys.stderr)


# ----------------------------------------------------------------- compile --
def load(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except FileNotFoundError:
        print(f"I can't find the file '{path}'.", file=sys.stderr)
        if not path.endswith(".farrin") and os.path.exists(path + ".farrin"):
            print(f"Did you mean '{path}.farrin'?", file=sys.stderr)
        sys.exit(2)
    except IsADirectoryError:
        main_file = os.path.join(path, "main.farrin")
        if os.path.exists(main_file):
            return load(main_file)
        print(f"'{path}' is a folder. Give me a .farrin file to run.", file=sys.stderr)
        sys.exit(2)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def front_end(path: str, expert: bool, sources=None):
    """Load (with every used file) + check. Returns the checked program, or
    exits with friendly errors."""
    if os.path.isdir(path) and os.path.exists(os.path.join(path, "main.farrin")):
        path = os.path.join(path, "main.farrin")
    load(path)                    # friendly messages for missing files / folders
    loader = Loader()
    try:
        prog = check(loader.load(path))
    except FairbearErrors as e:
        show_problems(e.errors, loader.files, None, expert)
        sys.exit(1)
    except FairbearError as e:
        show_problems([e], loader.files, None, expert)
        sys.exit(1)
    if sources is not None:
        sources.extend(loader.files)
    return prog, path


# -------------------------------------------------------------- C compilers --
def find_compiler() -> Optional[Tuple[str, List[str]]]:
    """Return (kind, command prefix) for the first C compiler found."""
    env = os.environ.get("FAIRBEAR_CC")
    if env:
        parts = env.split()
        kind = "msvc" if os.path.basename(parts[0]).lower() in ("cl", "cl.exe") else "gcc"
        return kind, parts
    for name in ("gcc", "clang", "cc"):
        exe = shutil.which(name)
        if exe:
            return "gcc", [exe]
    if IS_WINDOWS and shutil.which("cl"):
        return "msvc", [shutil.which("cl")]
    if shutil.which("zig"):
        return "gcc", [shutil.which("zig"), "cc"]
    try:  # `pip install ziglang` gives a complete C compiler on every OS
        import importlib.util
        if importlib.util.find_spec("ziglang") is not None:
            return "gcc", [sys.executable, "-m", "ziglang", "cc"]
    except (ImportError, ValueError):
        pass
    return None


def compile_c(c_path: str, exe_path: str, sanitize: bool = False, quiet: bool = False) -> bool:
    comp = find_compiler()
    if comp is None:
        return False
    kind, prefix = comp
    if kind == "msvc":
        obj_dir = os.path.dirname(os.path.abspath(exe_path))
        cmd = prefix + ["/nologo", "/O2", "/std:c11", "/W0", "/utf-8", c_path,
                        f"/Fe{exe_path}", f"/Fo{obj_dir}{os.sep}", "/link", "/STACK:8388608"]
    else:
        cmd = prefix + ["-std=c11", "-w", c_path, "-o", exe_path]
        if not IS_WINDOWS:
            cmd.append("-lm")
        with open(c_path, "r", encoding="utf-8") as fh:
            cmd += link_libs(fh.read(), IS_WINDOWS, sys.platform == "darwin")
        cmd[len(prefix):len(prefix)] = ["-O1", "-g", "-fsanitize=address,undefined",
                                        "-fno-omit-frame-pointer"] if sanitize else ["-O2"]
        if not IS_WINDOWS:
            cmd.append("-pthread")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                            text=True)
    try:
        out, err = proc.communicate(timeout=4)
    except subprocess.TimeoutExpired:
        if not quiet and sys.stderr.isatty():
            print("(Building your program... the very first time can take a minute or two "
                  "while the C compiler gets ready.)", file=sys.stderr, flush=True)
        out, err = proc.communicate()
    res = subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    if res.returncode != 0:
        if not quiet:
            print("The C compiler failed on the generated code. This is a bug in Fairbear,",
                  "not in your program - please report it.\n", file=sys.stderr)
            print(" ".join(cmd), file=sys.stderr)
            print(res.stdout + res.stderr, file=sys.stderr)
        raise SystemExit(4)
    return True


def cache_dir() -> str:
    """Where built programs are kept between runs. Only you may write there: the cache's
    programs are run without rebuilding, so a folder others can change isn't trusted."""
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        d = os.path.join(base, "Fairbear", "cache")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
        d = os.path.join(base, "fairbear")
    os.makedirs(d, mode=0o700, exist_ok=True)
    if not IS_WINDOWS:
        st = os.lstat(d)
        import stat as stat_mod
        if not stat_mod.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            raise SystemExit(f"Fairbear won't use the cache folder {d}: it isn't a folder you own.")
        if st.st_mode & 0o022:
            os.chmod(d, 0o700)          # older Fairbear versions made it group-writable
    return d


def private_tmp_name(final: str) -> str:
    """A unique name next to `final`, so a finished file can be moved into place in one step."""
    return f"{final}.{os.getpid()}.{os.urandom(4).hex()}.tmp"


def build_native_cached(prog, path: str, sanitize: bool = False) -> Optional[str]:
    comp = find_compiler()
    if comp is None:
        return None
    c_src = generate_c(prog, path)
    key = hashlib.sha256((c_src + repr(comp) + str(sanitize) + __version__).encode()).hexdigest()[:20]
    d = cache_dir()
    exe = os.path.join(d, key + (".exe" if IS_WINDOWS else ""))
    if not os.path.exists(exe):
        c_path = os.path.join(d, key + ".c")
        with open(c_path, "w", encoding="utf-8") as fh:
            fh.write(c_src)
        # build under a private name, then move it into place in one step, so two runs at
        # once (or a build cut short) never leave a half-written program in the cache
        tmp = private_tmp_name(exe) + (".exe" if IS_WINDOWS else "")
        try:
            compile_c(c_path, tmp, sanitize)
            os.replace(tmp, exe)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    return exe


NO_COMPILER_HELP = """\
To build a stand-alone program, Fairbear needs a C compiler, and I couldn't find one.
(You can still run programs any time with:  fairbear run your_program.farrin)

Easiest way, on any computer:
  python -m pip install ziglang

Other ways:
  Windows : Visual Studio Build Tools (cl), or "w64devkit" / MSYS2 (gcc)
  macOS   : xcode-select --install
  Linux   : sudo apt install gcc
Then check with:  fairbear doctor"""


# ---------------------------------------------------------------- commands --
def cmd_run(args) -> int:
    sources = [] if args.steps else None
    prog, path = front_end(args.file, args.expert, sources)
    mode = "interpret" if args.interpret or args.steps else "native" if args.native else "auto"
    if mode != "interpret":
        exe = build_native_cached(prog, path, sanitize=args.sanitize)
        if exe:
            sys.stdout.flush()
            return subprocess.run([exe] + list(args.program_args or [])).returncode
        if mode == "native":
            print(NO_COMPILER_HELP, file=sys.stderr)
            return 1
    try:
        from .steps import terminal_steps
        run_program(prog, args=list(args.program_args or []),
                    before_statement=terminal_steps(sources) if args.steps else None)
    except ProgramExit as e:
        sys.stdout.flush()
        return e.code
    except FairbearRuntimeError as e:
        sys.stdout.flush()
        print(runtime_message(e.line, e.message, getattr(prog, "file_names", None)), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


def default_exe_name(path: str) -> str:
    base = os.path.splitext(os.path.basename(path))[0]
    if base == "main":
        base = os.path.basename(os.path.dirname(os.path.abspath(path))) or "program"
    return base + (".exe" if IS_WINDOWS else "")


def cmd_build(args) -> int:
    prog, path = front_end(args.file, args.expert)
    if find_compiler() is None:
        print(NO_COMPILER_HELP, file=sys.stderr)
        return 1
    out = args.output or default_exe_name(path)
    c_src = generate_c(prog, path)
    c_path = os.path.join(cache_dir(), hashlib.sha256(c_src.encode()).hexdigest()[:20] + ".c")
    with open(c_path, "w", encoding="utf-8") as fh:
        fh.write(c_src)
    compile_c(c_path, out, args.sanitize)
    print(f"Built {out}")
    return 0


def cmd_c(args) -> int:
    prog, path = front_end(args.file, args.expert)
    c_src = generate_c(prog, path)
    out = args.output or os.path.splitext(path)[0] + ".c"
    if out == "-":
        sys.stdout.write(c_src)
    else:
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(c_src)
        print(f"Wrote {out}")
    return 0


def cmd_check(args) -> int:
    if args.json:
        return check_json(args)
    from .diagnostics import split_loc
    sources = []
    prog, path = front_end(args.file, args.expert, sources)
    if args.warn and prog.warnings:
        for note in prog.warnings:
            idx, line = split_loc(note.line)
            print(f"{sources[idx][0]}:{line}:{note.col}: warning {note.code}: {note.message}"
                  f"\nHint: {note.hint}", file=sys.stderr)
        print(f"{path}: no errors found.")
    else:
        print(f"{path}: no problems found.")
    return 0


def check_json(args) -> int:
    """Machine-readable check for editors: prints a JSON list of problems.
    With --stdin the program text is read from stdin (unsaved editor text),
    while `file` still says where it lives (for `use` paths)."""
    import json
    from .diagnostics import split_loc
    source = sys.stdin.buffer.read().decode("utf-8", "replace") if args.stdin else None
    loader = Loader()
    problems = []
    try:
        if source is None and not os.path.isfile(args.file):
            raise FairbearError("FB000", f"I can't find the file '{args.file}'.")
        prog = check(loader.load(args.file, source))
        if args.warn:
            problems = prog.warnings
    except FairbearErrors as e:
        problems = e.errors
    except FairbearError as e:
        problems = [e]
    except (OSError, RecursionError) as e:
        problems = [FairbearError("FB000", f"Fairbear couldn't check this file: {e}")]
    out = []
    for p in sorted(problems, key=lambda p: (p.line, p.col)):
        idx, line = split_loc(p.line)
        file = loader.paths[idx] if idx < len(loader.paths) else os.path.abspath(args.file)
        out.append({"file": os.path.abspath(file), "line": line, "col": p.col, "length": p.length,
                    "message": p.message, "hint": p.hint, "code": p.code})
        if args.warn:
            out[-1]["severity"] = "warning" if p.code.startswith("FBW") else "error"
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return int(any(p.get("severity") != "warning" for p in out))


HELLO = '''# Welcome to Fairbear!
# Run this program with:  fairbear run main.farrin

let name = ask "What is your name?"
print "Hello, {name}! Nice to meet you."

let lucky = random number from 1 to 10
print "Your lucky number today is {lucky}."
'''


def cmd_new(args) -> int:
    folder = args.name
    if os.path.exists(folder):
        print(f"'{folder}' already exists. Pick another name.", file=sys.stderr)
        return 1
    os.makedirs(folder)
    with open(os.path.join(folder, "main.farrin"), "w", encoding="utf-8") as fh:
        fh.write(HELLO)
    print(f"Created {folder}/main.farrin")
    print(f"Try it:  cd {folder}  then  fairbear run main.farrin")
    return 0


def cmd_doctor(args) -> int:
    print(f"Fairbear {__version__}")
    print(f"Python   {sys.version.split()[0]}  ({sys.executable})")
    comp = find_compiler()
    if comp:
        print(f"C compiler: {' '.join(comp[1])}  -> programs run natively at full speed")
    else:
        print("C compiler: none found -> programs run in the built-in interpreter")
        print("            (install gcc/clang/Visual Studio to build stand-alone programs)")
    return 0


def cmd_test(args) -> int:
    from .testing import cmd_test as run_tests
    return run_tests(args)


def cmd_fmt(args) -> int:
    from .formatter import cmd_fmt as format_files
    return format_files(args)


def cmd_self_test(args) -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    runner = os.path.join(root, "tests", "run_tests.py")
    if not os.path.isfile(runner):
        print("The compiler tests need a source checkout. For your own tests, use fairbear test.", file=sys.stderr)
        return 1
    extra = ["--asan"] if args.sanitize else []
    return subprocess.run([sys.executable, runner] + extra).returncode


def main(argv: Optional[List[str]] = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
            # typed input: broken UTF-8 becomes U+FFFD (like the C runtime); lines end only at \n
            sys.stdin.reconfigure(encoding="utf-8", errors="replace", newline="\n")
        except (ValueError, OSError, AttributeError):
            pass
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0].endswith(".farrin"):
        argv.insert(0, "run")      # `fairbear hello.farrin` == `fairbear run hello.farrin`
    p = argparse.ArgumentParser(prog="fairbear", description="Fairbear: readable like English, fast like C.")
    p.add_argument("--version", action="version", version=f"Fairbear {__version__}")
    sub = p.add_subparsers(dest="command")

    def add(name, fn, help_, file=True):
        sp = sub.add_parser(name, help=help_)
        if file:
            sp.add_argument("file")
        sp.add_argument("--expert", action="store_true", help="show error codes")
        sp.set_defaults(fn=fn)
        return sp

    r = add("run", cmd_run, "run a program")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--interpret", action="store_true", help="always use the built-in interpreter")
    g.add_argument("--steps", action="store_true", help="show each statement and its variables before it runs")
    g.add_argument("--native", action="store_true", help="always compile with a C compiler")
    r.add_argument("--sanitize", action="store_true", help=argparse.SUPPRESS)
    r.add_argument("program_args", nargs=argparse.REMAINDER,
                   help="words passed to the program (it reads them with arguments())")
    b = add("build", cmd_build, "build a stand-alone program")
    b.add_argument("-o", "--output")
    b.add_argument("--sanitize", action="store_true", help=argparse.SUPPRESS)
    c = add("c", cmd_c, "write the generated C code")
    c.add_argument("-o", "--output")
    ck = add("check", cmd_check, "check a program for mistakes")
    ck.add_argument("--warn", action="store_true", help="also show non-blocking suggestions")
    ck.add_argument("--json", action="store_true", help="print problems as JSON (for editors)")
    ck.add_argument("--stdin", action="store_true", help="with --json: read the program text from stdin")
    n = sub.add_parser("new", help="start a new project")
    n.add_argument("name")
    n.set_defaults(fn=cmd_new)
    sub.add_parser("doctor", help="show what Fairbear can use on this computer").set_defaults(fn=cmd_doctor)
    t = add("test", cmd_test, "run test blocks in files or folders", file=False)
    t.add_argument("files", nargs="*", help="files or folders (default: current folder)")
    mode = t.add_mutually_exclusive_group()
    mode.add_argument("--interpret", action="store_true", help="use the built-in interpreter")
    mode.add_argument("--native", action="store_true", help="compile tests with a C compiler")
    fmt = add("fmt", cmd_fmt, "format Fairbear files", file=False)
    fmt.add_argument("files", nargs="*", help="files or folders (default: current folder)")
    fmt.add_argument("--check", action="store_true", help="report changes without writing files")
    suite = sub.add_parser("self-test", help="run the compiler's own tests from a source checkout")
    suite.add_argument("--sanitize", action="store_true")
    suite.set_defaults(fn=cmd_self_test)
    sub.add_parser("version", help="show the version").set_defaults(
        fn=lambda a: print(f"Fairbear {__version__}") or 0)

    args = p.parse_args(argv)
    if not getattr(args, "fn", None):
        p.print_help()
        return 0
    try:
        return on_big_stack(args.fn, args) or 0
    except KeyboardInterrupt:
        sys.stdout.flush()
        print("\n(Stopped.)", file=sys.stderr)
        return 130
    except RecursionError:
        print("Problem: this program is nested too deeply for Fairbear to read "
              "(brackets or blocks inside each other thousands of times).\n"
              "Hint: Split it into smaller steps with variables or functions.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

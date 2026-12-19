#!/usr/bin/env python3
"""Fairbear test suite.

tests/run/NAME.farrin     a program to run
tests/run/NAME.out        exactly what it must print (stdout)
tests/run/NAME.in         optional: what to type in (stdin)
tests/run/NAME.err        optional: the runtime error it must stop with
tests/errors/NAME.farrin  a program with a mistake
tests/errors/NAME.err     text the compile error must contain

Every run test is executed TWICE - by the built-in interpreter and as a
native C program - and both must produce identical output. Native runs
count live heap objects and fail on any leak. With --asan, native builds
also use AddressSanitizer + UndefinedBehaviorSanitizer.

    python tests/run_tests.py            run everything
    python tests/run_tests.py --asan     also check memory safety with sanitizers
    python tests/run_tests.py --update   write missing .out files from the interpreter
    python tests/run_tests.py lists      only tests whose name contains "lists"
"""

import argparse
import concurrent.futures as cf
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CLI = [sys.executable, os.path.join(ROOT, "fairbear.py")]
SEED = "20251218"


def read(path):
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


ARGS = {}   # program path -> words passed after it (from a .args file)


def run(mode, src, stdin_text, extra=(), screenshot=None, input_script=None):
    env = dict(os.environ, FAIRBEAR_SEED=SEED, FAIRBEAR_LEAKCHECK="1", PYTHONIOENCODING="utf-8",
               ASAN_OPTIONS="detect_leaks=1:abort_on_error=0", UBSAN_OPTIONS="halt_on_error=1",
               FAIRBEAR_HEADLESS="1", FAIRBEAR_FRAMES="600", FAIRBEAR_NOW="2026-12-19 14:05:09")
    env.pop("FAIRBEAR_SCREENSHOT", None)
    env.pop("FAIRBEAR_INPUT", None)
    if screenshot:
        env["FAIRBEAR_SCREENSHOT"] = screenshot
    if input_script:
        env["FAIRBEAR_INPUT"] = input_script
    cmd = CLI + ["run", f"--{mode}", *extra, src] + list(ARGS.get(src, []))
    code, out, err = run_tree(cmd, stdin_text or b"", env, int(os.environ.get("FAIRBEAR_TEST_TIMEOUT", "120")))
    if code is None:
        return None, "", f"timed out. Output so far:\n{out[-600:]}\n{err[-600:]}"
    return code, out.replace("\r\n", "\n"), err.replace("\r\n", "\n")


def run_tree(cmd, stdin_bytes, env, timeout):
    """Run cmd; on timeout kill it *and everything it started* (the compiled program),
    otherwise a hung grandchild keeps the pipes open and the test run waits forever."""
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, **kw)
    try:
        out, err = p.communicate(stdin_bytes, timeout=timeout)
        return p.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            import signal
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
        try:
            out, err = p.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            p.kill()
            out, err = b"", b""
        return None, (out or b"").decode("utf-8", "replace"), (err or b"").decode("utf-8", "replace")


def check_run(name, modes, update=False):
    base = os.path.join(HERE, "run", name)
    src = base + ".farrin"
    stdin_text = None
    if os.path.exists(base + ".in"):            # raw bytes: tests may feed broken UTF-8 on purpose
        with open(base + ".in", "rb") as fh:
            stdin_text = fh.read().replace(b"\r\n", b"\n") if not name.startswith("security_") else fh.read()
    want_err = (read(base + ".err") or "").strip()
    problems = []
    results = {}
    shots = {}
    shot_dir = os.path.join(ROOT, "build", "screens")
    os.makedirs(shot_dir, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "build", "file_test"), exist_ok=True)   # scratch folder for file tests
    input_script = base + ".input" if os.path.exists(base + ".input") else None
    if os.path.exists(base + ".args"):
        with open(base + ".args", encoding="utf-8") as fh:
            import shlex
            ARGS[src] = shlex.split(fh.read())
    for label, mode, extra in modes:
        shot = os.path.join(shot_dir, f"{name}.{label}.ppm")
        if os.path.exists(shot):
            os.remove(shot)
        code, out, err = run(mode, src, stdin_text, extra, shot, input_script)
        if os.path.exists(shot):
            with open(shot, "rb") as fh:
                shots[label] = fh.read()
        results[label] = (code, out, err)
        if code is None:
            problems.append(f"{label}: {err}")
            continue
        if want_err:
            if code != 1 or want_err not in err:
                problems.append(f"{label}: expected runtime error\n  {want_err}\n got (exit {code}):\n  {err.strip()}")
        elif code != 0 or err.strip():
            problems.append(f"{label}: exit {code}\n{err.strip()}")
    if update and "interpreter" in results and read(base + ".out") is None:
        with open(base + ".out", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(results["interpreter"][1])
    # pictures: every backend must draw exactly the same pixels, matching the saved fingerprint
    if shots or os.path.exists(base + ".screen"):
        import hashlib
        digests = {label: hashlib.sha256(data).hexdigest() for label, data in shots.items()}
        if len(set(digests.values())) > 1:
            problems.append(f"backends drew different pictures: {digests} (see build/screens/)")
        if update and digests and not os.path.exists(base + ".screen"):
            with open(base + ".screen", "w") as fh:
                fh.write(next(iter(digests.values())) + "\n")
        want_shot = (read(base + ".screen") or "").strip()
        for label, d in digests.items():
            if want_shot and d != want_shot:
                problems.append(f"{label}: picture changed (see build/screens/{name}.{label}.ppm)")
        if want_shot and not digests:
            problems.append("expected a picture, but none was drawn")
    want_out = read(base + ".out")
    if want_out is None:
        problems.append("missing .out file (run with --update after checking the output by hand)")
    else:
        for label, (code, out, _) in results.items():
            if code is not None and out != want_out:
                problems.append(f"{label}: output differs\n--- expected ---\n{want_out}--- got ---\n{out}")
    return name, problems


def check_error(name):
    base = os.path.join(HERE, "errors", name)
    want = (read(base + ".err") or "").strip()
    res = subprocess.run(CLI + ["check", base + ".farrin"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err = res.stderr.decode("utf-8", "replace").replace("\r\n", "\n")
    if res.returncode == 0:
        return name, ["expected a compile error, but the program was accepted"]
    if not want:
        return name, ["missing .err file"]
    if want not in err:
        return name, [f"expected error containing:\n  {want}\ngot:\n{err}"]
    return name, []


def check_docs():
    """Every ```fairbear block in the docs must pass `fairbear check`."""
    import re
    import tempfile
    results = []
    for doc in ("LANGUAGE.md", "README.md"):
        text = read(os.path.join(ROOT, doc)) or ""
        for i, block in enumerate(re.findall(r"```fairbear\n(.*?)```", text, re.S)):
            with tempfile.NamedTemporaryFile("w", suffix=".farrin", delete=False, encoding="utf-8") as fh:
                fh.write(block)
            res = subprocess.run(CLI + ["check", fh.name], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            os.remove(fh.name)
            problems = [] if res.returncode == 0 else [block + res.stderr.decode("utf-8", "replace")]
            results.append((f"docs:{doc}#{i + 1}", problems))
    examples = os.path.join(ROOT, "examples")
    for name in sorted(os.listdir(examples)):
        if name.endswith(".farrin"):
            res = subprocess.run(CLI + ["check", os.path.join(examples, name)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            results.append((f"example:{name}", [] if res.returncode == 0 else
                            [res.stderr.decode("utf-8", "replace")]))
    return results


def find_compiler():
    sys.path.insert(0, ROOT)
    from fairbear.cli import find_compiler as fc
    return fc()


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # old Windows consoles
    ap = argparse.ArgumentParser()
    ap.add_argument("filter", nargs="?", default="")
    ap.add_argument("--asan", action="store_true")
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--interpret-only", action="store_true")
    args = ap.parse_args()

    modes = [("interpreter", "interpret", ())]
    if not args.interpret_only:
        if find_compiler():
            modes.append(("native", "native", ()))
            if args.asan:
                modes.append(("native+asan", "native", ("--sanitize",)))
        else:
            print("(no C compiler found: testing the interpreter only)\n")

    run_names = sorted(f[:-7] for f in os.listdir(os.path.join(HERE, "run"))
                       if f.endswith(".farrin") and args.filter in f)
    err_names = sorted(f[:-7] for f in os.listdir(os.path.join(HERE, "errors"))
                       if f.endswith(".farrin") and args.filter in f)
    print(f"Running {len(run_names)} program tests x {len(modes)} backend(s) "
          f"({', '.join(m[0] for m in modes)}) and {len(err_names)} error tests...\n")

    failed = 0
    with cf.ThreadPoolExecutor(max_workers=os.cpu_count() or 4) as pool:
        futures = [pool.submit(check_run, n, modes, args.update) for n in run_names]
        futures += [pool.submit(check_error, n) for n in err_names]
        results = [f.result() for f in futures]
    if not args.filter:
        results += check_docs()
    for name, problems in results:
        if problems:
            failed += 1
            print(f"[FAIL] {name}")
            for p in problems:
                print("   " + p.replace("\n", "\n   "))
        else:
            print(f"[PASS] {name}")
    total = len(results)
    print(f"\nSummary: {total - failed}/{total} passed", "✅" if failed == 0 else f"({failed} failed) ❌")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

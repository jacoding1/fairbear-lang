
import os, sys, subprocess, shutil, platform

ROOT = os.path.dirname(os.path.abspath(__file__))
FAIRBEARC = os.path.join(ROOT, "fairbearc.py")
RUNTIME_C = os.path.join(ROOT, "runtime.c")
RUNTIME_H = os.path.join(ROOT, "runtime.h")
TESTS = os.path.join(ROOT, "tests")
NEG_TESTS = os.path.join(TESTS, "neg")

def find_compiler():
    # Try MSVC cl first (Windows), then gcc, then clang
    for cmd in [["cl"], ["gcc"], ["clang"]]:
        try:
            subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
            return cmd[0]
        except FileNotFoundError:
            continue
    print("No C compiler found. Install Visual Studio (cl) or MinGW (gcc) or clang.", file=sys.stderr)
    sys.exit(1)

def build_and_run(src_aur, expected_out):
    name = os.path.splitext(os.path.basename(src_aur))[0]
    outdir = os.path.join(ROOT, "build", "tests")
    os.makedirs(outdir, exist_ok=True)
    out_c = os.path.join(outdir, f"{name}.c")
    exe = os.path.join(outdir, f"{name}.exe" if os.name == "nt" else name)

    # Transpile
    res = subprocess.run([sys.executable, FAIRBEARC, src_aur, out_c], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        return False, f"Transpile failed:\n{res.stderr}"

    cc = find_compiler()
    if cc == "cl":
        # MSVC
        cmd = ["cl", "/nologo", "/O2", out_c, RUNTIME_C, "/Fe:"+exe]
    else:
        # gcc/clang
        cmd = [cc, "-std=c11", "-O2", out_c, RUNTIME_C, "-o", exe]

    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        return False, f"Compile failed ({cc}):\n{res.stdout}\n{res.stderr}"

    run = subprocess.run([exe], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if run.returncode != 0:
        return False, f"Program exited with code {run.returncode}:\n{run.stdout}\n{run.stderr}"

    got = run.stdout
    with open(expected_out, "r", encoding="utf-8") as f:
        want = f.read()
    if got != want:
        diff = []
        diff.append("EXPECTED:")
        diff.append(want)
        diff.append("GOT:")
        diff.append(got)
        return False, "\n".join(diff)
    return True, ""

def test_negative(src_aur, expected_err_file):
    """Test that compilation fails with expected error message"""
    name = os.path.splitext(os.path.basename(src_aur))[0]
    outdir = os.path.join(ROOT, "build", "tests")
    os.makedirs(outdir, exist_ok=True)
    out_c = os.path.join(outdir, f"{name}.c")

    # Transpile - should fail
    res = subprocess.run([sys.executable, FAIRBEARC, src_aur, out_c], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    
    if res.returncode == 0:
        return False, "Expected compilation to fail, but it succeeded"
    
    # Check if error message contains expected substring
    with open(expected_err_file, "r", encoding="utf-8") as f:
        expected_error = f.read().strip()
    
    error_output = res.stderr.strip()
    if expected_error in error_output:
        return True, ""
    else:
        return False, f"Expected error containing '{expected_error}', got:\n{error_output}"

def main():
    # Positive tests
    pos_tests = []
    for fname in os.listdir(TESTS):
        if fname.endswith(".farrin"):
            pos_tests.append(os.path.join(TESTS, fname))
    pos_tests.sort()

    # Negative tests
    neg_tests = []
    if os.path.exists(NEG_TESTS):
        for fname in os.listdir(NEG_TESTS):
            if fname.endswith(".farrin"):
                neg_tests.append(os.path.join(NEG_TESTS, fname))
    neg_tests.sort()

    total_tests = len(pos_tests) + len(neg_tests)
    failed = 0
    
    print(f"Running {len(pos_tests)} positive tests and {len(neg_tests)} negative tests ({total_tests} total)...\n")
    
    # Run positive tests
    print("=== Positive Tests ===")
    for t in pos_tests:
        base = os.path.splitext(os.path.basename(t))[0]
        ok, msg = build_and_run(t, os.path.join(TESTS, base + ".out"))
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {base}")
        if not ok:
            failed += 1
            if msg:
                print(msg)
                print("-"*60)
    
    # Run negative tests
    if neg_tests:
        print("\n=== Negative Tests ===")
        for t in neg_tests:
            base = os.path.splitext(os.path.basename(t))[0]
            err_file = os.path.join(NEG_TESTS, base + ".err")
            if os.path.exists(err_file):
                ok, msg = test_negative(t, err_file)
                status = "PASS" if ok else "FAIL"
                print(f"[{status}] {base}")
                if not ok:
                    failed += 1
                    if msg:
                        print(msg)
                        print("-"*60)
            else:
                print(f"[SKIP] {base} (no .err file)")

    print(f"\nSummary: {total_tests - failed}/{total_tests} passed", "✅" if failed == 0 else f"({failed} failed) ❌")
    sys.exit(0 if failed == 0 else 1)

if __name__ == "__main__":
    main()

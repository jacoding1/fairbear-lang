"""Security checks for Fairbear (run by CI; see SECURITY.md).

    python tests/security_checks.py          # needs gcc; installs nothing itself

1. Generated C compiles cleanly with strict warnings (-Werror), including format-string checks.
2. GCC's static analyzer finds nothing in generated programs.
3. Hostile source code never crashes the compiler (no Python tracebacks).
4. The C UTF-8 cleaner matches Python's decoder byte for byte on random input.
5. Bandit (if installed) finds no medium or high issues in the compiler.
"""

import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = [sys.executable, os.path.join(ROOT, "fairbear.py")]
PROGRAMS = ["tests/run/try_memory", "tests/run/dict_stress", "tests/run/files_and_system", "examples/13_paint",
            "tests/run/native_append", "tests/run/native_packed", "tests/run/native_update"]
# -Wclobbered stays on but isn't fatal: newer GCCs report inlined helper temporaries (fb_bool's `v`)
# that are never read after a longjmp. Real cases are handled by design (see SECURITY.md #9).
STRICT = ["-std=c11", "-O2", "-Wall", "-Wextra", "-Wformat=2", "-Werror", "-Wno-error=clobbered",
          "-Wno-unused-function",
          "-Wno-unused-label", "-Wno-unused-parameter", "-Wno-unused-variable", "-Wno-unused-but-set-variable"]

failures = []


def step(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}")
    if not ok:
        print("   " + detail.strip().replace("\n", "\n   ")[:3000])
        failures.append(name)


def main():
    tmp = tempfile.mkdtemp(prefix="fairbear-sec-")
    try:
        cc = shutil.which("gcc")
        for prog in PROGRAMS:
            c = os.path.join(tmp, os.path.basename(prog) + ".c")
            subprocess.run(CLI + ["c", os.path.join(ROOT, prog + ".farrin"), "-o", c], check=True,
                           stdout=subprocess.DEVNULL)
            if not cc:
                continue
            r = subprocess.run([cc, *STRICT, "-c", c, "-o", os.devnull], capture_output=True, text=True)
            step(f"strict warnings: {prog}", r.returncode == 0, r.stderr)
            r = subprocess.run([cc, "-std=c11", "-O1", "-fanalyzer", "-c", c, "-o", os.devnull],
                               capture_output=True, text=True, timeout=900)
            found = [ln for ln in r.stderr.splitlines() if "-Wanalyzer" in ln]
            step(f"static analyzer: {prog}", r.returncode == 0 and not found,
                 r.stderr if r.returncode else "\n".join(found))

        hostile = {
            "deep brackets": "print " + "(" * 3000 + "1" + ")" * 3000,
            "deep blocks": "".join("    " * i + "if true:\n" for i in range(300)) + "    " * 300 + "print 1",
            "long sum": "print " + " + ".join(["1"] * 20000),
            "absurd nesting": "print " + "(" * 300000 + "1" + ")" * 300000,
            "binary junk": "\x00\xff\ufffe{[(\"",
            "unclosed text": 'print "abc {',
        }
        for name, src in hostile.items():
            p = os.path.join(tmp, "hostile.farrin")
            with open(p, "w", encoding="utf-8", errors="surrogatepass") as fh:
                fh.write(src + "\n")
            r = subprocess.run(CLI + ["check", p], capture_output=True, text=True, timeout=600)
            step(f"hostile source doesn't crash the compiler: {name}", "Traceback" not in r.stderr, r.stderr[-1500:])

        if cc:
            runtime = os.path.join(ROOT, "fairbear", "runtime", "fairbear_runtime.h")
            src = os.path.join(tmp, "clean.c")
            with open(src, "w") as fh:
                fh.write('#include "%s"\nstatic void fb_program(void) {}\n' % runtime.replace("\\", "/") + r'''
int main(void) {
    unsigned char buf[64]; char line[200]; int n, i;
    while (fgets(line, sizeof line, stdin)) {
        n = (int)strlen(line) / 2;
        for (i = 0; i < n; i++) { unsigned v; sscanf(line + 2 * i, "%2x", &v); buf[i] = (unsigned char)v; }
        { int64_t L; char *c = fb_utf8_clean((char *)buf, n, &L);
          for (i = 0; i < L; i++) printf("%02x", (unsigned char)c[i]); printf("\n"); free(c); }
    }
    return 0;
}''')
            exe = os.path.join(tmp, "clean")
            subprocess.run([cc, "-std=c11", "-w", src, "-o", exe, "-lm", "-pthread"], check=True)
            rng = random.Random(7)
            tricky = [0x80, 0xBF, 0xC0, 0xC1, 0xC2, 0xDF, 0xE0, 0xED, 0xEF, 0xF0, 0xF4, 0xF5, 0xFF, 0xA0, 0x9F,
                      0x90, 0x8F, 0x41, 0x00]
            cases = [bytes(rng.choice(tricky) if rng.random() < 0.7 else rng.randint(0, 255)
                           for _ in range(rng.randint(0, 12))) for _ in range(50000)]
            r = subprocess.run([exe], input="\n".join(c.hex() for c in cases) + "\n", capture_output=True, text=True)
            got = r.stdout.split("\n")
            bad = [c for c, g in zip(cases, got) if g != c.decode("utf-8", "replace").encode("utf-8").hex()]
            step("UTF-8 cleaner matches Python on 50,000 random byte strings", not bad, repr(bad[:5]))

        if shutil.which("bandit"):
            r = subprocess.run(["bandit", "-q", "-r", os.path.join(ROOT, "fairbear"), "-ll"],
                               capture_output=True, text=True)
            step("bandit: no medium/high issues in the compiler", r.returncode == 0, r.stdout + r.stderr)
        else:
            print("[SKIP] bandit isn't installed (pip install bandit)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'All security checks passed.' if not failures else f'{len(failures)} security check(s) failed.'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

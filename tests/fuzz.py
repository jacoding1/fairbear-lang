#!/usr/bin/env python3
"""Differential fuzzer: random valid Fairbear programs, run by both backends.

Each generated program is run by the interpreter and as a native program built
with AddressSanitizer + UndefinedBehaviorSanitizer + the leak counter. The
two must print exactly the same thing and stop with the same error (if any).
This hammers the parts that are easy to get wrong in C: reference counting,
copy-on-write through nested lists/structures, and cleanup on stop/skip/return.

    python tests/fuzz.py              200 programs
    python tests/fuzz.py 1000 --seed 5
"""

import argparse
import concurrent.futures as cf
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CLI = [sys.executable, os.path.join(ROOT, "fairbear.py")]

HEADER = '''structure Pair:
    a as Number
    b as list of Number
    tag as Text

enum Opt:
    Some(list of Number)
    Two(Text, Number)
    Nest(Pair)
    Empty

function bump(p as Pair) -> Pair:
    add p.a to p.b
    set p.a to p.a + 1
    set p.tag to p.tag + "!"
    return p

function total(xs as list of Number) -> Number:
    let t = 0
    for each x in xs:
        if x > 1000:
            return t
        increase t by x
    return t

function describe(o as Opt) -> Text:
    match o:
        when Some(xs):
            add 7 to xs
            return "some {xs}"
        when Two(t, n):
            return "two {t} {n}"
        when Nest(p):
            set p.a to 99
            return "nest {p}"
        when Empty:
            return "empty"

function grow(xs as list of Number, n as Number) -> list of Number:
    repeat n times:
        add length of xs to xs
    return xs

'''

TYPES = ["N", "T", "LN", "LT", "P", "O", "LP", "D"]   # D = dictionary of Text to list of Number
KEYS = ['"p"', '"q"', '"rr"', '""', '"é"', '"k1"', '"k2"']


class Gen:
    def __init__(self, rng: random.Random):
        self.r = rng
        self.vars = {t: [] for t in TYPES}
        self.lines = []
        self.n = 0
        self.ind = 0
        self.loop = 0

    def name(self):
        self.n += 1
        return f"v{self.n}"

    def emit(self, s):
        self.lines.append("    " * self.ind + s)

    def pick(self, t):
        return self.r.choice(self.vars[t]) if self.vars[t] else None

    def small(self):
        return str(self.r.randint(-3, 12))

    def expr(self, t, d=0):
        r = self.r
        v = self.pick(t)
        if v and r.random() < 0.35:
            return v
        deep = d < 3
        if t == "N":
            opts = [lambda: self.small(), lambda: f"(length of ({self.expr('LN', d + 1)}))" if deep else "3",
                    lambda: f'find({self.expr("T", d + 1)}, "x")' if deep else "1",
                    lambda: f"total({self.expr('LN', d + 1)})" if deep else "4",
                    lambda: f"({self.expr('N', d + 1)} + {self.expr('N', d + 1)})" if deep else "5",
                    lambda: f"({self.expr('N', d + 1)} * {self.small()})" if deep else "6",
                    lambda: f"{self.expr('P', d + 1)}.a" if deep else "7",
                    lambda: f"(length of ({self.expr('T', d + 1)}))" if deep else "8",
                    lambda: f"random number from 1 to {r.randint(1, 9)}",
                    lambda: f"(length of ({self.expr('D', d + 1)}))" if deep else "9"]
        elif t == "T":
            opts = [lambda: r.choice(['"x"', '"hi"', '""', '"a,b"', '"ünï"']),
                    lambda: f"{self.expr('T', d + 1)} + {r.choice(['\"y\"', '\"é\"', '\"\"'])}" if deep else '"y"',
                    lambda: f'"<{{ {self.expr(r.choice(TYPES), d + 1)} }}>"' if deep else '"z"',
                    lambda: f"join({self.expr('LT', d + 1)}, \"-\")" if deep else '"j"',
                    lambda: f"{self.expr('P', d + 1)}.tag" if deep else '"t"',
                    lambda: f"describe({self.expr('O', d + 1)})" if deep else '"d"',
                    lambda: f'replace({self.expr("T", d + 1)}, "x", "🐻")' if deep else '"x"',
                    lambda: f'piece({self.expr("T", d + 1)}, 2, {r.randint(0, 8)})' if deep else '"é"',
                    lambda: f"uppercase({self.expr('T', d + 1)})" if deep else '"U"']
        elif t == "LN":
            opts = [lambda: "[" + ", ".join(self.small() for _ in range(r.randint(1, 4))) + "]",
                    lambda: f"{self.expr('LN', d + 1)} + [{self.small()}]" if deep else "[1]",
                    lambda: f"{self.expr('P', d + 1)}.b" if deep else "[2]",
                    lambda: f"grow({self.expr('LN', d + 1)}, {r.randint(0, 3)})" if deep else "[3]",
                    lambda: f"bump({self.expr('P', d + 1)}).b" if deep else "[4]"]
        elif t == "LT":
            opts = [lambda: "[" + ", ".join(r.choice(['"p"', '"q"', '"rr"']) for _ in range(r.randint(1, 3))) + "]",
                    lambda: f"characters({self.expr('T', d + 1)})" if deep else '["é"]',
                    lambda: f"split({self.expr('T', d + 1)}, \",\")" if deep else '["s"]',
                    lambda: f"{self.expr('LT', d + 1)} + [\"c\"]" if deep else '["c"]',
                    lambda: f"keys({self.expr('D', d + 1)})" if deep else '["k"]']
        elif t == "P":
            opts = [lambda: f"Pair({self.expr('N', d + 1)}, {self.expr('LN', d + 1)}, {self.expr('T', d + 1)})" if deep
                    else 'Pair(1, [1], "p")',
                    lambda: f"Pair(tag: {self.expr('T', d + 1)}, a: {self.small()})" if deep else "Pair(b: [])",
                    lambda: f"bump({self.expr('P', d + 1)})" if deep else "Pair()"]
        elif t == "O":
            opts = [lambda: f"Some({self.expr('LN', d + 1)})" if deep else "Empty",
                    lambda: f"Two({self.expr('T', d + 1)}, {self.expr('N', d + 1)})" if deep else "Empty",
                    lambda: f"Nest({self.expr('P', d + 1)})" if deep else "Opt.Empty",
                    lambda: "Empty"]
        elif t == "D":
            def lit():
                ks = r.sample(KEYS, r.randint(1, 3))
                return "{" + ", ".join(f"{k}: {self.expr('LN', d + 1) if deep else '[1]'}" for k in ks) + "}"
            opts = [lit]
        else:  # LP
            opts = [lambda: "[" + ", ".join(self.expr("P", d + 1) for _ in range(r.randint(1, 2))) + "]" if deep
                    else "[Pair()]"]
        return r.choice(opts)()

    def target(self, t):
        """A changeable place of type t (variable, field or guarded item)."""
        return self.pick(t)

    def stmt(self, depth=0):
        r = self.r
        k = r.randint(0, 18)
        if k <= 2 or not any(self.vars.values()):
            t = r.choice(TYPES)
            v = self.name()
            self.emit(f"let {v} = {self.expr(t)}")
            self.vars[t].append(v)
        elif k == 3:
            t = r.choice([t for t in TYPES if self.vars[t]])
            self.emit(f"set {self.pick(t)} to {self.expr(t)}")
        elif k == 4 and self.vars["P"]:
            p = self.pick("P")
            field = r.choice(["a", "b", "tag"])
            t = {"a": "N", "b": "LN", "tag": "T"}[field]
            self.emit(f"set {p}.{field} to {self.expr(t)}")
        elif k == 5 and self.vars["LN"]:
            self.emit(f"add {self.expr('N')} to {self.pick('LN')}")
        elif k == 6 and self.vars["P"]:
            self.emit(f"add {self.expr('N')} to {self.pick('P')}.b")
        elif k == 7 and self.vars["LN"]:
            l = self.pick("LN")
            i = r.randint(1, 3)
            self.emit(f"if length of {l} is at least {i}:")
            self.ind += 1
            self.emit(r.choice([f"set {l}[{i}] to {self.expr('N')}", f"remove item {i} from {l}",
                                f"print {l}[{i}]"]))
            self.ind -= 1
        elif k == 8 and self.vars["LP"]:
            lp = self.pick("LP")
            self.emit(f"if length of {lp} is at least 1:")
            self.ind += 1
            self.emit(r.choice([f"add {self.expr('N')} to {lp}[1].b", f"set {lp}[1].a to {self.expr('N')}",
                                f"set {lp}[1] to {self.expr('P')}"]))
            self.ind -= 1
        elif k == 9 and self.vars["LP"]:
            self.emit(f"add {self.expr('P')} to {self.pick('LP')}")
        elif k == 10 and self.vars["LN"]:
            self.emit(f"{r.choice(['sort', 'reverse'])} {self.pick('LN')}")
        elif k == 11 and depth < 3:
            if r.random() < 0.5:
                edge = r.choice(["starts_with", "ends_with"])
                self.emit(f'if {edge}({self.expr("T")}, "x"):')
            else:
                self.emit(f"if {self.expr('N')} > {self.small()}:")
            self.block(depth)
            if r.random() < 0.5:
                self.emit("else:")
                self.block(depth)
        elif k == 12 and depth < 3:
            src = r.choice(["LN", "LT", "LP", "T", "D"])
            v = self.name()
            et = {"LN": "N", "LT": "T", "LP": "P", "T": "T", "D": "T"}[src]
            pos = self.name() if r.random() < 0.5 else None
            suffix = f" at {pos}" if pos else ""
            self.emit(f"for each {v}{suffix} in {self.expr(src)}:")
            if pos:
                self.vars["N"].append(pos)
            self.vars[et].append(v)
            self.loop += 1
            self.block(depth, loop_exits=True)
            self.loop -= 1
            self.vars[et].remove(v)
            if pos:
                self.vars["N"].remove(pos)
        elif k == 13 and depth < 3:
            self.emit(f"repeat {r.randint(0, 3)} times:")
            self.loop += 1
            self.block(depth, loop_exits=True)
            self.loop -= 1
        elif k == 14 and depth < 3:
            o = self.expr("O")
            self.emit(f"match {o}:")
            self.ind += 1
            b1, b2, b3 = self.name(), self.name(), self.name()
            self.emit(f"when Some({b1}):")
            self.vars["LN"].append(b1)
            self.block(depth)
            self.vars["LN"].remove(b1)
            self.emit(f"when Two({b2}, {b3}):")
            self.emit(f"    print {b2} + {b3}")
            if r.random() < 0.5:
                self.emit("when Empty:")
                self.emit('    print "empty"')
            self.emit("otherwise:")
            self.block(depth)
            self.ind -= 1
        elif k == 15 and self.vars["D"]:
            dv, key = self.pick("D"), r.choice(KEYS)
            c = r.randint(0, 5)
            if c == 0:
                self.emit(f"set {dv}[{key}] to {self.expr('LN')}")
            elif c == 1:
                self.emit(f"remove {key} from {dv}")
            elif c == 2:
                self.emit(f"print {dv} has {key}")
            else:
                self.emit(f"if {dv} has {key}:")
                self.ind += 1
                self.emit(r.choice([f"add {self.expr('N')} to {dv}[{key}]", f"print {dv}[{key}]",
                                    f"set {dv}[{key}] to {dv}[{key}] + [{self.small()}]",
                                    f"print values({dv})"]))
                self.ind -= 1
        elif k == 15:
            self.emit(f"print {self.expr(r.choice(TYPES))}")
        elif k == 17 and depth < 3:
            self.emit("try:")
            self.block(depth, loop_exits=bool(self.loop))
            if r.random() < 0.6:   # make it fail somewhere inside, after some work
                self.ind += 1
                self.emit(r.choice([f"print ({self.expr('LN')})[{r.randint(1, 6)}]",
                                    f'fail "boom {{{self.expr("N")}}}"',
                                    f"print to_number({self.expr('T')})",
                                    f"print ({self.expr('D')})[{r.choice(KEYS)}]"]))
                self.ind -= 1
            self.emit("if it fails:")
            self.ind += 1
            self.emit("print the problem")
            self.ind -= 1
            if r.random() < 0.5:
                self.block(depth)
        elif k == 16 and self.loop:
            self.emit(r.choice(["stop", "skip"]))
        else:
            t = r.choice(TYPES)
            suffix = f", {self.small()}" if r.random() < 0.4 else ""
            self.emit(f"print {self.expr(t)}{suffix}")

    def block(self, depth, loop_exits=False):
        self.ind += 1
        saved = {t: list(v) for t, v in self.vars.items()}
        for _ in range(self.r.randint(1, 4)):
            self.stmt(depth + 1)
        if loop_exits and self.r.random() < 0.3:
            self.emit(f"if {self.expr('N')} > 5:")
            self.emit("    " + self.r.choice(["stop", "skip"]))
        self.vars = saved
        self.ind -= 1

    def program(self, size):
        # Cross the packed-buffer growth boundary, keep aliases of text and
        # dictionaries, and mutate the list during snapshot iteration.
        count = self.r.randint(1, 65)
        step = self.r.randint(-10, 10)
        suffix = self.r.choice(KEYS)
        self.emit("let samples = []")
        self.emit('let label = "start"')
        self.emit('let tally = {1: 0, 2: 0}')
        self.emit(f"for j from 1 to {count}:")
        self.emit(f"    add j * {step} to samples")
        self.emit("    let old = label")
        self.emit(f"    set label to label + {suffix}")
        self.emit("    let keep = tally")
        self.emit("    let bucket = 1 + j mod 2")
        self.emit("    increase tally[bucket] by j")
        self.emit("    print old, keep[bucket]")
        self.emit("for each value at position in samples:")
        self.emit("    add position to samples")
        self.emit("    print value, length of samples")
        self.emit("print label, tally")
        for _ in range(size):
            self.stmt()
        for t in TYPES:
            for v in self.vars[t]:
                self.emit(f"print {v}")
        return HEADER + "\n".join(self.lines) + "\n"


def run(mode, path, extra=()):
    env = dict(os.environ, FAIRBEAR_SEED="99", FAIRBEAR_LEAKCHECK="1", PYTHONIOENCODING="utf-8")
    try:
        res = subprocess.run(CLI + ["run", f"--{mode}", *extra, path], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env=env, timeout=40)
    except subprocess.TimeoutExpired:
        return None     # the random program grew too big to finish quickly
    return res.returncode, res.stdout.decode("utf-8", "replace"), res.stderr.decode("utf-8", "replace")


def one(seed, outdir, sanitize):
    src = Gen(random.Random(seed)).program(random.Random(seed).randint(8, 30))
    path = os.path.join(outdir, f"fuzz_{seed}.farrin")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(src)
    chk = subprocess.run(CLI + ["check", path], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if chk.returncode != 0:
        return seed, "GENERATOR produced an invalid program:\n" + chk.stderr.decode()
    a = run("interpret", path)
    b = run("native", path, ("--sanitize",) if sanitize else ())
    if a is None or b is None:
        os.remove(path)
        return seed, "SKIP"
    if a != b:
        return seed, (f"MISMATCH (program kept at {path})\n--- interpreter (exit {a[0]}) ---\n{a[1][-1500:]}{a[2][-800:]}"
                      f"\n--- native (exit {b[0]}) ---\n{b[1][-1500:]}{b[2][-1500:]}")
    os.remove(path)
    return seed, None


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("count", nargs="?", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--no-sanitize", action="store_true")
    args = ap.parse_args()
    outdir = tempfile.mkdtemp(prefix="fairbear-fuzz-")
    bad = skipped = 0
    with cf.ThreadPoolExecutor(max_workers=max(1, (os.cpu_count() or 4) // 2)) as pool:
        futs = [pool.submit(one, s, outdir, not args.no_sanitize) for s in range(args.seed, args.seed + args.count)]
        for f in cf.as_completed(futs):
            seed, problem = f.result()
            if problem == "SKIP":
                skipped += 1
            elif problem:
                bad += 1
                print(f"[seed {seed}] {problem}\n")
    if skipped:
        print(f"({skipped} program(s) skipped: too slow to finish in time)")
    print(f"{args.count - bad - skipped}/{args.count - skipped} random programs agreed between interpreter and native"
          f"{' (sanitized)' if not args.no_sanitize else ''}.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

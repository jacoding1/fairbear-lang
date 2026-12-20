# Fairbear roadmap: as good as C and Rust, as easy as a first lesson

Fairbear is **beginner-first, but built to grow up**: the same language should carry someone
from their first `print "Hello"` to real apps, tools and games.

"As good as C and Rust" means matching what makes them great, in Fairbear's own way:

| | C gives you | Rust gives you | Fairbear's version |
|---|---|---|---|
| **Speed** | native code | native code | compiles to C; benchmarked against hand-written C |
| **Safety** | — | no crashes, no memory bugs, no null | checked lists and numbers, no null, every mistake explained |
| **Errors you handle** | return codes | `Result` you must check | `try:` … `if it fails:` in plain words |
| **Real programs** | files, args, system | files, args, collections | files, command-line arguments, dictionaries, time |
| **Tools** | compilers | cargo: build, test, fmt, doc | `fairbear run / build / test / fmt / check`, VS Code |
| **Reach** | runs everywhere | runs everywhere | Windows, Linux, macOS, and the browser |

✅ done · 🔨 in progress · 📋 planned

**Next up:** Milestone 5, sprites and sound effects. Contributor status and handoff notes: [HANDOFF.md](HANDOFF.md).

## Native performance (Milestone 3)

Median milliseconds across five runs on Linux x86-64, GCC 13.3.0 `-O2`, Python 3.14.9.
Before = `0d65c06`. Speedup compares the two Fairbear builds, **not** Fairbear against C.

| Workload | Iterations | Before | Now | Speedup | C | Python |
|---|---:|---:|---:|---:|---:|---:|
| Numbers | 20,000,000 | 140.706 | 135.182 | 1.04× | 120.172 | 1076.742 |
| Lists | 2,000,000 | 34.450 | 11.153 | 3.09× | 12.580 | 186.717 |
| Structures | 10,000,000 | 71.058 | 69.040 | 1.03× | 34.655 | 1388.097 |
| Dictionaries | 3,000,000 | 70.494 | 43.064 | 1.64× | 7.373 | 328.168 |
| Text | 50,000 | 852.536 | 4.185 | 203.71× | 1.152 | 35.853 |

Text appends `"Fairbear"` repeatedly and measures the length after removing `a`.
Reusing spare capacity avoids copying the whole prefix on each append. The list case
builds and sums a private list of integers. Lists that escape still use ordinary storage.
Small differences may be noise. The C dictionary uses a fixed table, and the C text
reference counts non-`a` bytes directly. These are workload comparisons, not universal ratios.

Reproduce with `python3 benchmarks/run.py --runs 5 --baseline /path/to/old/checkout`.
The runner excludes compilation, includes process startup, warms up once, rotates run order
and checks each output against C. `--quick` also checks the interpreter on small inputs.
[Raw samples](benchmarks/m3-linux.json) include the exact outputs and environment.

## Milestone 1: Real programs
1. ✅ **Smarter types:** `let names = []` works; the list's type is worked out from how it's used,
   like Rust. One mistake gives one error, never a chain of confusing ones.
2. ✅ **Dictionaries:** look things up by name.
   `let ages = {"Ann": 9, "Bo": 11}`, `ages["Ann"]`, `if ages has "Ann"`, `for each name in ages`.
3. ✅ **Handling problems:** `try:` … `if it fails:` with `the problem` explaining what went wrong,
   and `fail "message"` to report your own. Every runtime error can be caught.
4. ✅ **Files and the system:** `read_file`, `write_file`, `append_to_file`, `file_exists`,
   command-line `arguments`, `exit with code`, the date and time.
5. ✅ **Text toolkit:** `replace`, `find`, `starts_with`, `ends_with`, `piece`, `characters`,
   and optional positions with `for each item at position in items:`.

## Done along the way
- ✅ **Security audit** (December 2026): 11 findings fixed, automated checks in CI, private
  vulnerability reporting. See [SECURITY.md](SECURITY.md).
- ✅ **Reliable CI:** hung tests are killed with everything they started and named in the log;
  every job has a time limit. That found a Windows-only hang in `try` (MinGW GCC 15), now fixed.

## Milestone 2: Tools like Cargo
6. ✅ **[Tests in the language](docs/testing.md):** `test "adding works":` blocks with `expect total is 5`,
   run by `fairbear test`. Failing equality tests show expected and actual values.
7. ✅ **[`fairbear fmt`](docs/formatting.md):** standard layout, with `--check` to preview changes.
8. ✅ **Watch it run:** `fairbear run --steps` shows each line and the variables changing,
   so learners can see what the computer is doing.

## Milestone 3: Fast like C
9. ✅ **Benchmark suite:** numbers, text, lists, structures, dictionaries, vs. C and Python,
   with the results published here.
10. ✅ **Speed work driven by the benchmarks:** plain machine numbers where the type is known,
    fewer reference-count updates, faster text building.

## Milestone 4: Safe like Rust
11. ✅ **Warnings that teach:** `fairbear check --warn` explains unused values,
    unreachable instructions, values that never change, and redundant `otherwise` cases.
    Missing required `match` cases are still errors, even without warnings enabled.
12. ✅ **Constants:** `constant MAX_LIVES = 3` can never change by accident.

## Milestone 5: Anyone can try it
13. ✅ **[Fairbear Playground](playground/README.md):** offline editor, canvas, keyboard,
    mouse, touch, sound, stepping and share links on [GitHub Pages](https://jacoding1.github.io/fairbear-lang/).
14. 📋 **Sprites and sound effects:** `picture("bear.png", x, y)`, `play_sound("jump.wav")`.

## Later (on purpose)
- **Threads and parallel work:** powerful, but the classic source of hard bugs. Fairbear
  will only add them in a form that can't race (message passing, like Rust's channels).
- **Calling C libraries directly:** needs a safe design so it can't break the memory-safety promise.
- **Generic functions** (one function for lists of any type) and **methods** on structures.
- **A package registry.** `use "file"` covers sharing code for now.

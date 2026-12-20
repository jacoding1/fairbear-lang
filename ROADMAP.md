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

**Next up:** #13 browser playground, then #8 step-by-step execution. Contributor status and handoff notes: [HANDOFF.md](HANDOFF.md).

## Where it stands today (measured)

Loop of 30 million steps + `fib(32)` + summing a 2-million-item list:

| | Time | Memory |
|---|---|---|
| Hand-written C (`gcc -O2`) | 0.03 s | 17 MB |
| **Fairbear (native)** | **0.06 s** | 33 MB |
| Python 3 | 1.88 s | 92 MB |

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
8. 📋 **Watch it run:** `fairbear run --steps` shows each line and the variables changing,
   so learners can see what the computer is doing.

## Milestone 3: Fast like C
9. 📋 **Benchmark suite:** numbers, text, lists, structures, dictionaries, vs. C and Python,
   with the results published here.
10. 📋 **Speed work driven by the benchmarks:** plain machine numbers where the type is known,
    fewer reference-count updates, faster text building.

## Milestone 4: Safe like Rust
11. 📋 **Warnings that teach:** unused variables, code that can never run, a `match` that
    forgets a case, `set` on something never changed.
12. 📋 **Constants:** `constant MAX_LIVES = 3` can never change by accident.

## Milestone 5: Anyone can try it
13. 🔨 **[Fairbear Playground](playground/README.md):** offline editor, canvas, keyboard,
    mouse, touch and sound work locally. Hosting and shareable program links remain.
14. 📋 **Sprites and sound effects:** `picture("bear.png", x, y)`, `play_sound("jump.wav")`.

## Later (on purpose)
- **Threads and parallel work:** powerful, but the classic source of hard bugs. Fairbear
  will only add them in a form that can't race (message passing, like Rust's channels).
- **Calling C libraries directly:** needs a safe design so it can't break the memory-safety promise.
- **Generic functions** (one function for lists of any type) and **methods** on structures.
- **A package registry.** `use "file"` covers sharing code for now.

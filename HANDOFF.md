# Fairbear handoff

Read this first when picking the project back up, whether you're a person or an AI assistant.
[ROADMAP.md](ROADMAP.md) has the plan, [LANGUAGE.md](LANGUAGE.md) the language, and
[SECURITY.md](SECURITY.md) the guarantees.

## Where things stand (December 2026)

- **CI:** green on Windows, macOS, Linux, the security job and the VS Code grammar tests (commit `400d253`).

- **Repo:** https://github.com/jacoding1/fairbear-lang (public, branch `main`).
  Latest release: **v2.0.0**, a wheel plus the VS Code `.vsix`. Commits made since then haven't been released.
- **Milestone 1 (Real programs):** 4 of 5 done. Done: smarter types, dictionaries,
  `try`/`if it fails`/`fail`, files and the system. Not done: the text toolkit.
- **Security audit:** done. 11 findings were fixed (see SECURITY.md), and `tests/security_checks.py` runs in CI.
- **Speed:** about 2× hand-written C and about 30× faster than Python on the benchmark in ROADMAP.md.

## The one rule

**Both backends must behave identically.** The interpreter (`fairbear/interpreter.py`) and the
native C backend (`fairbear/codegen_c.py` + `fairbear/runtime/*.h`) must give byte-identical
output, errors and pictures. Every test runs in both.

## Verify before every commit

```bash
python3 tests/run_tests.py --asan      # all program + error tests, both backends, ASan/UBSan, leak count
python3 tests/fuzz.py 60               # random programs: interpreter vs sanitized native
python3 tests/security_checks.py       # strict warnings, gcc -fanalyzer, hostile source, UTF-8, bandit
cd editors/vscode && npm test          # grammar tests (integration: DISPLAY=:1 node test/run-integration.js)
```

Windows matters most. Without a Windows machine, cross-compile with zig
(`python -m ziglang cc -target x86_64-windows-gnu ...`) and run the result under Wine.
CI also runs the suite on Windows, macOS and Linux.

## Adding a feature (checklist)

1. `lexer.py` / `parser.py` / `nodes.py`: the syntax, with a friendly error for the
   C/Python/JS version a beginner might try.
2. `checker.py`: types and the explanations of mistakes (`FBxxx` codes). Built-ins live in the
   tables `GFX_BUILTINS` and `SYS_BUILTINS`.
3. `interpreter.py` **and** `codegen_c.py` + runtime: implement both.
4. Tests: `tests/run/<name>.farrin` + `.out` (optional `.in`, `.args`, `.screen`, `.input`) and
   `tests/errors/` for new error messages. Add to `tests/fuzz.py` if it fits.
5. Docs: LANGUAGE.md section (its code blocks are run by the tests), ROADMAP.md tick,
   VS Code grammar/hover/snippets in `editors/vscode/`.

## Pitfalls already hit (don't repeat)

- **`try` uses `setjmp`/`longjmp` in C.** Locals changed inside a `try` and read after it must
  be `volatile` (loop counters already are). Newer GCC also warns on harmless inlined
  temporaries, so `-Wclobbered` is non-fatal in the strict check.
- **Always use `FB_SETJMP`, never plain `setjmp`.** On MinGW, `setjmp` asks Windows to do an SEH
  unwind, and with GCC 15 at `-O2` that unwind looped forever. Wine and zig didn't show the
  problem, only real Windows CI did. `FB_SETJMP` passes `NULL` to turn the unwind off.
- **Wine is not real Windows.** For Windows-only failures, push a throwaway branch with a
  small `windows-latest` workflow that builds the C directly and prints unbuffered output.
  Delete the branch afterwards.
- **Hung tests:** the runner starts each program in its own process group and kills the whole
  tree on timeout (`FAIRBEAR_TEST_TIMEOUT`, default 120 s). Killing only the parent left the
  compiled program holding the pipes open, which stalled Windows CI for good. CI jobs have
  `timeout-minutes` as a backstop.
- **Status notes go to a terminal only:** the "first build is slow" note prints only when
  stderr is a TTY. Otherwise it leaks into captured output and breaks tests on Windows.
- **`{` `}` are dictionaries and text slots.** The lexer counts brace depth inside `"{...}"`.
- **Text is always valid UTF-8:** the C cleaner matches Python's `errors="replace"`
  byte for byte. Keep it that way for any new input source.
- **Release artifacts** (`.whl`, `.vsix`) stay out of git; they go to GitHub Releases.
- **Test environment variables:** `FAIRBEAR_SEED`, `FAIRBEAR_NOW`, `FAIRBEAR_HEADLESS`, `FAIRBEAR_FRAMES`,
  `FAIRBEAR_INPUT`, `FAIRBEAR_SCREENSHOT`, `FAIRBEAR_LEAKCHECK`, `FAIRBEAR_CC`.

## Next steps (in order)

1. **Text toolkit** (ROADMAP #5): `replace`, `find`, `starts_with`, `ends_with`, a piece of a
   text, characters, and the position in a `for each` loop. Add them as table entries like `SYS_BUILTINS`.
2. **Small polish found while writing examples:** `print a, b`; named structure values
   `Pet(name: "Rex")`.
3. **`fairbear test`** with `test "...":` / `expect` blocks (ROADMAP #6), then `fairbear fmt` (#7).
4. **Release v2.1.0:** new wheel + VS Code extension with try, dictionaries, files and the
   text toolkit, with release notes aimed at beginners.
5. **Playground** (ROADMAP #13): the interpreter in the browser via Pyodide, graphics on a canvas.
6. **Real-beginner testing:** watch a kid use it; every confusing moment becomes a better
   error message.

## Open questions for the owner

- Dedication: would you like the README to honor your daughter by name (or an initial),
  and if so, how should it read?
- When to cut v2.1.0: after the text toolkit, or right now with try, dictionaries and files?

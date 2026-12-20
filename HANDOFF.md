# Fairbear handoff

Read this first when picking the project back up, whether you're a person or an AI assistant.
[ROADMAP.md](ROADMAP.md) has the plan, [LANGUAGE.md](LANGUAGE.md) the language, and
[SECURITY.md](SECURITY.md) the guarantees.

## Where things stand (December 2026)

- **CI:** green on Windows, macOS, Linux, the security job and the VS Code grammar tests (commit `400d253`).

- **Repo:** https://github.com/jacoding1/fairbear-lang (public, branch `main`).
  **v2.1.0** adds named fields, comma-separated printing, `fairbear test` and `fairbear fmt`.
  See [release notes](docs/release-2.1.0.md) and `examples/16_pet_tests.farrin`.
- **Milestone 1 (Real programs):** complete. Smarter types, dictionaries,
  `try`/`if it fails`/`fail`, files and the system, and the text toolkit.
  See `examples/15_shopping_list.farrin` for `replace` and `for each item at position in items:`.
- **Security audit:** done. 11 findings were fixed (see SECURITY.md), and `tests/security_checks.py` runs in CI.
- **Milestone 3:** native scalar locals, packed private Number lists, direct primitive stores,
  single-lookup dictionary increments and capacity-aware text append. See ROADMAP.md for results.
- **Milestone 4:** constants and optional `check --warn` suggestions (VS Code: `fairbear.warnings`).
  Local 2.2.0rc1 build under `build/m4/`, extension 0.5.0 under `editors/vscode/`.
  Run `python3 tests/warning_checks.py` and the installed CLI smoke test before shipping.

## The one rule

**Both backends must behave identically.** The interpreter (`fairbear/interpreter.py`) and the
native C backend (`fairbear/codegen_c.py` + `fairbear/runtime/*.h`) must give byte-identical
output, errors and pictures. Every test runs in both.

## Verify before every commit

```bash
python3 tests/run_tests.py --asan      # all program + error tests, both backends, ASan/UBSan, leak count
python3 tests/native_speed_checks.py   # generated C fast paths and fallback
python3 benchmarks/run.py --quick      # check all five workloads against C and Python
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

1. **Playground** (#13) is on the `gh-pages` branch. Build with `python3 playground/build.py`;
   see `playground/README.md` for verification. Publish only the generated page and .nojekyll.
2. **Step-by-step execution** (#8) works in the playground and source CLI, not the v2.1.0 wheel.
   The local 2.2.0rc1 wheel includes stepping; it has not been published.
3. **Next language feature:** sprites and sound effects (#14). Keep browser assets local.
4. **Real-beginner testing:** watch a kid use it; every confusing moment becomes a better
   error message.

## Open questions for the owner

- Dedication: would you like the README to honor your daughter by name (or an initial),
  and if so, how should it read?

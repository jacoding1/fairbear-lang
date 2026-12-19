# Fairbear Design Principles

## 1. Accessibility first
Plain-English syntax for people who find math-heavy, symbol-heavy languages
hard, and especially for people who have struggled to move forward with
programming before. Every feature has to be approachable on day one. When
there's a choice, Fairbear takes the one a beginner would guess.
- ✅ Words or symbols, your choice: `plus` or `+`, `is less than` or `<`.
- ✅ Counting starts at 1. `else if`, `for each`, `repeat 3 times`, `stop`, `skip`.
- ✅ No setup to start: the built-in interpreter needs only Python.

## 2. Mistakes are lessons, not walls
- ✅ Every error says *where* (with a caret under the exact spot), *what* went
  wrong in plain English, and a *hint* for what to try next.
- ✅ Many problems are reported at once, ordered by line.
- ✅ Habits from other languages are recognized and translated (`def`, `elif`,
  `String`, `=` in a condition, `break`, semicolons, curly quotes).
- ✅ Runtime problems give a friendly `Oops! Line N: ...`, never a crash.
- ✅ Expert mode (`--expert`) adds stable error codes.

## 3. Safe by design
- ✅ No crashes, no memory corruption, no leaks: reference counting plus
  copy-on-write, with bounds and overflow checks. This is verified by
  sanitizers and differential fuzzing.
- ✅ Copies are copies (value semantics). Nothing changes behind your back.
- ✅ Types are checked before the program runs. Fairbear only converts values
  automatically when no information is lost (Number → Decimal, anything → Text
  inside text).

## 4. Fast like C
- ✅ Programs compile to one standalone C11 file and a native executable.
- ✅ The interpreter and native backend are tested to behave identically.

## 5. One toolchain
- ✅ `fairbear run | build | check | c | new | doctor | test`
- 📋 `fairbear fmt`: one true formatter
- ✅ VS Code extension: colors, errors as you type, Run button, hover help, snippets
- ✅ `fairbear check --json [--stdin]` for any editor to build on
- 📋 Hover for the types of your own variables, go-to-definition

## 6. Programs grow up
- ✅ Modules: `use "shapes.farrin"` splits programs across files, and errors name the file.

- ✅ Graphics, keyboard, mouse and sound with a plain game loop (`next_frame()`), no callbacks to learn.
  Pictures are identical in both backends and on Windows; tests check them pixel for pixel.

## Planned (not built yet)
- 📋 Effects as documentation: functions marked `pure` / `reads` / `changes`.
- 📋 Feature libraries: words like `draw` or `route` only exist after
  `use feature ...`, keeping the core small.
- 📋 Pictures from image files (sprites), sound effects from .wav files, a macOS window.
- 📋 A "Fairbear Playground" in the browser.
- 📋 Every removed feature ships with an automatic fixer (codemod).

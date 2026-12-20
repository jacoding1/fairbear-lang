# Fairbear 🐻

[![tests](https://github.com/jacoding1/fairbear-lang/actions/workflows/ci.yml/badge.svg)](https://github.com/jacoding1/fairbear-lang/actions/workflows/ci.yml)

**Readable like English. Fast like C. Kind when you make a mistake.**

**In the 2.2 release candidate:** protect a value with `constant`, try
`fairbear check --warn my_file.farrin` for learning hints, or follow a program
with `fairbear run --steps my_file.farrin`. See [the trail mix example](examples/17_trail_mix.farrin)
and [native performance measurements](ROADMAP.md#native-performance-milestone-3).

Fairbear is a programming language for people who want to make things without
fighting the computer: beginners, kids, and anyone who has tried to learn to
code before and hit a wall. It reads almost like plain English, it explains
every mistake in plain English, and it turns your program into a real, fast,
stand-alone app.

```fairbear
let name = ask "What is your name?"
print "Hello, {name}!"

let secret = random number from 1 to 10
repeat forever:
    let guess = ask number "Guess my number:"
    if guess is secret:
        print "You got it!"
        stop
    else if guess is less than secret:
        print "Higher!"
    else:
        print "Lower!"
```

## [Open the Fairbear Playground](https://jacoding1.github.io/fairbear-lang/)

Choose **Count with me** and press **Step** to see the next instruction and its variables.
**Next** executes the instruction; **Continue** runs the rest. **Share** makes a link
containing your code, not your answers. Never put secrets in a shared program.

## Try the new tools

[Meet Milo](examples/16_pet_tests.farrin) and check what happens on a birthday:

```sh
fairbear run examples/16_pet_tests.farrin
fairbear test examples/16_pet_tests.farrin
fairbear fmt --check examples/16_pet_tests.farrin
```

The first command runs the story. The second runs its tests instead. The third
checks the layout without changing the file. Leave off `--check` to format it.

## Why Fairbear?

|                         | Fairbear | Python | C |
|-------------------------|:-:|:-:|:-:|
| Reads like English      | ✅ | some | ❌ |
| No setup to start       | ✅ | ✅ | ❌ |
| Mistakes found **before** the program runs | ✅ | ❌ | some |
| Error messages that teach | ✅ | some | ❌ |
| Builds a stand-alone app | ✅ | ❌ | ✅ |
| Native speed            | ✅ | ❌ | ✅ |
| Can't crash or corrupt memory | ✅ | ✅ | ❌ |
| Graphics, keyboard, mouse and sound built in | ✅ | add-on | add-on |

- **Counting starts at 1.** The first item in a list is `my_list[1]`, like people count.
- **Copies are copies.** `let b = a` gives `b` its own list. Changing `b` never secretly changes `a`.
- **Numbers don't wrap around.** If a whole number gets too big, Fairbear stops and tells you, instead of quietly giving you a wrong answer.
- **No crashes.** A program never hits a segfault, reads junk memory or leaks memory. If something goes wrong while it runs, you get a message like this:

  ```
  Oops! Line 3: You asked for item 5, but the list only has 3 items.
  ```

- **Mistakes are caught early, with a hint:**

  ```
  Problem in game.farrin, line 2:

     2 | print scroe
               ^^^^^
  Undefined variable 'scroe'.
  Hint: Did you mean 'score'?
  ```

  It even recognizes habits from other languages (`def`, `elif`, `for x in`,
  `=` in a condition, `String`, semicolons, curly quotes pasted from Word) and
  shows the Fairbear way.

## Getting started

You need **Python 3.8+**. Nothing else is needed to run programs.

```bash
git clone https://github.com/jacoding1/fairbear-lang.git
cd fairbear-lang
```

```bash
python fairbear.py run examples/01_hello.farrin     # any computer
fairbear run examples/01_hello.farrin                # Windows (fairbear.bat), or after installing
```

Install it as a command:

```bash
python -m pip install .            # gives you the `fairbear` command
python -m pip install ".[native]"  # also installs a C compiler (zig), so you can build apps anywhere
```

| Command | What it does |
|---|---|
| `fairbear run game.farrin` | run a program (`fairbear game.farrin` works too) |
| `fairbear check game.farrin` | look for mistakes without running |
| `fairbear build game.farrin` | make a stand-alone app (`game.exe` on Windows) |
| `fairbear new my_game` | start a new project folder |
| `fairbear doctor` | show what Fairbear found on this computer |
| `fairbear c game.farrin` | show the C code Fairbear writes |
| `fairbear run --steps my.farrin` | source checkout: Enter steps, c continues, q stops; noninteractive traces go to stderr |
| `fairbear test my.farrin` | run [tests](docs/testing.md) written with `test` and `expect` |
| `fairbear fmt my.farrin` | [format](docs/formatting.md) a file; add `--check` to leave it unchanged |
| `fairbear self-test` | run the compiler's own suite from a source checkout |

If a C compiler is available (gcc, clang, Visual Studio, or zig), `run`
compiles your program to native code and caches it. Otherwise it uses the
built-in interpreter. Both always give exactly the same results.

## Editor support (VS Code)

Download `fairbear-0.4.0.vsix` from the [latest release](https://github.com/jacoding1/fairbear-lang/releases/latest)
and install it from the Extensions panel (`...` > *Install from VSIX*), or run
`code --install-extension fairbear-0.4.0.vsix`. (To build it yourself: `cd editors/vscode && npm run package`.) You get:

- syntax colors (including code inside `{braces}` in text) and smart indentation after `:`
- **friendly errors as you type**: the same messages and hints, underlined in your code
- a **▶ Run** button (or **F5**), hover help for built-ins, and snippets (`if`, `for`, `function`... then Tab)

If Fairbear isn't installed with pip, set *Fairbear: Path* in Settings to your `fairbear.py`.

## Learn it

- **[LANGUAGE.md](LANGUAGE.md)** is the whole language on one page, with examples.
- **[ROADMAP.md](ROADMAP.md)** shows what's built and what's next.
- **[HANDOFF.md](HANDOFF.md)** is for contributors: current status, how to verify, pitfalls, next steps.
- **[SECURITY.md](SECURITY.md)** explains what Fairbear guarantees, how it's checked, and the latest security audit.
- **[examples/](examples/)** has fourteen small programs: "Hello", a text adventure, a quiz split
  across two files, a catch-the-stars game, a paint program and a piano.

## How it works

```
your .farrin file
   → lexer        (fairbear/lexer.py)       words, numbers, text, indentation
   → parser       (fairbear/parser.py)      a syntax tree, plus "did you mean" for other languages
   → checker      (fairbear/checker.py)     types, names, every mistake explained
   → interpreter  (fairbear/interpreter.py) run right away, zero setup
   → C generator  (fairbear/codegen_c.py)   one standalone C11 file
        + runtime (fairbear/runtime/fairbear_runtime.h)  reference counting, copy-on-write,
                                                          bounds and overflow checks
```

Memory safety comes from the design, not from luck. Values can never refer to
themselves, so reference counting frees everything without a garbage
collector. Copy-on-write makes "copies are copies" cheap. Every list access is
bounds-checked, and whole-number math is overflow-checked.

## Testing

```bash
python tests/run_tests.py           # every program runs in BOTH backends
python tests/run_tests.py --asan    # also under AddressSanitizer + UBSan (Linux/macOS)
python tests/fuzz.py 200            # random programs: interpreter vs sanitized native
python tests/security_checks.py     # strict warnings, static analyzer, hostile input
```

Every native test run also counts live heap objects and fails on any leak. CI
(`.github/workflows/ci.yml`) runs the suite on Windows, macOS and Linux.

## Security

Programs compiled by Fairbear can't corrupt memory, and the compiler never runs code it
reads. Report security problems privately via the **Security** tab. See [SECURITY.md](SECURITY.md).

## History

Fairbear began as an experiment that translated English-like code to C with
text rewriting. Version 2 is a full rebuild with a real parser, type checker
and memory-safe runtime. The original compiler, tests and docs are kept in
[`legacy/`](legacy/). Programs written for the old version still run, except
for `label` / `go to`, which were replaced by loops.

## License

MIT. See [LICENSE](LICENSE).

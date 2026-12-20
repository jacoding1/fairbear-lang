# Security

## Playground security review

- The published app is static. Shared source is a URL fragment, readable by anyone with the link and potentially retained in history. The Input field is not shared. Opening a link never executes a program. Review it before choosing Run or Step.
- Worker input is data, not Python or HTML. The browser uses a fresh worker per run; no file built-ins or `use`. The page uses a hash for its script, WebAssembly compilation permission, no script network connections, no referrer and no external scripts. The build checks downloaded archives and licenses against pinned hashes.
- Watchdog: 30 seconds between frames or steps, suspended while waiting at a breakpoint. Output, input, share length, voice count and variable previews are bounded. There is **no hard memory quota**: a program can still exhaust browser memory. Use Stop for unexpected behavior. Browser protections do not apply to native or CLI programs; tracing can expose values in logs.
- Regression checks: `node playground/security.cjs` (offline Chromium, sharing and isolation), `python3 tests/steps_checks.py` (CLI output and control characters), and the compiler checks below. These are targeted checks, not a comprehensive audit of Pyodide, Python or browser engines.

## Reporting a problem

Please report security problems **privately** through GitHub: open the repository's
**Security** tab and choose **Report a vulnerability**. You'll get a reply as soon as
possible. Please don't open a public issue for security problems.

## What Fairbear promises

**Programs can't corrupt memory.** A program compiled by Fairbear can't crash or corrupt
memory, whatever it does and whatever input it gets:

- Every list, text and dictionary access is checked. Whole-number math is checked for
  overflow. Mistakes become friendly messages, never undefined behaviour.
- Memory is managed by reference counting. Values can't refer to themselves, so nothing
  leaks. That includes work abandoned by a failure inside `try:`.
- Every Text is valid UTF-8. Broken bytes from typed input or command-line arguments
  become `�` (U+FFFD), exactly as Python does it, in both engines.
- The interpreter and native programs give identical results, including error messages.

**The compiler never runs code it reads.** Compiling or checking a program never executes
anything from that program. Hostile source code, file names or deeply nested programs get
a friendly error, never a crash or injected code.

## What Fairbear does *not* promise

- **Programs aren't sandboxed.** Like Python, a Fairbear program can read, write and
  replace any file your user account can (`read_file`, `write_file`). Only run programs you
  trust, the same as any other software. The planned browser playground will run programs
  with no access to your files.
- **Programs can use all your memory or loop forever.** That's ordinary programming, not
  an attack. Ctrl+C stops them.
- **Trusted settings.** The `FAIRBEAR_CC` environment variable and the VS Code "Fairbear:
  Path" setting choose which program is run as the compiler or as Fairbear. Only you should
  set them. VS Code's Restricted Mode keeps a downloaded folder from changing them.
- **`legacy/`** holds the original Fairbear compiler, kept for history. It isn't maintained,
  isn't installed, and has known memory-safety bugs. Don't use it.

## How this is checked, on every change

| Check | What it catches |
|---|---|
| Test suite under **AddressSanitizer + UndefinedBehaviorSanitizer** | out-of-bounds access, use-after-free, overflow, undefined behaviour |
| Leak counter in every test run | a value that is never freed |
| **Differential fuzzer** (random programs, interpreter vs. sanitized native) | any difference between the two engines, crashes |
| GCC static analyzer (`-fanalyzer`) on generated programs | memory and resource bugs found without running |
| Strict warnings (`-Wall -Wextra -Wformat=2`) on generated programs | format-string misuse, setjmp clobbering |
| **Bandit** on the compiler | risky Python patterns |
| VS Code integration test with a hostile file name | shell injection through the Run button |

## Security audit: December 2026 (Fairbear 2.0)

**Scope.** The compiler and CLI, the C runtime and generated programs, the interpreter,
the VS Code extension, the build cache and CI.

**Method.** Manual review against a threat model, plus each tool above. Every fix has a
regression test.

**Threat model.** An attacker who can choose:
1. the source code or file name given to the compiler (for example a downloaded project
   opened in VS Code);
2. the input to a compiled program (typed text, arguments, files it reads);
3. files in a shared build cache.

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | **VS Code Run button: shell command injection on Windows.** Run typed the file path into a PowerShell terminal inside double quotes, where `$(...)` still runs, so a file named `$(calc).farrin` would run `calc`. Run now starts Fairbear directly as the terminal's process, so no shell ever reads the name. | High | ✅ Fixed, integration test |
| 2 | **Build cache trusted without checks.** Cached programs are run without rebuilding, but the cache folder was group-writable (`775`) and was trusted even if someone else owned it. A program was also built in place, so two runs at once could see a half-written file. The folder is now `700` and must be owned by you, and programs are built under a private name and moved into place in one step. | Medium | ✅ Fixed |
| 3 | **Broken UTF-8 input crashed the interpreter** (Python traceback) while native programs kept the broken bytes, so the two engines disagreed. Both now turn broken bytes into U+FFFD by Python's exact rule. The C version was checked against Python on 200,000 random byte strings with no differences. | Medium | ✅ Fixed, test |
| 4 | **Hostile source crashed the compiler**: thousands of nested brackets, `not`s or a 20,000-term sum hit Python's recursion limit. Compiling now runs on a big-stack thread; anything beyond reason gets a friendly "nested too deeply" message. | Medium (denial of service) | ✅ Fixed |
| 5 | **Ctrl+C couldn't stop an interpreted program** (it hung). It now stops cleanly with exit code 130, also for native programs. | Medium (usability/DoS) | ✅ Fixed |
| 6 | Broken UTF-8 in a **command-line argument** crashed the interpreter. | Low | ✅ Fixed, test |
| 7 | A **zero byte in a file name** crashed the interpreter, and cut C error messages short. Such names are now "couldn't find the file" problems in both engines, and quoted text shows the byte as `\0`. | Low | ✅ Fixed, test |
| 8 | The source **file name** was pasted into a C comment unescaped. Not exploitable (`/` can't appear in a file name, so `*/` can't either), but now escaped anyway. | Info | ✅ Hardened |
| 9 | Loop counters in functions with `try` might be cached in registers across `longjmp` (GCC `-Wclobbered`). Analysis showed they're never changed between the jump points, so results were correct; they're now `volatile` anyway. | Info | ✅ Hardened |
| 10 | Turning on colours on Windows started a shell (`os.system("")`). Replaced by a direct Windows API call. | Info | ✅ Fixed |
| 11 | CI jobs had default (write) permissions. Now read-only. | Low | ✅ Fixed |

**Found clean:**
- **Generated C.** All program text reaches C through one escaping function (it also
  handles `?` trigraphs), and names are mangled to letters, digits and `_`.
- **The C runtime.** No user text is ever used as a format string. Every allocation size
  is checked, and running out of memory is a clean message.
- **The C compiler** is started without a shell.
- **The static analyzer** reported nothing on generated programs. It was confirmed to
  catch a deliberately planted use-after-free.
- **Bandit** found no medium or high issues.

**Recommended next steps:**
- Pin GitHub Actions to commit hashes.
- Sign release files.
- Fuzz the compiler front end with random *invalid* source too, not only valid programs.

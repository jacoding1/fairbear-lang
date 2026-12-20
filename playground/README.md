# Local Fairbear playground

Run `python build.py` here, then open `index.html` directly and click **Run**. Rebuild after interpreter changes. First build downloads the checksum-pinned Pyodide 0.27.7 npm archive and Pyodide/CPython licenses; later builds reuse the local cache. No npm scripts or Fairbear programs run during assembly. Generated HTML, downloads and screenshots are ignored; keep this directory local until release.

`node test.cjs` requires Playwright and its Chromium installed separately. It opens the actual file in an offline browser context, checks sample outputs, canvas pixels, diagnostics, file restrictions, stopping an endless loop and restarting, and saves desktop/mobile previews.

Each Run starts a fresh blob worker with Python 3.12.7 and the checkout's parser, checker, interpreter and RGB renderer. The loader's fetch requests resolve from embedded bytes, not a server. Editor text is passed as a string. Stop terminates the worker. No saved edits: changing samples or reloading replaces the editor.

- One main file, no `use`, file built-ins, command-line arguments or test runner. Supply `ask` answers before running, one per line.
- Headless graphics: final picture plus sampled `next_frame()` updates (at most 20 per second, fewer for large images); no frame pacing, `wait` delays, sound, live keys or mouse.
- 30 seconds including startup; console writes capped at 2,000 or 65,536 characters. Worker isolation is not a hard memory quota; very large programs can still exhaust browser memory. Verified offline with Chromium. In Hermes desktop the file preview blocked the worker; serve the generated HTML on loopback instead. The Run button and canvas were verified in the loopback preview.

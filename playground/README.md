# [Fairbear Playground](https://jacoding1.github.io/fairbear-lang/)

Choose Count with me and press Step. Before each statement, the console shows the next line and a bounded preview of the current frame. Next advances, Continue resumes, Stop discards the worker. CLI equivalent from source: `python3 fairbear.py run --steps your.farrin`. Traces can contain sensitive values.

Share puts up to 16,000 URL-encoded characters of source in the address fragment. Copy only after checking for private data. Nothing runs when another person opens it. Save edits elsewhere before changing examples or reloading.

Run `python build.py` (Python 3.9+) here, then open `index.html` directly and click **Run**. Rebuild after interpreter changes. First build downloads the checksum-pinned Pyodide 0.27.7 npm archive and Pyodide/CPython licenses; later builds reuse the local cache. No npm scripts or Fairbear programs run during assembly. Generated HTML, downloads and screenshots are ignored; publish only index.html and .nojekyll on the gh-pages branch.

`node test.cjs`, `node live.cjs` and `node security.cjs` require Playwright and its Chromium installed separately. It opens the actual file in an offline browser context, checks sample outputs, canvas pixels, diagnostics, file restrictions, stopping an endless loop and restarting, and saves desktop/mobile previews.

Try **Bear Piano** with A S D F G H J K or tap the keys. In **Bear Paint**, pick a color and drag to draw; C clears. In **Catch the Stars**, use arrows and Space or the matching touch controls. Click the canvas to return keyboard focus after editing. Sound can be muted while running. `live.cjs` checks canvas colors, Web Audio oscillator pitches, touch input, winning a point, losing, restarting and nested waits.

Each Run starts a fresh blob worker with Python 3.12.7 and the checkout's parser, checker, interpreter and RGB renderer. The loader's fetch requests resolve from embedded bytes, not a server. Editor text is passed as a string. Stop terminates the worker. No saved edits: changing samples or reloading replaces the editor.

- One main file, no `use`, file built-ins, command-line arguments or test runner. Supply `ask` answers before running, one per line.
- The browser build uses `cooperative.py` to make interpreter dispatch awaitable at build time. `next_frame()` renders and waits for a fresh input snapshot from the browser, including quick taps. `wait` pauses execution. Web Audio is limited to eight voices, ten seconds per note and 48 new tones per second.
- A 30-second watchdog resets at each frame; console writes capped at 2,000 or 65,536 characters. Worker isolation is not a hard memory quota; very large programs can still exhaust browser memory. Verified offline with Chromium. In Hermes desktop the file preview blocked the worker; serve the generated HTML on loopback instead. The Run button and canvas were verified in the loopback preview.
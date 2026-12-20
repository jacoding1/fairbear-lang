# Fairbear for VS Code

- **Learning hints**: with Fairbear 2.2, turn on `fairbear.warnings` for optional suggestions. Try the `constant` snippet for values that should not change.
- **Colors** for Fairbear code (`.farrin` files), including code inside `{braces}` in text.
- **Friendly errors as you type**: the same messages and hints as `fairbear check`, underlined in your code.
- **▶ Run** button in the top-right corner (or press **F5**).
- **Hover** over a built-in word like `decimals` or `ask` to see what it does.
- **Snippets**: type `if`, `for`, `foreach`, `repeat`, `function`, `structure`, `match`... then Tab.
- Smart indentation after lines ending in `:`.

## Setup

The extension uses your Fairbear installation:

- If you ran `pip install .` in the Fairbear folder, it just works.
- Otherwise set **Fairbear: Path** (File > Preferences > Settings, search "fairbear")
  to the full path of `fairbear.py`.

## Install from this folder

```
npm run package
code --install-extension fairbear-0.4.0.vsix
```

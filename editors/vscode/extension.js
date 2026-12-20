// Fairbear for VS Code: friendly errors as you type, a Run button, hover help.
// Plain JavaScript, no dependencies: it asks the Fairbear compiler itself
// (`fairbear check --json --stdin`) so the editor always agrees with `fairbear run`.
"use strict";

const vscode = require("vscode");
const cp = require("child_process");
const path = require("path");

const isWindows = process.platform === "win32";
let diagnostics;
let output;
let warnedMissing = false;
const timers = new Map();          // document uri -> pending check timer
const reported = new Map();        // document uri -> Set of file uris it put problems on
const running = new Map();         // document uri -> child process of the latest check

const BUILTIN_HELP = {
  constant: "**constant** MAX = 3 — give a value a name that cannot be changed. Use `let` for a changeable copy.",
  test: '**test** "name": — run these checks with `fairbear test`.',
  expect: "**expect** — check a condition, like `expect total is 5`.",
  print: "**print** value — separate values with commas to show them with spaces.\n\n`print without newline` keeps the cursor on the same line.",
  ask: "**ask** \"question\" — wait for the user to type something; gives Text.\n\n`ask number \"...\"` gives a whole Number, `ask decimal \"...\"` a Decimal.",
  round: "**round(x)** — the nearest whole Number (halves round away from zero).",
  floor: "**floor(x)** — round a Decimal down to a whole Number.",
  ceiling: "**ceiling(x)** — round a Decimal up to a whole Number.",
  abs: "**abs(x)** — the number without its minus sign.",
  sqrt: "**sqrt(x)** — the square root, as a Decimal.",
  min: "**min(a, b)** — the smaller number.",
  max: "**max(a, b)** — the bigger number.",
  power: "**power(base, exponent)** — base multiplied by itself `exponent` times.",
  to_number: "**to_number(text)** — turn text like \"42\" into the Number 42.",
  to_decimal: "**to_decimal(x)** — turn text or a Number into a Decimal.",
  to_text: "**to_text(x)** — turn any value into Text.",
  uppercase: "**uppercase(text)** — MAKE EVERY LETTER A CAPITAL.",
  lowercase: "**lowercase(text)** — make every letter small.",
  trim: "**trim(text)** — remove spaces from both ends.",
  find: "**find(text, part)** — first matching position, starting at 1. Gives 0 if missing.",
  replace: "**replace(text, old, new)** — change every non-overlapping match. The old text must not be empty.",
  starts_with: "**starts_with(text, part)** — does the text begin with this part?",
  ends_with: "**ends_with(text, part)** — does the text end with this part?",
  piece: "**piece(text, start, count)** — take up to `count` characters. Positions start at 1.",
  characters: "**characters(text)** — a list of individual Unicode characters.",
  split: "**split(text, separator)** — cut text into a list: `split(\"a,b\", \",\")` is `[\"a\", \"b\"]`.",
  join: "**join(list, separator)** — glue a list of Text together.",
  decimals: "**decimals(x, places)** — show a number with exactly that many decimal places: `decimals(3.5, 2)` is `\"3.50\"`.",
  length: "**length of** list-or-text — how many items (or letters).",
  random: "**random number from** low **to** high — a random whole Number, both ends included.",
  add: "**add** value **to** list — put a value at the end of a list.",
  remove: "**remove item** N **from** list — take out item N.\n\n**remove** value **from** list — take out the first matching value.",
  increase: "**increase** variable **by** amount — add to a number (by 1 if no amount).",
  decrease: "**decrease** variable **by** amount — subtract from a number (by 1 if no amount).",
  sort: "**sort** list — put a list of Numbers, Decimals or Text in order.",
  reverse: "**reverse** list — flip a list back to front.",
  repeat: "**repeat** N **times:** — run the indented lines N times.\n\n**repeat forever:** — until `stop`.",
  stop: "**stop** — leave the loop you are in.",
  skip: "**skip** — jump to the next round of the loop.",
  match: "**match** value**:** then **when** ...**:** cases — choose what to do for each possibility.",
  use: "**use** \"file\" — borrow the functions, structures and enums from another file.",
  try: "**try:** … **if it fails:** — run the risky part; if anything in it fails, run the `if it fails:` part instead. `the problem` says what went wrong.",
  fail: "**fail \"message\"** — report a problem yourself. A `try:` can catch it; otherwise the program stops with your message.",
  problem: "**the problem** — inside `if it fails:`, a Text saying what went wrong.",
  has: "**has** — `ages has \"Ann\"` is true when the dictionary has that key.",
  keys: "**keys(dictionary)** — a list of its keys, in the order they were added.",
  values: "**values(dictionary)** — a list of its values, in the order they were added.",
  dictionary: "**dictionary of Text to Number** — values looked up by a key: `{\"Ann\": 9}`, `ages[\"Ann\"]`.",
  window: "**window(width, height, title)** — open a window that size (optional: drawing opens an 800 × 600 one).",
  background: "**background(color)** — fill the whole window with one color.",
  circle: "**circle(x, y, radius, color)** — a filled circle centered on x, y.",
  rectangle: "**rectangle(x, y, width, height, color)** — a filled rectangle; x, y is its top-left corner.",
  line: "**line(x1, y1, x2, y2, color)** — a thin line.",
  triangle: "**triangle(x1, y1, x2, y2, x3, y3, color)** — a filled triangle.",
  write: "**write(text, x, y, size, color)** — text in the window.",
  next_frame: "**next_frame()** — show what you drew, then wait for the next frame (60 per second).",
  key_down: "**key_down(\"left\")** — true while the key is held.",
  key_pressed: "**key_pressed(\"space\")** — true only in the frame the key went down.",
  mouse_x: "**mouse_x()** — how far the mouse is from the left edge.",
  mouse_y: "**mouse_y()** — how far the mouse is from the top edge.",
  mouse_down: "**mouse_down()** — true while the mouse button is held.",
  mouse_clicked: "**mouse_clicked()** — true only in the frame the button went down.",
  beep: "**beep(frequency, seconds)** — play a tone, like `beep(440, 0.5)`.",
  play_note: "**play_note(\"C4\", seconds)** — play a note: \"C4\" is middle C; also \"F#3\", \"Bb5\".",
  wait: "**wait(seconds)** — pause the program.",
  rgb: "**rgb(red, green, blue)** — a color from three numbers 0–255.",
  distance: "**distance(x1, y1, x2, y2)** — how far apart two points are.",
};

function settings() {
  return vscode.workspace.getConfiguration("fairbear");
}

// The command (program + leading arguments) that starts Fairbear.
function fairbearCommand() {
  const configured = (settings().get("path") || "").trim();
  if (configured.toLowerCase().endsWith(".py")) {
    const py = (settings().get("python") || "").trim() || (isWindows ? "python" : "python3");
    return [py, configured];
  }
  return [configured || "fairbear"];
}

function showMissing() {
  if (warnedMissing) return;
  warnedMissing = true;
  vscode.window
    .showWarningMessage(
      "Fairbear isn't installed (or VS Code can't find it). Install it with `pip install .` in the " +
        "Fairbear folder, or set 'Fairbear: Path' to your fairbear.py.",
      "Open Settings"
    )
    .then((choice) => {
      if (choice) vscode.commands.executeCommand("workbench.action.openSettings", "fairbear.path");
    });
}

function toDiagnostic(p) {
  const line = Math.max(0, (p.line || 1) - 1);
  const col = Math.max(0, (p.col || 1) - 1);
  const range = new vscode.Range(line, col, line, col + Math.max(1, p.length || 1));
  const text = p.hint ? `${p.message}\nHint: ${p.hint}` : p.message;
  const d = new vscode.Diagnostic(range, text, p.severity === "warning"
    ? vscode.DiagnosticSeverity.Warning : vscode.DiagnosticSeverity.Error);
  d.source = "Fairbear";
  if (p.code) d.code = p.code;
  return d;
}

function check(doc) {
  if (doc.languageId !== "fairbear" || doc.uri.scheme !== "file") return;
  const key = doc.uri.toString();
  const previous = running.get(key);
  if (previous) previous.kill();
  const [cmd, ...pre] = fairbearCommand();
  const args = [...pre, "check", "--json", "--stdin", ...(settings().get("warnings") ? ["--warn"] : []), doc.fileName];
  let child;
  try {
    child = cp.spawn(cmd, args, { cwd: path.dirname(doc.fileName), windowsHide: true });
  } catch (e) {
    showMissing();
    return;
  }
  running.set(key, child);
  let out = "";
  let err = "";
  child.stdout.on("data", (b) => (out += b));
  child.stderr.on("data", (b) => (err += b));
  child.on("error", (e) => {
    if (e.code === "ENOENT") showMissing();
    else output.appendLine(`Fairbear check failed: ${e.message}`);
  });
  child.on("close", () => {
    if (running.get(key) !== child) return;     // a newer check replaced this one
    running.delete(key);
    let problems;
    try {
      problems = JSON.parse(out);
    } catch (e) {
      if (out || err) output.appendLine(`Fairbear check gave unexpected output:\n${out}\n${err}`);
      return;
    }
    const byFile = new Map([[doc.uri.toString(), []]]);
    for (const p of problems) {
      const uri = p.file ? vscode.Uri.file(p.file).toString() : key;
      if (!byFile.has(uri)) byFile.set(uri, []);
      byFile.get(uri).push(toDiagnostic(p));
    }
    for (const old of reported.get(key) || []) {
      if (!byFile.has(old)) diagnostics.delete(vscode.Uri.parse(old));
    }
    for (const [uri, list] of byFile) diagnostics.set(vscode.Uri.parse(uri), list);
    reported.set(key, new Set(byFile.keys()));
  });
  child.stdin.on("error", () => {});
  child.stdin.end(doc.getText(), "utf8");
}

function schedule(doc, delay) {
  if (doc.languageId !== "fairbear") return;
  const key = doc.uri.toString();
  clearTimeout(timers.get(key));
  timers.set(key, setTimeout(() => check(doc), delay));
}

async function run() {
  const editor = vscode.window.activeTextEditor;
  if (!editor || editor.document.languageId !== "fairbear") {
    vscode.window.showInformationMessage("Open a .farrin file to run it.");
    return;
  }
  const doc = editor.document;
  if (!vscode.workspace.isTrusted) {
    const choice = await vscode.window.showWarningMessage(
      "VS Code is in Restricted Mode for this folder, so Fairbear won't run programs here. " +
        "If you trust this folder, choose 'Trust Folder' and press Run again.",
      "Trust Folder"
    );
    if (choice) vscode.commands.executeCommand("workbench.trust.manage");
    return;
  }
  if (doc.isUntitled) {
    vscode.window.showInformationMessage("Save your program first (give it a name ending in .farrin).");
    return;
  }
  if (doc.isDirty) await doc.save();
  // Start Fairbear itself as the terminal's process. No shell ever reads the file name,
  // so names like  $(calc).farrin  or  a;rm -rf ~.farrin  are just names.
  for (const t of vscode.window.terminals) if (t.name === "Fairbear") t.dispose();
  const [cmd, ...pre] = fairbearCommand();
  const terminal = vscode.window.createTerminal({
    name: "Fairbear",
    cwd: path.dirname(doc.fileName),
    shellPath: cmd,
    shellArgs: [...pre, "run", doc.fileName],
  });
  terminal.show(true);
}

function activate(context) {
  diagnostics = vscode.languages.createDiagnosticCollection("fairbear");
  output = vscode.window.createOutputChannel("Fairbear");
  context.subscriptions.push(
    diagnostics,
    output,
    vscode.commands.registerCommand("fairbear.run", run),
    vscode.commands.registerCommand("fairbear.check", () => {
      const ed = vscode.window.activeTextEditor;
      if (ed) check(ed.document);
    }),
    vscode.workspace.onDidOpenTextDocument((d) => schedule(d, 50)),
    vscode.workspace.onDidSaveTextDocument((d) => schedule(d, 10)),
    vscode.workspace.onDidChangeTextDocument((e) => {
      if (settings().get("checkAsYouType")) schedule(e.document, 500);
    }),
    vscode.workspace.onDidCloseTextDocument((d) => {
      const key = d.uri.toString();
      for (const uri of reported.get(key) || []) diagnostics.delete(vscode.Uri.parse(uri));
      reported.delete(key);
    }),
    vscode.workspace.onDidChangeConfiguration((e) => {
      if (e.affectsConfiguration("fairbear")) {
        warnedMissing = false;
        vscode.workspace.textDocuments.forEach((d) => schedule(d, 10));
      }
    }),
    vscode.languages.registerHoverProvider("fairbear", {
      provideHover(doc, pos) {
        const range = doc.getWordRangeAtPosition(pos, /[A-Za-z_]+/);
        if (!range) return;
        const help = BUILTIN_HELP[doc.getText(range)];
        if (help) return new vscode.Hover(new vscode.MarkdownString(help), range);
      },
    })
  );
  vscode.workspace.textDocuments.forEach((d) => schedule(d, 10));
}

function deactivate() {
  for (const child of running.values()) child.kill();
}

module.exports = { activate, deactivate };

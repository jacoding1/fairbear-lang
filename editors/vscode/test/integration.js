// Integration test: runs inside a real VS Code with the extension loaded.
// Started by test/run-integration.js.
"use strict";
const vscode = require("vscode");
const assert = require("assert");
const fs = require("fs");
const os = require("os");
const path = require("path");

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function waitFor(fn, what, ms = 20000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const v = fn();
    if (v) return v;
    await sleep(100);
  }
  throw new Error(`timed out waiting for ${what}`);
}

exports.run = async function () {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fairbear-it-"));
  fs.mkdirSync(path.join(dir, "lib"));
  fs.writeFileSync(path.join(dir, "lib", "tools.farrin"), "function half(n as Number) -> Number:\n    return n / 2\n");
  const main = path.join(dir, "main.farrin");
  fs.writeFileSync(main, 'let score = 10\nprint scroe\n');
  const results = [];
  const check = (name, fn) => results.push([name, fn]);

  const doc = await vscode.workspace.openTextDocument(main);
  const editor = await vscode.window.showTextDocument(doc);

  check("language is detected from .farrin", () => assert.strictEqual(doc.languageId, "fairbear"));

  const diags = await waitFor(() => {
    const d = vscode.languages.getDiagnostics(doc.uri);
    return d.length ? d : null;
  }, "a diagnostic for the typo");
  check("typo is underlined with a friendly message + hint", () => {
    assert.strictEqual(diags.length, 1);
    assert.match(diags[0].message, /Undefined variable 'scroe'/);
    assert.match(diags[0].message, /Hint: Did you mean 'score'\?/);
    assert.deepStrictEqual([diags[0].range.start.line, diags[0].range.start.character, diags[0].range.end.character], [1, 6, 11]);
    assert.strictEqual(diags[0].source, "Fairbear");
  });

  // fix it WITHOUT saving: the squiggle should go away as you type
  await editor.edit((e) => e.replace(new vscode.Range(1, 6, 1, 11), "score"));
  await waitFor(() => vscode.languages.getDiagnostics(doc.uri).length === 0, "the error to clear after fixing");
  check("errors update as you type (unsaved text)", () => assert.ok(doc.isDirty));

  // an error inside a used file shows up on that file
  await editor.edit((e) => e.insert(new vscode.Position(0, 0), 'use "lib/tools"\n'));
  const toolsUri = vscode.Uri.file(path.join(dir, "lib", "tools.farrin"));
  const toolDiags = await waitFor(() => {
    const d = vscode.languages.getDiagnostics(toolsUri);
    return d.length ? d : null;
  }, "a diagnostic in the used file");
  check("problems in a used file are shown on that file", () => {
    assert.match(toolDiags[0].message, /should be a Number, but this is a Decimal/);
    assert.strictEqual(toolDiags[0].range.start.line, 1);
  });

  // hover help on a built-in
  await editor.edit((e) => e.insert(new vscode.Position(3, 0), "print decimals(3.5, 2)\n"));
  const hovers = await vscode.commands.executeCommand("vscode.executeHoverProvider", doc.uri, new vscode.Position(3, 8));
  check("hover explains built-ins", () => {
    const text = hovers.map((h) => h.contents.map((c) => c.value || c).join("")).join("");
    assert.match(text, /decimals\(x, places\)/);
  });

  // commands are registered
  const cmds = await vscode.commands.getCommands(true);
  check("Run and Check commands exist", () => {
    assert.ok(cmds.includes("fairbear.run"));
    assert.ok(cmds.includes("fairbear.check"));
  });

  // Enter after a line ending in ':' indents
  await editor.edit((e) => e.insert(new vscode.Position(4, 0), "if score is 10:"));
  editor.selection = new vscode.Selection(4, 15, 4, 15);
  await vscode.commands.executeCommand("type", { text: "\n" });
  check("Enter after ':' indents the next line", () => assert.strictEqual(doc.lineAt(5).text, "    "));

  // Security: a hostile file name must never reach a shell (the Run button used to type the
  // path into the terminal). The program writes a marker file, proving it really ran.
  const hostileName = process.platform === "win32" ? "$(New-Item PWNED).farrin" : "$(touch PWNED);x.farrin";
  const hostile = path.join(dir, hostileName);
  fs.writeFileSync(hostile, 'write_file("ran.txt", "yes")\nprint "hello from a strange name"\n');
  const hdoc = await vscode.workspace.openTextDocument(hostile);
  await vscode.window.showTextDocument(hdoc);
  await vscode.commands.executeCommand("fairbear.run");
  const ran = await waitFor(() => fs.existsSync(path.join(dir, "ran.txt")), "the program to run", 60000)
    .then(() => true, () => false);
  await sleep(1000);
  check("Run works on a file with shell characters in its name", () => assert.ok(ran));
  check("...and no shell command hidden in the name was executed", () =>
    assert.ok(!fs.existsSync(path.join(dir, "PWNED")) && !fs.existsSync(path.join(process.cwd(), "PWNED"))));
  await vscode.commands.executeCommand("workbench.action.closeActiveEditor");
  await vscode.window.showTextDocument(doc);

  await vscode.workspace.getConfiguration("fairbear").update("warnings", true, vscode.ConfigurationTarget.Global);
  const notePath = path.join(dir, "warnings.farrin");
  fs.writeFileSync(notePath, "constant LIMIT = 3\nprint 1\n");
  const noteDoc = await vscode.workspace.openTextDocument(notePath);
  await vscode.window.showTextDocument(noteDoc);
  const note = await waitFor(() => vscode.languages.getDiagnostics(noteDoc.uri)
    .find(d => d.code === "FBW01"), "an unused constant warning");
  check("a suggestion is a warning, not an error", () =>
    assert.strictEqual(note.severity, vscode.DiagnosticSeverity.Warning));
  await vscode.commands.executeCommand("workbench.action.closeActiveEditor");
  await vscode.window.showTextDocument(doc);

  let failed = 0;
  for (const [name, fn] of results) {
    try {
      fn();
      console.log(`[PASS] ${name}`);
    } catch (e) {
      failed++;
      console.log(`[FAIL] ${name}\n       ${e.message}`);
    }
  }
  await vscode.commands.executeCommand("workbench.action.revertAndCloseActiveEditor");
  fs.rmSync(dir, { recursive: true, force: true });
  if (failed) throw new Error(`${failed} integration check(s) failed`);
};

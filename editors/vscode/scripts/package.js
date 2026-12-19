// Builds fairbear-<version>.vsix. vsce can't package from folders whose path
// contains spaces, so copy the extension to a temp folder and package there.
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execSync } = require("child_process");

const here = path.join(__dirname, "..");
const files = ["extension.js", "icon.png", "language-configuration.json", "LICENSE", "package.json",
  "README.md", "snippets.json", "syntaxes", ".vscodeignore"];
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "fairbearvsix"));
for (const f of files) fs.cpSync(path.join(here, f), path.join(tmp, f), { recursive: true });
execSync("npx --yes @vscode/vsce@latest package --allow-missing-repository", { cwd: tmp, stdio: "inherit" });
const vsix = fs.readdirSync(tmp).find((f) => f.endsWith(".vsix"));
fs.copyFileSync(path.join(tmp, vsix), path.join(here, vsix));
fs.rmSync(tmp, { recursive: true, force: true });
console.log(`Wrote ${path.join(here, vsix)}`);

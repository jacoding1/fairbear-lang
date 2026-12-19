// Launches VS Code (the installed one, or a downloaded copy) with the
// extension loaded and runs test/integration.js inside it.
//   node test/run-integration.js [path-to-fairbear.py]
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const { runTests } = require("@vscode/test-electron");

(async () => {
  const ext = path.join(__dirname, "..");
  const fairbearPy = process.argv[2] || path.join(ext, "..", "..", "fairbear.py");
  const userData = fs.mkdtempSync(path.join(os.tmpdir(), "fairbear-vscode-"));
  fs.mkdirSync(path.join(userData, "User"), { recursive: true });
  fs.writeFileSync(path.join(userData, "User", "settings.json"),
    JSON.stringify({ "fairbear.path": fairbearPy, "workbench.startupEditor": "none" }));
  const installed = ["/usr/share/code/code", "/usr/bin/code"].find((p) => fs.existsSync(p) && !p.endsWith("bin/code"));
  try {
    await runTests({
      vscodeExecutablePath: process.env.VSCODE_PATH || installed,
      extensionDevelopmentPath: ext,
      extensionTestsPath: path.join(__dirname, "integration.js"),
      launchArgs: ["--user-data-dir", userData, "--disable-extensions", "--disable-workspace-trust"],
    });
  } catch (e) {
    console.error("Integration tests failed");
    process.exit(1);
  } finally {
    fs.rmSync(userData, { recursive: true, force: true });
  }
})();

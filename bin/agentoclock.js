#!/usr/bin/env node
// Runs the bundled Python package with the same arguments and exit code.
"use strict";
const { spawnSync } = require("child_process");
const path = require("path");

const root = path.resolve(__dirname, "..");
// -I keeps the current folder and PYTHON* variables out of the import path; root is added explicitly.
const boot = "import sys; sys.path.insert(0, sys.argv.pop(1)); from agentoclock.cli import main; sys.exit(main())";
const versionCheck = "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 3)";

function works(python) {
  const r = spawnSync(python, ["-I", "-c", versionCheck], { stdio: "ignore" });
  return r.error ? null : r.status;
}

let python = null;
let tooOld = false;
for (const candidate of ["python3", "python"]) {
  const status = works(candidate);
  if (status === 0) {
    python = candidate;
    break;
  }
  if (status === 3) tooOld = true;
}
if (!python) {
  console.error(tooOld ? "agentoclock needs Python 3.9 or newer." : "agentoclock needs Python 3.9 or newer, and found no python3 or python on PATH.");
  process.exit(1);
}

const r = spawnSync(python, ["-I", "-c", boot, root, ...process.argv.slice(2)], { stdio: "inherit" });
if (r.error) {
  console.error(`agentoclock: ${r.error.message}`);
  process.exit(1);
}
if (r.signal) process.kill(process.pid, r.signal);
process.exit(r.status === null ? 1 : r.status);

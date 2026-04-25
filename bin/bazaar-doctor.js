#!/usr/bin/env node

const { spawnSync } = require("child_process");
const { ensureInstalled, getVenvPython } = require("../scripts/python-runtime");

try {
  ensureInstalled({ quiet: true });
} catch (error) {
  console.error(`[bazaar-doctor] ${error.message}`);
  process.exit(1);
}

const result = spawnSync(getVenvPython(), ["-m", "bazaar_doctor", ...process.argv.slice(2)], {
  cwd: process.cwd(),
  stdio: "inherit"
});

if (result.error) {
  console.error(`[bazaar-doctor] Failed to launch Python runtime: ${result.error.message}`);
  process.exit(1);
}

process.exit(result.status ?? 1);

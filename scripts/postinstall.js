#!/usr/bin/env node

const { ensureInstalled } = require("./python-runtime");

const dev = process.argv.includes("--dev");

try {
  ensureInstalled({ dev });
} catch (error) {
  console.error(`[bazaar-doctor] ${error.message}`);
  process.exit(1);
}

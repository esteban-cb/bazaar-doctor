const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const PACKAGE_ROOT = path.resolve(__dirname, "..");
const PACKAGE_JSON_PATH = path.join(PACKAGE_ROOT, "package.json");
const VENV_DIR = path.join(PACKAGE_ROOT, ".bazaar-doctor-venv");
const STAMP_FILE = path.join(VENV_DIR, ".install-stamp.json");
const MINIMUM_PYTHON_MAJOR = 3;
const MINIMUM_PYTHON_MINOR = 10;

function getPackageVersion() {
  return JSON.parse(fs.readFileSync(PACKAGE_JSON_PATH, "utf8")).version;
}

function getVenvPython() {
  if (process.platform === "win32") {
    return path.join(VENV_DIR, "Scripts", "python.exe");
  }
  return path.join(VENV_DIR, "bin", "python");
}

function getPythonCandidates() {
  const configuredPython = process.env.BAZAAR_DOCTOR_PYTHON;
  if (configuredPython) {
    return [{ command: configuredPython, args: [] }];
  }

  if (process.platform === "win32") {
    return [
      { command: "py", args: ["-3"] },
      { command: "python", args: [] },
      { command: "python3", args: [] }
    ];
  }

  return [
    { command: "python3", args: [] },
    { command: "python", args: [] }
  ];
}

function readStamp() {
  if (!fs.existsSync(STAMP_FILE)) {
    return null;
  }
  try {
    return JSON.parse(fs.readFileSync(STAMP_FILE, "utf8"));
  } catch {
    return null;
  }
}

function writeStamp(stamp) {
  fs.mkdirSync(VENV_DIR, { recursive: true });
  fs.writeFileSync(STAMP_FILE, `${JSON.stringify(stamp, null, 2)}\n`);
}

function checkPythonCandidate(candidate) {
  const result = spawnSync(
    candidate.command,
    [...candidate.args, "-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}')"],
    { encoding: "utf8", stdio: "pipe" }
  );

  if (result.error || result.status !== 0) {
    return null;
  }

  const [majorText, minorText] = result.stdout.trim().split(".");
  const major = Number.parseInt(majorText, 10);
  const minor = Number.parseInt(minorText, 10);
  if (!Number.isInteger(major) || !Number.isInteger(minor)) {
    return null;
  }
  if (major < MINIMUM_PYTHON_MAJOR) {
    return null;
  }
  if (major === MINIMUM_PYTHON_MAJOR && minor < MINIMUM_PYTHON_MINOR) {
    return null;
  }

  return {
    ...candidate,
    version: `${major}.${minor}`
  };
}

function findPythonCommand() {
  for (const candidate of getPythonCandidates()) {
    const resolved = checkPythonCandidate(candidate);
    if (resolved) {
      return resolved;
    }
  }

  throw new Error(
    "Bazaar Doctor needs Python 3.10+. Install python3 or set BAZAAR_DOCTOR_PYTHON to a compatible interpreter."
  );
}

function run(command, args, options = {}) {
  const result = spawnSync(command, args, {
    cwd: PACKAGE_ROOT,
    stdio: "inherit",
    ...options
  });

  if (result.error) {
    throw new Error(`Failed to run ${command}: ${result.error.message}`);
  }
  if (result.status !== 0) {
    throw new Error(`${command} ${args.join(" ")} exited with status ${result.status}`);
  }
}

function needsInstall(dev) {
  const venvPython = getVenvPython();
  const stamp = readStamp();
  if (!fs.existsSync(venvPython)) {
    return true;
  }
  if (!stamp) {
    return true;
  }
  if (stamp.version !== getPackageVersion()) {
    return true;
  }
  return dev && !stamp.dev;
}

function ensureInstalled({ dev = false, quiet = false } = {}) {
  const venvPython = getVenvPython();
  const existingStamp = readStamp();

  if (!needsInstall(dev)) {
    return { venvPython, installed: false };
  }

  if (!quiet) {
    console.log(`[bazaar-doctor] preparing Python runtime (${dev ? "dev" : "runtime"})...`);
  }

  if (!fs.existsSync(venvPython)) {
    const python = findPythonCommand();
    if (!quiet) {
      console.log(`[bazaar-doctor] using ${python.command} (${python.version})`);
    }
    run(python.command, [...python.args, "-m", "venv", VENV_DIR]);
  }

  const installTarget = dev ? ".[dev]" : ".";
  run(getVenvPython(), ["-m", "pip", "install", "--disable-pip-version-check", "--no-input", installTarget]);

  writeStamp({
    version: getPackageVersion(),
    dev: Boolean(dev || (existingStamp && existingStamp.dev))
  });

  if (!quiet) {
    console.log("[bazaar-doctor] Python runtime ready.");
  }

  return { venvPython: getVenvPython(), installed: true };
}

module.exports = {
  ensureInstalled,
  getVenvPython
};

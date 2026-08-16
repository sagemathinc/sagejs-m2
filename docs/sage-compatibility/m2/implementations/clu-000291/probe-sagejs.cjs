#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");

const root = path.resolve(__dirname, "../../../../..");
const source = [
  "set_random_seed(20260816)",
  "print([random() for _ in range(5)])",
  "try:",
  "    GaussianMixtureDistribution",
  "except NameError:",
  '    print("missing")',
  'print([hasattr(stats.TimeSeries([1,2]), name) for name in ["sum", "list"]])',
].join("\n");
const result = spawnSync(process.execPath, [path.join(root, "bin", "sagejs"), "--python"], {
  cwd: root,
  encoding: "utf8",
  input: `${source}\n`,
  timeout: 120_000,
});
if (result.error) throw result.error;
assert.equal(result.status, 0, result.stderr || result.stdout);
assert.equal(result.stderr.trim(), "", result.stderr || result.stdout);
const lines = result.stdout.trim().split("\n");
const randomValues = JSON.parse(lines[0]);
assert.deepEqual(randomValues, [
  0.5768275272566825,
  0.07587490230798721,
  0.9078321752604097,
  0.5875933063216507,
  0.9842730185482651,
]);
assert.equal(lines[1], "missing");
assert.equal(lines[2], "[False, False]");

function sha256(relative) {
  return crypto.createHash("sha256").update(fs.readFileSync(path.join(root, relative))).digest("hex");
}

const observed = {
    schemaVersion: 1,
    sourceHashes: {
      builtins: sha256("src/baselib/builtins.py"),
      graphics: sha256("src/baselib/graphics.py"),
    },
    randomSeed: 20260816,
    randomValues,
    gaussianMixtureSymbol: "missing",
    timeSeriesCapabilities: { sum: false, list: false, mutableIndexing: true },
    conclusion:
      "Sage.js has reusable mutable TimeSeries and plotting primitives, but no selected HMM symbols and a non-GMP seeded stream",
};

if (process.argv[2] === "--check") {
  assert.ok(process.argv.length <= 4, "usage: probe-sagejs.cjs --check [fixture]");
  const fixture = path.resolve(
    root,
    process.argv[3] || "docs/sage-compatibility/m2/implementations/clu-000291/sagejs-baseline.json",
  );
  assert.deepEqual(observed, JSON.parse(fs.readFileSync(fixture, "utf8")));
} else {
  assert.equal(process.argv.length, 2, "usage: probe-sagejs.cjs [--check [fixture]]");
  console.log(JSON.stringify(observed));
}

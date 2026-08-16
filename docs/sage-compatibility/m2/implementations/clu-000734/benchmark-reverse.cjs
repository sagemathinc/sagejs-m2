#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { resolve } = require("node:path");
const os = require("node:os");

const root = resolve(__dirname, "../../../../..");
const result = spawnSync(process.execPath, [resolve(root, "bin", "sagejs"), "--python"], {
  cwd: root,
  encoding: "utf8",
  input: [
    "import time",
    'R = PowerSeriesRing(QQ, "x", default_prec=80)',
    "x = R.gen()",
    "source = x - x**2",
    "measurements = []",
    "for precision in [40, 50, 60]:",
    "    source.reverse(precision)",
    "    samples = []",
    "    for trial in range(3):",
    "        start = time.perf_counter()",
    "        inverse = source.reverse(precision)",
    "        samples.append(1000 * (time.perf_counter() - start))",
    "    samples.sort()",
    "    assert samples[1] <= 250",
    "    assert source.polynomial()(inverse) == x + O(x**precision)",
    "    measurements.append([precision, round(samples[0], 3), round(samples[1], 3), round(samples[2], 3)])",
    "print(measurements)",
  ].join("\n") + "\n",
  timeout: 120_000,
});
if (result.error) throw result.error;
assert.equal(result.status, 0, result.stderr || result.stdout);
assert.equal(result.stderr.trim(), "", result.stderr || result.stdout);
const measurements = JSON.parse(result.stdout.trim().split("\n").at(-1));
console.log(
  JSON.stringify({
    schemaVersion: 1,
    policy: {
      sizes: [40, 50, 60],
      warmupsPerSize: 1,
      repetitionsPerSize: 3,
      statistic: "median",
      dispersion: "minimum and maximum of three warm samples",
      maximumWarmMedianMilliseconds: 250,
      correctness: "f(reverse(f)) == x + O(x^precision)",
    },
    runtime: {
      node: process.version,
      platform: process.platform,
      architecture: process.arch,
      cpu: os.cpus()[0]?.model ?? "unknown",
    },
    measurements,
  }),
);

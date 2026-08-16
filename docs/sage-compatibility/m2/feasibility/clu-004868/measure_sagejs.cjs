#!/usr/bin/env node
"use strict";

const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { resolve } = require("node:path");
const { spawnSync } = require("node:child_process");

const here = __dirname;
const root = resolve(here, "../../../../..");
const executable = resolve(root, "bin", "sagejs");
const seriesPath = resolve(root, "src", "baselib", "series.py");
const source = String.raw`
try:
    P = PuiseuxSeriesRing(QQ, 'y')
    print('puiseux|ok|' + str(P))
except Exception as error:
    print('puiseux|missing|' + str(error))
R = LaurentSeriesRing(QQ, 'y')
for name in ('base_extend','change_ring','default_prec','fraction_field','gen','gens','ngens','laurent_series_ring','is_sparse','is_dense','is_field','residue_field','uniformizer'):
    print('laurent|' + name + '|' + str(hasattr(R,name)))
`;

function sha256(path) {
  return createHash("sha256").update(readFileSync(path)).digest("hex");
}

function run(disableNative) {
  const start = process.hrtime.bigint();
  const result = spawnSync(process.execPath, [executable, "--python"], {
    cwd: root,
    encoding: "utf8",
    input: source,
    timeout: 60_000,
    env: {
      ...process.env,
      ...(disableNative ? { SAGEJS_NATIVE_DISABLE: "1" } : {}),
    },
  });
  const elapsed = Number(process.hrtime.bigint() - start);
  if (result.error) throw result.error;
  if (result.status !== 0 || result.stderr.trim()) {
    throw new Error(result.stderr || result.stdout);
  }
  return { elapsed, output: result.stdout.trim().split("\n") };
}

const modes = [];
for (const [mode, disableNative] of [
  ["normal", false],
  ["forced-dynamic", true],
]) {
  const runs = Array.from({ length: 5 }, () => run(disableNative));
  const output = runs[0].output;
  if (!runs.every((row) => JSON.stringify(row.output) === JSON.stringify(output))) {
    throw new Error(`nondeterministic ${mode} output`);
  }
  modes.push({
    mode,
    status: "measured-gap",
    samples: runs.length,
    wallNanoseconds: runs.map((row) => row.elapsed),
    output,
  });
}
if (JSON.stringify(modes[0].output) !== JSON.stringify(modes[1].output)) {
  throw new Error("normal and forced-dynamic capability frames differ");
}
const puiseux = modes[0].output.find((line) => line.startsWith("puiseux|"));
if (puiseux !== "puiseux|missing|name 'PuiseuxSeriesRing' is not defined") {
  throw new Error(`unexpected Puiseux capability: ${puiseux}`);
}

process.stdout.write(
  JSON.stringify({
    schemaVersion: 1,
    artifactKind: "sagejs-m2-current-capability-measurement",
    clusterId: "clu-004868",
    sourceCommit: require("node:child_process")
      .execFileSync("git", ["rev-parse", "HEAD"], { cwd: root, encoding: "utf8" })
      .trim(),
    inputs: {
      runner: { path: "measure_sagejs.cjs", sha256: sha256(__filename) },
      series: {
        path: "src/baselib/series.py",
        bytes: readFileSync(seriesPath).length,
        sha256: sha256(seriesPath),
      },
    },
    modes,
  }) + "\n",
);

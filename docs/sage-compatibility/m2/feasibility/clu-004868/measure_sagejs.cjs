#!/usr/bin/env node
"use strict";

const { createHash } = require("node:crypto");
const { readFileSync, writeFileSync } = require("node:fs");
const os = require("node:os");
const { resolve, relative } = require("node:path");
const { execFileSync, spawnSync } = require("node:child_process");

const here = __dirname;
const root = resolve(here, "../../../../..");
const executable = resolve(root, "bin", "sagejs");
const outputPath = process.argv[2] ?? resolve(here, "sagejs-measurement.json");
const implementationPath = resolve(
  root,
  "src/lib/sage/rings/puiseux_series_ring.py",
);

const semanticSource = String.raw`
P = PuiseuxSeriesRing(QQ, 'y')
y = P.gen()
A = PuiseuxSeriesRing(ZZ, 't', 30)
S = PuiseuxSeriesRing(QQ, 's', sparse=True)
mixed = y**(QQ(1)/2) + y**(QQ(1)/3)
adapted = (y**(-QQ(1)/3) + 2*y**(QQ(1)/5)).add_bigoh(QQ(1)/2)
print('|'.join([
    str(P), str(P.base_ring()), str(P.variable_name()), str(P.default_prec()),
    str(y is P.gen()), str(P.gens()), str(P.ngens()),
    str(P.laurent_series_ring()), str(P.is_sparse()), str(P.is_dense()),
    str(P.is_field()), str(P.residue_field()), str(P.uniformizer()),
    str(A.base_extend(QQ)), str(A.change_ring(QQ)), str(A.fraction_field()),
    str(S.is_sparse()), str(S.is_dense()), str(S.laurent_series_ring().is_sparse()),
    str(mixed), str(mixed.ramification_index()),
    str([str(value) for value in mixed.exponents()]), str(adapted), str(adapted.prec()),
]))
`;

const benchmarkSource = String.raw`
import time
P = PuiseuxSeriesRing(QQ, 'y')
y = P.gen()
def parent_benchmark(count):
    for index in range(count):
        P.base_ring(); P.variable_name(); P.default_prec(); P.gen(); P.gens()
        P.ngens(); P.laurent_series_ring(); P.is_sparse(); P.is_dense()
        P.is_field(); P.residue_field(); P.uniformizer(); P.fraction_field()
        P.base_extend(QQ); P.change_ring(QQ)
    return P.ngens()
def rational_benchmark(count):
    result = y
    for index in range(count):
        left = y**(QQ(1)/2) + y**(QQ(1)/3)
        right = y**(-QQ(1)/5) + 2*y**(QQ(2)/7)
        result = left * right
    return result.ramification_index()
def denominator_benchmark():
    result = P(0)
    for denominator in [2, 3, 5, 7, 11]:
        result += y**(QQ(1)/denominator)
    return result.ramification_index()
def measure(name, function, argument=None):
    samples = []
    answer = None
    function(argument) if argument is not None else function()
    for repetition in range(7):
        started = time.perf_counter_ns()
        answer = function(argument) if argument is not None else function()
        samples.append(time.perf_counter_ns() - started)
    print('benchmark|' + name + '|' + str(answer) + '|' + ','.join([str(value) for value in samples]))
measure('parentSurface', parent_benchmark, 20000)
measure('rationalArithmetic', rational_benchmark, 1000)
measure('denominatorLadder', denominator_benchmark)
`;

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function median(values) {
  const sorted = [...values].sort((left, right) => left - right);
  return sorted[Math.floor(sorted.length / 2)];
}

function run(source, disableNative = false, timeout = 120_000) {
  const started = process.hrtime.bigint();
  const result = spawnSync(process.execPath, [executable, "--python"], {
    cwd: root,
    encoding: "utf8",
    input: source,
    timeout,
    env: {
      ...process.env,
      ...(disableNative ? { SAGEJS_NATIVE_DISABLE: "1" } : {}),
    },
  });
  const elapsed = Number(process.hrtime.bigint() - started);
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
  const runs = Array.from({ length: 5 }, () => run(semanticSource, disableNative));
  const output = runs[0].output;
  if (!runs.every((row) => JSON.stringify(row.output) === JSON.stringify(output))) {
    throw new Error(`nondeterministic ${mode} output`);
  }
  modes.push({
    mode,
    status: "passed",
    samples: runs.length,
    wallNanoseconds: runs.map((row) => row.elapsed),
    medianWallNanoseconds: median(runs.map((row) => row.elapsed)),
    semanticOutput: output,
  });
}
if (JSON.stringify(modes[0].semanticOutput) !== JSON.stringify(modes[1].semanticOutput)) {
  throw new Error("normal and forced-dynamic semantic frames differ");
}

const benchmarkRun = run(benchmarkSource, false, 300_000);
const benchmark = {};
for (const line of benchmarkRun.output) {
  if (!line.startsWith("benchmark|")) continue;
  const [, name, answer, encoded] = line.split("|");
  const samples = encoded.split(",").map(Number);
  benchmark[name] = {
    answer,
    samples: samples.length,
    wallNanoseconds: samples,
    medianWallNanoseconds: median(samples),
  };
}
if (Object.keys(benchmark).length !== 3) {
  throw new Error(`incomplete benchmark output: ${JSON.stringify(benchmarkRun.output)}`);
}

const implementation = readFileSync(implementationPath);
const result = {
  schemaVersion: 1,
  artifactKind: "sagejs-m2-puiseux-implementation-measurement",
  clusterId: "clu-004868",
  sourceCommit: execFileSync("git", ["rev-parse", "HEAD^{commit}"], {
    cwd: root,
    encoding: "utf8",
  }).trim(),
  host: {
    hostname: os.hostname(),
    platform: process.platform,
    architecture: process.arch,
    kernel: os.release(),
    node: process.version,
    logicalCpuCount: os.cpus().length,
    cpuModel: os.cpus()[0].model,
    totalMemoryBytes: os.totalmem(),
  },
  inputs: {
    runner: {
      path: relative(root, __filename),
      bytes: readFileSync(__filename).length,
      sha256: sha256(readFileSync(__filename)),
    },
    implementation: {
      path: relative(root, implementationPath),
      bytes: implementation.length,
      lines: implementation.toString("utf8").split("\n").length - 1,
      sha256: sha256(implementation),
    },
  },
  modes,
  benchmark: {
    policy: {
      warmupRuns: 1,
      measuredRuns: 7,
      parentIterations: 20000,
      arithmeticIterations: 1000,
      denominators: [2, 3, 5, 7, 11],
      boundary: "Sage.js time.perf_counter_ns inside one fresh normal-mode process",
    },
    results: benchmark,
  },
  resourceObservation: {
    ...process.resourceUsage(),
    qualifier:
      "collector Node RUSAGE_SELF after child measurements; process-tree peak RSS is recorded by the outer /usr/bin/time receipt",
  },
  gates: {
    semanticModesIdentical: true,
    exactModeSamplesComplete: modes.every((row) => row.samples === 5),
    benchmarkComplete: Object.values(benchmark).every((row) => row.samples === 7),
    ordinaryPythonSource: !/(?:@native|#\s*globals|verbatim)/.test(
      implementation.toString("utf8"),
    ),
    noWholeCasProvider: !/^\s*(?:from|import)\s+(?:subprocess|ctypes|cypari|singular|sage\.libs)\b/im.test(
      implementation.toString("utf8"),
    ),
  },
};
if (!Object.values(result.gates).every(Boolean)) {
  throw new Error(JSON.stringify(result.gates));
}
const encoded = `${JSON.stringify(result, null, 2)}\n`;
writeFileSync(outputPath, encoded);
process.stdout.write(
  `${JSON.stringify({ output: outputPath, bytes: encoded.length, sha256: sha256(encoded), gates: result.gates })}\n`,
);

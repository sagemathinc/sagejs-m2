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
const probePath = resolve(here, "probe_case.py");
const caseContractPath = resolve(here, "semantic-cases.json");
const sageMeasurementPath = resolve(here, "sage-measurement.json");
const sageBenchmarkPath = resolve(here, "sage-benchmark.json");
const benchmarkWorkloadPath = resolve(here, "benchmark_workload.py");

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function median(values) {
  const sorted = [...values].sort((left, right) => left - right);
  return sorted[Math.floor(sorted.length / 2)];
}

function run(source, disableNative = false, timeout = 120_000, arguments_ = [], extraEnvironment = {}) {
  const started = process.hrtime.bigint();
  const result = spawnSync(process.execPath, [executable, "--python", ...arguments_], {
    cwd: root,
    encoding: "utf8",
    input: source,
    timeout,
    env: {
      ...process.env,
      ...(disableNative ? { SAGEJS_NATIVE_DISABLE: "1" } : {}),
      ...extraEnvironment,
    },
  });
  const elapsed = Number(process.hrtime.bigint() - started);
  if (result.error) throw result.error;
  if (result.status !== 0 || result.stderr.trim()) {
    throw new Error(result.stderr || result.stdout);
  }
  return { elapsed, output: result.stdout.trim().split("\n") };
}

const caseContract = JSON.parse(readFileSync(caseContractPath, "utf8"));
const sageMeasurement = JSON.parse(readFileSync(sageMeasurementPath, "utf8"));
const sageBenchmark = JSON.parse(readFileSync(sageBenchmarkPath, "utf8"));
const declaredCaseIds = caseContract.cases.map((row) => row.caseId);
const sageCaseIds = sageMeasurement.results.map((row) => row.caseId);
if (
  new Set(declaredCaseIds).size !== declaredCaseIds.length ||
  new Set(sageCaseIds).size !== sageCaseIds.length ||
  JSON.stringify([...declaredCaseIds].sort()) !==
    JSON.stringify([...sageCaseIds].sort())
) {
  throw new Error("semantic case contract and pinned Sage receipt differ");
}
const expectedCases = new Map(
  sageMeasurement.results.map((row) => [row.caseId, row.semanticOutput]),
);
const modes = [];
for (const [mode, disableNative] of [
  ["normal", false],
  ["forced-dynamic", true],
]) {
  const cases = [];
  for (const row of caseContract.cases) {
    const runs = Array.from({ length: 5 }, () =>
      run("", disableNative, 120_000, [probePath], {
        SAGEJS_PUISEUX_CASE: row.caseId,
      }),
    );
    const outputs = runs.map((run_) => JSON.parse(run_.output.at(-1)));
    const output = outputs[0];
    if (!outputs.every((candidate) => JSON.stringify(candidate) === JSON.stringify(output))) {
      throw new Error(`nondeterministic ${mode} output for ${row.caseId}`);
    }
    const expectedSageOutput = expectedCases.get(row.caseId);
    cases.push({
      caseId: row.caseId,
      status: "passed",
      samples: runs.length,
      wallNanoseconds: runs.map((run_) => run_.elapsed),
      medianWallNanoseconds: median(runs.map((run_) => run_.elapsed)),
      semanticOutput: output,
      expectedSageOutput,
      sageMatches: JSON.stringify(output) === JSON.stringify(expectedSageOutput),
    });
  }
  modes.push({
    mode,
    status: "passed",
    cases,
  });
}
const semanticModesIdentical =
  JSON.stringify(modes[0].cases.map((row) => row.semanticOutput)) ===
  JSON.stringify(modes[1].cases.map((row) => row.semanticOutput));
if (!semanticModesIdentical) {
  throw new Error("normal and forced-dynamic semantic frames differ");
}

const benchmarkRun = run("", false, 300_000, [benchmarkWorkloadPath]);
const measuredBenchmark = JSON.parse(benchmarkRun.output.at(-1));
const benchmark = {};
for (const [name, row] of Object.entries(measuredBenchmark.results)) {
  benchmark[name] = {
    answer: row.answer,
    outputSha256: sha256(row.answer),
    sageAnswer: sageBenchmark.results[name].answer,
    sageOutputSha256: sageBenchmark.results[name].outputSha256,
    sageOutputMatches:
      row.answer === sageBenchmark.results[name].answer &&
      sha256(row.answer) === sageBenchmark.results[name].outputSha256,
    samples: row.wallNanoseconds.length,
    wallNanoseconds: row.wallNanoseconds,
    medianWallNanoseconds: median(row.wallNanoseconds),
  };
}
if (Object.keys(benchmark).length !== 3) {
  throw new Error(`incomplete benchmark output: ${JSON.stringify(benchmarkRun.output)}`);
}
const expectedBenchmarkPolicy = {
  warmupRuns: 1,
  measuredRuns: 7,
  parentIterations: 20000,
  arithmeticIterations: 1000,
  denominators: [2, 3, 5, 7, 11],
};
if (
  !Object.entries(expectedBenchmarkPolicy).every(
    ([key, value]) => JSON.stringify(sageBenchmark.policy[key]) === JSON.stringify(value),
  ) || Object.keys(sageBenchmark.policy).length !== Object.keys(expectedBenchmarkPolicy).length
) {
  throw new Error("pinned Sage benchmark policy differs from the exact workload");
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
    semanticCaseContract: {
      path: relative(root, caseContractPath),
      bytes: readFileSync(caseContractPath).length,
      sha256: sha256(readFileSync(caseContractPath)),
    },
    semanticProbe: {
      path: relative(root, probePath),
      bytes: readFileSync(probePath).length,
      sha256: sha256(readFileSync(probePath)),
    },
    benchmarkWorkload: {
      path: relative(root, benchmarkWorkloadPath),
      bytes: readFileSync(benchmarkWorkloadPath).length,
      sha256: sha256(readFileSync(benchmarkWorkloadPath)),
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
      ...measuredBenchmark.policy,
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
    semanticModesIdentical,
    exactModeSamplesComplete: modes.every((row) => row.cases.every((case_) => case_.samples === 5)),
    everyCaseMatchesSage: modes.every((row) => row.cases.every((case_) => case_.sageMatches)),
    benchmarkComplete: Object.values(benchmark).every((row) => row.samples === 7),
    benchmarkOutputsMatchSage: Object.values(benchmark).every((row) => row.sageOutputMatches),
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

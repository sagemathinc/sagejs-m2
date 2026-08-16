"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const { createSage } = require("../dist/tools/kernel.js");

const COLD_REPETITIONS = 11;
const WARM_REPETITIONS = 5;
const WARM_LADDER = [1, 10, 100, 1_000];
const SCAN_LADDER = [1, 100, 1_000, 10_000, 47_090];
const DATA_SHA256 =
  "fb8938b43c1a988c70ed1638a31bb86f571a7af363852513e839b4f172b2f108";

function sha256(value) {
  return crypto.createHash("sha256").update(value).digest("hex");
}

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2;
}

function summarize(samples) {
  const med = median(samples);
  return {
    repetitions: samples.length,
    medianMilliseconds: med,
    madMilliseconds: median(samples.map((value) => Math.abs(value - med))),
    minimumMilliseconds: Math.min(...samples),
    maximumMilliseconds: Math.max(...samples),
  };
}

async function timedEvaluate(session, source) {
  const started = performance.now();
  const result = await session.evaluate(source);
  return { milliseconds: performance.now() - started, repr: result.repr };
}

async function measureCold() {
  const samples = [];
  const outputs = [];
  for (let repetition = 0; repetition < COLD_REPETITIONS; repetition += 1) {
    const started = performance.now();
    const session = await createSage({ mode: "python" });
    try {
      const result = await session.evaluate(
        "from sage.databases.conway import ConwayPolynomials\nc = ConwayPolynomials()\n(len(c), len(c.primes()), c[60869, 3])",
      );
      samples.push(performance.now() - started);
      outputs.push(result.repr);
    } finally {
      await session.close();
    }
  }
  assert.equal(new Set(outputs).size, 1);
  assert.equal(outputs[0], "(47090, 10453, (60867, 2, 0, 1))");
  return { ...summarize(samples), outputSha256: sha256(outputs[0]) };
}

async function measureLadders() {
  const session = await createSage({ mode: "python" });
  try {
    await session.evaluate(
      [
        "from sage.databases.conway import ConwayPolynomials",
        "import conway_polynomials",
        "def _conway_warm(count):",
        "    c = ConwayPolynomials()",
        "    keys = [(2, 12), (3, 21), (5, 8), (60869, 3), (109987, 4)]",
        "    total = 0",
        "    for i in range(count):",
        "        coefficients = c[keys[i % len(keys)]]",
        "        total = (total * 1000003 + coefficients[0] + len(coefficients)) % 2147483647",
        "    return count, total",
        "def _conway_scan(limit):",
        "    store = conway_polynomials.database()",
        "    count = 0",
        "    total = 0",
        "    for prime, degrees in store.items():",
        "        for degree, coefficients in degrees.items():",
        "            total = (total * 1000003 + prime * 409 + degree + sum(coefficients)) % 2147483647",
        "            count += 1",
        "            if count == limit:",
        "                return count, total",
        "    return count, total",
        "ConwayPolynomials()",
      ].join("\n"),
    );

    const warm = [];
    for (const count of WARM_LADDER) {
      const samples = [];
      const outputs = [];
      for (let repetition = 0; repetition < WARM_REPETITIONS; repetition += 1) {
        const measured = await timedEvaluate(session, `_conway_warm(${count})`);
        samples.push(measured.milliseconds);
        outputs.push(measured.repr);
      }
      assert.equal(new Set(outputs).size, 1);
      assert.ok(outputs[0].startsWith(`(${count}, `));
      warm.push({
        count,
        ...summarize(samples),
        outputSha256: sha256(outputs[0]),
      });
    }

    const scan = [];
    for (const count of SCAN_LADDER) {
      const samples = [];
      const outputs = [];
      const repetitions = count === 47_090 ? 1 : 3;
      for (let repetition = 0; repetition < repetitions; repetition += 1) {
        const measured = await timedEvaluate(session, `_conway_scan(${count})`);
        samples.push(measured.milliseconds);
        outputs.push(measured.repr);
      }
      assert.equal(new Set(outputs).size, 1);
      assert.ok(outputs[0].startsWith(`(${count}, `));
      scan.push({
        count,
        ...summarize(samples),
        outputSha256: sha256(outputs[0]),
      });
    }
    return { warm, scan };
  } finally {
    await session.close();
  }
}

async function main() {
  const dataPath = path.join(
    __dirname,
    "../src/lib/conway_polynomials/CPimport.txt",
  );
  const data = fs.readFileSync(dataPath);
  assert.equal(sha256(data), DATA_SHA256);

  const cold = await measureCold();
  const ladders = await measureLadders();
  const receipt = {
    artifactKind: "sagejs-m2-conway-benchmark",
    schemaVersion: 1,
    clusterId: "clu-000073",
    runtime: {
      node: process.version,
      platform: process.platform,
      arch: process.arch,
      cpuModel: os.cpus()[0]?.model ?? "unknown",
      logicalCpuCount: os.cpus().length,
      memoryBytes: os.totalmem(),
    },
    package: {
      preferredSourceBytes: data.length,
      preferredSourceSha256: DATA_SHA256,
      nativeDependencies: [],
      networkDependencies: [],
      compressedRuntimeDependencies: [],
    },
    ladders: {
      cold,
      warm: ladders.warm,
      scan: ladders.scan,
    },
    processPeakRssKiB: process.resourceUsage().maxRSS,
    gates: {
      exactColdOutput: true,
      repeatedOutputsStable: true,
      completeScanReached: ladders.scan.at(-1).count === 47_090,
      preferredSourceUnderTwoMiB: data.length < 2 * 1024 * 1024,
      everyCaseUnderSixtySeconds: [
        cold,
        ...ladders.warm,
        ...ladders.scan,
      ].every(({ maximumMilliseconds }) => maximumMilliseconds < 60_000),
      peakRssUnderOneGiB: process.resourceUsage().maxRSS < 1024 * 1024,
    },
  };

  if (process.argv.includes("--check")) {
    for (const [name, passed] of Object.entries(receipt.gates)) {
      assert.equal(passed, true, `benchmark gate failed: ${name}`);
    }
  }
  const outputIndex = process.argv.indexOf("--output");
  const serialized = `${JSON.stringify(receipt, null, 2)}\n`;
  if (outputIndex !== -1) {
    fs.writeFileSync(process.argv[outputIndex + 1], serialized);
  }
  process.stdout.write(serialized);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

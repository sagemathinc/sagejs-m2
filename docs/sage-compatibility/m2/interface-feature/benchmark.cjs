#!/usr/bin/env node
"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const { createSage } = require("../../../../dist/tools/kernel.js");

const repetitions = [1, 10, 100, 1000, 10000];
const samplesPerRung = 5;

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

async function main() {
  const output = process.argv[2];
  if (!output) throw new Error("usage: benchmark.cjs OUTPUT.json");

  const session = await createSage({ mode: "python" });
  const rungs = [];
  try {
    await session.evaluate("m2_benchmark_feature = PythonModule('sys')");
    for (const count of repetitions) {
      const samples = [];
      let lastRepr = null;
      for (let sample = 0; sample < samplesPerRung; sample += 1) {
        const start = performance.now();
        const result = await session.evaluate(
          `[bool(m2_benchmark_feature.is_present()) for _ in range(${count})]`,
        );
        samples.push(Math.round((performance.now() - start) * 1_000_000));
        lastRepr = result.repr;
      }
      const expected = `[${Array(count).fill("True").join(", ")}]`;
      if (lastRepr !== expected) {
        throw new Error(`presence invariant failed at count ${count}`);
      }
      rungs.push({
        repetitions: count,
        samplesNanoseconds: samples,
        medianNanoseconds: median(samples),
        allPresent: true,
      });
    }
  } finally {
    await session.close();
  }

  const invariant = JSON.stringify(
    rungs.map(({ repetitions: count, allPresent }) => ({ count, allPresent })),
  );
  const result = {
    schemaVersion: 1,
    artifactKind: "sagejs-m2-interface-feature-benchmark",
    clusterId: "clu-003998",
    host: "compute-vm",
    platform: `${process.platform}-${process.arch}`,
    nodeVersion: process.version,
    workload: {
      operation: "cached PythonModule('sys').is_present()",
      samplesPerRung,
      rungs,
    },
    invariantSha256: crypto.createHash("sha256").update(invariant).digest("hex"),
    processMaxRssBytes: process.resourceUsage().maxRSS * 1024,
  };
  fs.writeFileSync(path.resolve(output), `${JSON.stringify(result, null, 2)}\n`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

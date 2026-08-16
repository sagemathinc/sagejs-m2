#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const { createSage } = require("../../../dist/tools/kernel.js");

function median(values) {
  const ordered = [...values].sort((left, right) => left - right);
  const middle = Math.floor(ordered.length / 2);
  return ordered.length % 2
    ? ordered[middle]
    : (ordered[middle - 1] + ordered[middle]) / 2;
}

async function main() {
  const outputIndex = process.argv.indexOf("--output");
  if (outputIndex < 0 || !process.argv[outputIndex + 1]) {
    throw new Error("usage: benchmark-arrow.cjs --output PATH");
  }
  const outputPath = path.resolve(process.argv[outputIndex + 1]);
  const session = await createSage();
  const sizes = [1, 10, 100, 1000];
  const repetitions = 7;
  const measurements = [];
  try {
    await session.evaluate(
      [
        "def m2_arrow_batch(n):",
        "    return [arrow((i,i+1),(i+2,i+3),width=2)",
        "            for i in range(n)]",
      ].join("\n"),
    );
    await session.evaluate("len(m2_arrow_batch(10))");
    for (const size of sizes) {
      const samples = [];
      for (let repetition = 0; repetition < repetitions; repetition += 1) {
        const started = process.hrtime.bigint();
        const result = await session.evaluate(`len(m2_arrow_batch(${size}))`);
        const elapsed = Number(process.hrtime.bigint() - started);
        if (result.repr !== String(size)) {
          throw new Error(`unexpected Arrow benchmark result at size ${size}`);
        }
        samples.push(elapsed);
      }
      measurements.push({
        size,
        repetitions,
        nanoseconds: samples,
        minimumNanoseconds: Math.min(...samples),
        medianNanoseconds: median(samples),
        maximumNanoseconds: Math.max(...samples),
      });
    }
  } finally {
    await session.close();
  }
  const receipt = {
    schemaVersion: 1,
    artifactKind: "sagejs-m2-arrow-benchmark",
    clusterId: "clu-000876",
    runtime: "sagejs-node",
    host: {
      platform: process.platform,
      architecture: process.arch,
      node: process.version,
      cpuModel: os.cpus()[0]?.model ?? "unknown",
      logicalCpus: os.cpus().length,
    },
    policy: {
      sizes,
      repetitions,
      warmup: "one size-10 call after defining the function",
      timingBoundary: "session.evaluate round trip with a warm persistent kernel",
      statistic: "minimum/median/maximum wall nanoseconds",
    },
    measurements,
  };
  fs.mkdirSync(path.dirname(outputPath), { recursive: true });
  fs.writeFileSync(outputPath, `${JSON.stringify(receipt, null, 2)}\n`);
  process.stdout.write(`Sage.js Arrow benchmark written to ${outputPath}\n`);
}

main().catch((error) => {
  process.stderr.write(`${error.stack || error}\n`);
  process.exitCode = 1;
});

#!/usr/bin/env node
"use strict";

const fs = require("node:fs");
const os = require("node:os");
const { performance } = require("node:perf_hooks");

const { createSage } = require("../../../../../dist/tools/kernel.js");

async function main() {
  const outputIndex = process.argv.indexOf("--output");
  if (outputIndex < 0 || !process.argv[outputIndex + 1]) {
    throw new Error("usage: benchmark-sagejs.cjs --output PATH");
  }
  const session = await createSage();
  const results = [];
  try {
    await session.evaluate("x=var('x')");
    for (const samples of [10, 100, 1000, 10000]) {
      const timings = [];
      let checksum = null;
      for (let repeat = 0; repeat < 7; repeat += 1) {
        const started = performance.now();
        const evaluated = await session.evaluate(
          [
            `f,r=setup_for_eval_on_grid(sin(x)+x^2,[(x,-1,1)],plot_points=${samples})`,
            "xmin,xmax,step=r[0]",
            `sum(f(xmin+k*step) for k in range(${samples}))`,
          ].join("\n"),
        );
        timings.push(Math.round((performance.now() - started) * 1e6));
        checksum = Number(evaluated.repr);
      }
      const ordered = [...timings].sort((left, right) => left - right);
      results.push({
        samples,
        nanoseconds: timings,
        medianNanoseconds: ordered[Math.floor(ordered.length / 2)],
        checksum,
      });
    }
  } finally {
    await session.close();
  }
  const document = {
    schemaVersion: 1,
    artifactKind: "sagejs-m2-benchmark",
    clusterId: "clu-001307",
    implementation: "Sage.js persistent kernel session",
    timingBoundary: "session.evaluate round trip, setup_for_eval_on_grid, and all numeric calls",
    node: process.version,
    cpu: os.cpus()[0]?.model ?? "unknown",
    logicalCpuCount: os.cpus().length,
    totalMemoryBytes: os.totalmem(),
    results,
  };
  fs.writeFileSync(
    process.argv[outputIndex + 1],
    `${JSON.stringify(document, null, 2)}\n`,
  );
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

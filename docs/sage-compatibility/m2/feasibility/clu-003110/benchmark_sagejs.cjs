#!/usr/bin/env node
"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const HERE = __dirname;
const REPO = path.resolve(HERE, "../../../../..");
const OUTPUT = process.argv[2] ?? path.join(HERE, "sagejs-benchmark.json");
const sha256 = (value) => crypto.createHash("sha256").update(value).digest("hex");
const literal = (values) => `[${values.join(",")}]`;
const transposeEntries = Array.from({ length: 64 * 96 }, (_, index) => ((index * 17 + 3) % 101) - 50);
const charpolyEntries = Array.from({ length: 16 * 16 }, (_, index) => ((index * 37 + 11) % 101) - 50);
const smithEntries = Array.from({ length: 10 * 12 }, (_, index) => ((index * 29 + 7) % 43) - 21);
const inverseEntries = Array.from({ length: 16 * 16 }, (_, index) => {
  const row = Math.floor(index / 16);
  const column = index % 16;
  return row === column || column === row + 1 ? 1 : 0;
});
const CASES = {
  "transpose-64x96": `A=matrix(ZZ,64,96,${literal(transposeEntries)}); A.transpose().list()`,
  "charpoly-16x16": `A=matrix(ZZ,16,16,${literal(charpolyEntries)}); A.charpoly(algorithm='flint').list()`,
  "smith-10x12": `A=matrix(ZZ,10,12,${literal(smithEntries)}); D,U,V=A.smith_form(); (D.diagonal(),U*A*V==D)`,
  "inverse-unit-16x16": `A=matrix(ZZ,16,16,${literal(inverseEntries)}); B=A.inverse_of_unit(); (B.list(),B.base_ring())`,
};

function median(values) {
  const sorted = [...values].sort((left, right) => left - right);
  return sorted[Math.floor(sorted.length / 2)];
}

async function main() {
  const { createSage } = require(path.join(REPO, "dist/tools/kernel.js"));
  const session = await createSage();
  try {
    const results = [];
    for (const [caseId, source] of Object.entries(CASES)) {
      await session.evaluate(source);
      const samples = [];
      let answer;
      for (let index = 0; index < 7; index += 1) {
        answer = await session.evaluate(source);
        samples.push(Math.round(answer.durationMs * 1e6));
      }
      results.push({
        caseId,
        warmupRuns: 1,
        measuredRuns: 7,
        wallNanoseconds: samples,
        medianWallNanoseconds: median(samples),
        outputSha256: sha256(answer.repr),
      });
    }
    const result = {
      schemaVersion: 1,
      artifactKind: "sagejs-m2-clu-003110-sagejs-benchmark",
      clusterId: "clu-003110",
      target: {
        sagejsCommit: execFileSync("git", ["rev-parse", "HEAD^{commit}"], { cwd: REPO, encoding: "utf8" }).trim(),
        node: process.version,
      },
      host: { hostname: os.hostname(), machine: os.arch(), logicalCpus: os.cpus().length, cpuModel: os.cpus()[0].model },
      policy: {
        scope: "session evaluation of construction plus one public operation",
        performanceClaim: "calibration-only; compilation/evaluation overhead is included and no Sage speed ratio is inferred",
      },
      results,
      resourceObservation: process.resourceUsage(),
    };
    fs.writeFileSync(OUTPUT, `${JSON.stringify(result, null, 2)}\n`);
  } finally {
    await session.close();
  }
}

main().catch((error) => { console.error(error); process.exitCode = 1; });

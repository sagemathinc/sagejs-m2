#!/usr/bin/env node
"use strict";

const crypto = require("node:crypto");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { performance } = require("node:perf_hooks");

const { createSage } = require("../../../../../dist/tools/kernel.js");

const CASES = [
  {
    id: "runtime-control",
    source: "len([1, 2, 3])",
    expectedStatus: "passed",
    expectedRepr: "3",
  },
  {
    id: "canonical-import",
    source: "from sage.databases.conway import ConwayPolynomials",
    expectedStatus: "error",
  },
  {
    id: "upstream-data-import",
    source: "import conway_polynomials",
    expectedStatus: "error",
  },
  {
    id: "historical-facade-name",
    source: "ConwayPolynomials",
    expectedStatus: "error",
  },
];
const TIMEOUT_MILLISECONDS = 10_000;

function digest(value) {
  return crypto
    .createHash("sha256")
    .update(JSON.stringify(value))
    .digest("hex");
}

function git(args) {
  return execFileSync("git", args, { encoding: "utf8" }).trim();
}

async function withTimeout(promise, milliseconds) {
  let timeout;
  try {
    return await Promise.race([
      promise,
      new Promise((_, reject) => {
        timeout = setTimeout(
          () => reject(new Error(`case exceeded ${milliseconds}ms cap`)),
          milliseconds,
        );
      }),
    ]);
  } finally {
    clearTimeout(timeout);
  }
}

async function runCase(specification) {
  const session = await createSage({ mode: "python" });
  const rssBefore = process.memoryUsage().rss;
  const start = performance.now();
  let observation;
  try {
    const result = await withTimeout(
      session.evaluate(specification.source),
      TIMEOUT_MILLISECONDS,
    );
    observation = { status: "passed", repr: result.repr, error: null };
  } catch (error) {
    observation = {
      status: "error",
      repr: null,
      error: {
        name: error?.name ?? "Error",
        message: String(error?.message ?? error),
      },
    };
  } finally {
    await session.close();
  }
  if (observation.status !== specification.expectedStatus) {
    throw new Error(`${specification.id} had unexpected status`);
  }
  if (
    specification.expectedRepr !== undefined &&
    observation.repr !== specification.expectedRepr
  ) {
    throw new Error(`${specification.id} had unexpected repr`);
  }
  return {
    id: specification.id,
    sourceSha256: digest(specification.source),
    wallNanoseconds: Math.round((performance.now() - start) * 1_000_000),
    rssBytesBefore: rssBefore,
    rssBytesAfter: process.memoryUsage().rss,
    observation,
    observationSha256: digest(observation),
  };
}

async function main() {
  const output = process.argv[2];
  if (!output) throw new Error("usage: measure_sagejs.cjs OUTPUT.json");
  const sourceFiles = git(["ls-files", "--", "src", "packages"])
    .split("\n")
    .filter(Boolean);
  const conwayFiles = sourceFiles.filter((filename) =>
    /conway|CPimport/i.test(filename),
  );
  const symbolFiles = [];
  try {
    symbolFiles.push(
      ...git([
        "grep",
        "-l",
        "-e",
        "ConwayPolynomials",
        "--",
        "src",
        "packages",
      ])
        .split("\n")
        .filter(Boolean),
    );
  } catch (error) {
    if (error.status !== 1) throw error;
  }
  const cases = [];
  for (const specification of CASES) cases.push(await runCase(specification));
  const result = {
    schemaVersion: 1,
    artifactKind: "sagejs-conway-current-gap-measurement",
    clusterId: "clu-000073",
    runtime: {
      nodeVersion: process.version,
      platform: process.platform,
      architecture: process.arch,
      gitCommit: git(["rev-parse", "HEAD"]),
    },
    caps: {
      caseCount: CASES.length,
      caseTimeoutMilliseconds: TIMEOUT_MILLISECONDS,
    },
    inventory: {
      trackedSourceFileCount: sourceFiles.length,
      conwayDataOrModuleFiles: conwayFiles,
      conwayPolynomialsSymbolFiles: symbolFiles,
    },
    cases,
    processMaximumResidentSetBytes: process.resourceUsage().maxRSS * 1024,
    gates: {
      controlPassed: cases[0].observation.status === "passed",
      canonicalImportAbsent: cases[1].observation.status === "error",
      upstreamDataPackageAbsent: cases[2].observation.status === "error",
      facadeNameAbsent: cases[3].observation.status === "error",
      noTrackedImplementationOrData:
        conwayFiles.length === 0 && symbolFiles.length === 0,
    },
  };
  if (!Object.values(result.gates).every(Boolean)) {
    throw new Error("current Sage.js gap gate failed");
  }
  fs.writeFileSync(path.resolve(output), `${JSON.stringify(result, null, 2)}\n`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

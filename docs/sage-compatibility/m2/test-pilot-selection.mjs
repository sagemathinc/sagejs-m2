#!/usr/bin/env node

import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const directory = dirname(fileURLToPath(import.meta.url));
const generator = resolve(directory, "generate-pilot-selection.mjs");
const selectionPath = resolve(directory, "pilot-selection.json");

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function run(args, expectedStatus = 0) {
  const result = spawnSync(process.execPath, [generator, ...args], {
    encoding: "utf8",
  });
  assert(
    result.status === expectedStatus,
    `generator status ${result.status}, expected ${expectedStatus}: ${result.stderr}`,
  );
  return result;
}

run(["--check"]);
const selection = JSON.parse(readFileSync(selectionPath, "utf8"));
assert(selection.clusters.length === 50, "selection must contain 50 clusters");
assert(
  new Set(selection.clusters.map((row) => row.clusterId)).size === 50,
  "cluster IDs must be unique",
);
assert(
  Object.keys(selection.counts.portfolioSelections).length === 23,
  "all 23 portfolios must be selected",
);
assert(
  Object.values(selection.counts.portfolioSelections).reduce(
    (sum, count) => sum + count,
    0,
  ) === 50,
  "portfolio selection counts must sum to 50",
);
assert(
  selection.counts.selectionStrata.breadth === 23 &&
    selection.counts.selectionStrata["risk-trace"] === 23 &&
    selection.counts.selectionStrata["long-pole-boundary"] === 4,
  "selection strata must be 23/23/4",
);
assert(
  ["gap", "maxima", "pari", "singular"].every(
    (provider) =>
      selection.counts.historicalProviderClusterCoverage[provider] > 0,
  ),
  "the pilot must cover all four historical providers",
);
for (const cluster of selection.clusters) {
  assert(
    cluster.representativeOperations.length >= 1 &&
      cluster.representativeOperations.length <= 5,
    `${cluster.clusterId}: invalid representative-operation count`,
  );
  assert(
    JSON.stringify(cluster.modules) ===
      JSON.stringify([...cluster.modules].sort()),
    `${cluster.clusterId}: modules are not sorted`,
  );
}

const temporary = mkdtempSync(resolve(tmpdir(), "sagejs-m2-selection-"));
try {
  const tampered = resolve(temporary, "pilot-selection.json");
  const changed = structuredClone(selection);
  changed.clusters[0].title = "tampered";
  writeFileSync(tampered, `${JSON.stringify(changed, null, 2)}\n`);
  const result = spawnSync(
    process.execPath,
    [generator, "--check", "--output", tampered],
    { encoding: "utf8" },
  );
  assert(result.status !== 0, "--check must reject a tampered selection");
} finally {
  rmSync(temporary, { recursive: true });
}

process.stdout.write("M2 pilot selection tests passed.\n");


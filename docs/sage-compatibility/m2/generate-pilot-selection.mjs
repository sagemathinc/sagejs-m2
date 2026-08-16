#!/usr/bin/env node

import { createHash } from "node:crypto";
import {
  existsSync,
  readFileSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

const SCRIPT_DIR = dirname(fileURLToPath(import.meta.url));
const DEFAULT_ROOT = resolve(SCRIPT_DIR, "../../..");
const DEFAULT_OUTPUT = resolve(SCRIPT_DIR, "pilot-selection.json");
const M1_CLOSURE_SHA256 =
  "43c9ba9e8ab54c37598f57444269afb0989e1f3de1876ea8c269d7d619b023f9";
const CLUSTER_MANIFEST_SHA256 =
  "de8600a3ee38de288277cb000c930deef487ca79f832c3aaa46f3797af77c950";
const BACKEND_MANIFEST_SHA256 =
  "bf44c62e4e033ce18c219ee4e4cc6aa67c897a2c1b15c49973356d9fa253e78a";
const CAPABILITY_LEDGER_SHA256 =
  "f6ab0b5350106047f93e00d4c813cb723040740c77a9d13e3c779236f3a9e60a";
const SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const SAGEJS_IMPLEMENTATION_BASE =
  "e4018fd70bf2b9549b826e20d825e08bf43dafe5";
const HISTORICAL_PROVIDERS = new Set(["gap", "maxima", "pari", "singular"]);
const LONG_POLE_PORTFOLIOS = new Set([
  "commutative-algebra",
  "fields-valuations",
  "groups-representations",
  "symbolics-calculus",
]);
const SELECTION_SEED = "sagejs-m2-pilot-v1-sage-10.9";

function parseArgs(argv) {
  const args = {
    check: false,
    output: DEFAULT_OUTPUT,
    root: DEFAULT_ROOT,
  };
  for (let index = 0; index < argv.length; index += 1) {
    const value = argv[index];
    if (value === "--check") {
      args.check = true;
    } else if (value === "--output") {
      args.output = resolve(argv[++index]);
    } else if (value === "--repo-root") {
      args.root = resolve(argv[++index]);
    } else {
      throw new Error(`unknown argument: ${value}`);
    }
  }
  return args;
}

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function receipt(root, path) {
  const bytes = readFileSync(path);
  return {
    path: relative(root, path).replaceAll("\\", "/"),
    bytes: bytes.length,
    sha256: sha256(bytes),
  };
}

function loadJson(path) {
  return JSON.parse(readFileSync(path, "utf8"));
}

function loadJsonlArtifacts(directory, manifest, prefix) {
  const records = [];
  const artifacts = manifest.artifacts
    .filter((artifact) => artifact.name.startsWith(prefix))
    .sort((left, right) => left.name.localeCompare(right.name));
  if (artifacts.length === 0) {
    throw new Error(`manifest has no ${prefix} artifacts`);
  }
  for (const artifact of artifacts) {
    const path = resolve(directory, artifact.name);
    const compressed = readFileSync(path);
    if (compressed.length !== artifact.compressedBytes) {
      throw new Error(`${artifact.name}: compressed byte count mismatch`);
    }
    if (sha256(compressed) !== artifact.compressedSha256) {
      throw new Error(`${artifact.name}: compressed SHA-256 mismatch`);
    }
    const uncompressed = gunzipSync(compressed);
    if (uncompressed.length !== artifact.uncompressedBytes) {
      throw new Error(`${artifact.name}: uncompressed byte count mismatch`);
    }
    if (sha256(uncompressed) !== artifact.uncompressedSha256) {
      throw new Error(`${artifact.name}: uncompressed SHA-256 mismatch`);
    }
    const lines = uncompressed
      .toString("utf8")
      .split("\n")
      .filter((line) => line.length > 0);
    if (lines.length !== artifact.rows) {
      throw new Error(`${artifact.name}: row count mismatch`);
    }
    records.push(...lines.map((line) => JSON.parse(line)));
  }
  return records;
}

function compareTuples(left, right) {
  for (let index = 0; index < left.length; index += 1) {
    if (left[index] < right[index]) return -1;
    if (left[index] > right[index]) return 1;
  }
  return 0;
}

function stableRank(label, clusterId) {
  return sha256(Buffer.from(`${SELECTION_SEED}\0${label}\0${clusterId}`));
}

function sumProviders(moduleSummaries, modules) {
  const providers = {};
  for (const module of modules) {
    const summary = moduleSummaries.get(module);
    if (!summary) continue;
    for (const [provider, count] of Object.entries(summary.providers)) {
      providers[provider] = (providers[provider] ?? 0) + count;
    }
  }
  return Object.fromEntries(
    Object.entries(providers).sort(([left], [right]) =>
      left.localeCompare(right),
    ),
  );
}

function sumMatching(providers, predicate) {
  return Object.entries(providers)
    .filter(([provider]) => predicate(provider))
    .reduce((total, [, count]) => total + count, 0);
}

function describeCluster(cluster, operationsById, moduleSummaries, edgeIndex) {
  const operations = cluster.operationIds.map((id) => {
    const operation = operationsById.get(id);
    if (!operation) throw new Error(`${cluster.id}: unknown operation ${id}`);
    return operation;
  });
  const modules = [...new Set(operations.map((row) => row.module).filter(Boolean))]
    .sort();
  const providers = sumProviders(moduleSummaries, modules);
  const historicalProviderClues = Object.fromEntries(
    Object.entries(providers).filter(([provider]) =>
      HISTORICAL_PROVIDERS.has(provider),
    ),
  );
  const focusedProviderClues = Object.fromEntries(
    Object.entries(providers).filter(
      ([provider]) => !HISTORICAL_PROVIDERS.has(provider),
    ),
  );
  const operationKinds = {};
  for (const operation of operations) {
    operationKinds[operation.kind] = (operationKinds[operation.kind] ?? 0) + 1;
  }
  const representativeOperations = [...operations]
    .sort((left, right) => {
      const leftKind = left.kind === "public-symbol" ? 0 : 1;
      const rightKind = right.kind === "public-symbol" ? 0 : 1;
      return (
        leftKind - rightKind ||
        (left.publicName ?? left.doctestName ?? left.id).localeCompare(
          right.publicName ?? right.doctestName ?? right.id,
        ) ||
        left.id.localeCompare(right.id)
      );
    })
    .slice(0, 5)
    .map((operation) => ({
      id: operation.id,
      kind: operation.kind,
      module: operation.module,
      name: operation.publicName ?? operation.doctestName,
      objectType: operation.objectType,
      owner: operation.owner,
    }));
  const dependency = edgeIndex.get(cluster.id) ?? { incoming: [], outgoing: [] };
  return {
    cluster,
    dependency,
    focusedProviderClues,
    historicalProviderClues,
    historicalTotal: sumMatching(providers, (provider) =>
      HISTORICAL_PROVIDERS.has(provider),
    ),
    focusedTotal: sumMatching(
      providers,
      (provider) => !HISTORICAL_PROVIDERS.has(provider),
    ),
    modules,
    operationKinds: Object.fromEntries(
      Object.entries(operationKinds).sort(([left], [right]) =>
        left.localeCompare(right),
      ),
    ),
    representativeOperations,
  };
}

function riskTuple(candidate) {
  const dependencyCount =
    candidate.dependency.incoming.length + candidate.dependency.outgoing.length;
  return [
    candidate.historicalTotal > 0 ? 0 : 1,
    -candidate.historicalTotal,
    dependencyCount > 0 ? 0 : 1,
    -dependencyCount,
    -candidate.focusedTotal,
    candidate.cluster.sizeException ? 0 : 1,
    stableRank("risk", candidate.cluster.id),
  ];
}

function breadthTuple(candidate) {
  const operationCount = candidate.cluster.operationIds.length;
  const inNormalSize = operationCount >= 5 && operationCount <= 30;
  const kindDiversity = Object.keys(candidate.operationKinds).length;
  return [
    candidate.historicalTotal === 0 ? 0 : 1,
    candidate.cluster.sizeException ? 1 : 0,
    inNormalSize ? 0 : 1,
    -kindDiversity,
    Math.abs(operationCount - 15),
    Math.abs(candidate.modules.length - 1),
    stableRank("breadth", candidate.cluster.id),
  ];
}

function longPoleTuple(candidate) {
  const dependencyCount =
    candidate.dependency.incoming.length + candidate.dependency.outgoing.length;
  return [
    dependencyCount > 0 ? 0 : 1,
    -dependencyCount,
    candidate.historicalTotal > 0 ? 0 : 1,
    -candidate.historicalTotal,
    -candidate.modules.length,
    -candidate.cluster.operationIds.length,
    stableRank("long-pole", candidate.cluster.id),
  ];
}

function choose(candidates, selected, tuple) {
  const available = candidates.filter(
    (candidate) => !selected.has(candidate.cluster.id),
  );
  if (available.length === 0) throw new Error("selection pool is empty");
  available.sort((left, right) => compareTuples(tuple(left), tuple(right)));
  const choice = available[0];
  selected.add(choice.cluster.id);
  return choice;
}

function publicCandidate(candidate, stratum) {
  return {
    clusterId: candidate.cluster.id,
    portfolioId: candidate.cluster.portfolioId,
    title: candidate.cluster.title,
    selectionStratum: stratum,
    operationCount: candidate.cluster.operationIds.length,
    occurrenceCount: candidate.cluster.occurrenceIds.length,
    operationKinds: candidate.operationKinds,
    modules: candidate.modules,
    sizeException: candidate.cluster.sizeException ?? null,
    historicalProviderClues: candidate.historicalProviderClues,
    focusedProviderClues: candidate.focusedProviderClues,
    dependencyEdges: candidate.dependency,
    representativeOperations: candidate.representativeOperations,
    m2ExitRequirement:
      "accepted implementation receipts or a reviewed bounded-feasibility result",
  };
}

function generate(root) {
  const compatibility = resolve(root, "docs/sage-compatibility");
  const clusterDirectory = resolve(
    compatibility,
    "generated/sage-10.9/clusters",
  );
  const backendDirectory = resolve(
    compatibility,
    "generated/sage-10.9/backend-attribution",
  );
  const clusterManifestPath = resolve(clusterDirectory, "manifest.json");
  const backendManifestPath = resolve(backendDirectory, "manifest.json");
  const ledgerPath = resolve(compatibility, "capability-ledger.seed.json");
  const closurePath = resolve(compatibility, "m1-closure.json");
  for (const path of [
    clusterManifestPath,
    backendManifestPath,
    ledgerPath,
    closurePath,
  ]) {
    if (!existsSync(path)) throw new Error(`missing input: ${path}`);
  }
  const clusterManifest = loadJson(clusterManifestPath);
  const backendManifest = loadJson(backendManifestPath);
  const ledger = loadJson(ledgerPath);
  for (const [label, path, expected] of [
    ["M1 closure", closurePath, M1_CLOSURE_SHA256],
    ["cluster manifest", clusterManifestPath, CLUSTER_MANIFEST_SHA256],
    ["backend attribution manifest", backendManifestPath, BACKEND_MANIFEST_SHA256],
    ["capability ledger", ledgerPath, CAPABILITY_LEDGER_SHA256],
  ]) {
    if (receipt(root, path).sha256 !== expected) {
      throw new Error(`${label} SHA-256 differs from the accepted authority`);
    }
  }
  if (clusterManifest.gates.m1ClusterGatePassed !== true) {
    throw new Error("M1 cluster gate is not passed");
  }
  const operations = loadJsonlArtifacts(
    clusterDirectory,
    clusterManifest,
    "canonical-operations-",
  );
  const clusters = loadJsonlArtifacts(
    clusterDirectory,
    clusterManifest,
    "reviewed-clusters-",
  );
  const edges = loadJsonlArtifacts(
    clusterDirectory,
    clusterManifest,
    "hard-dependency-edges-",
  );
  const moduleSummaries = loadJsonlArtifacts(
    backendDirectory,
    backendManifest,
    "summary-by-module",
  );
  if (operations.length !== 103344 || clusters.length !== 5893) {
    throw new Error("M1 operation or reviewed-cluster count drifted");
  }
  const operationsById = new Map(operations.map((row) => [row.id, row]));
  if (operationsById.size !== operations.length) {
    throw new Error("duplicate canonical operation ID");
  }
  const summariesByModule = new Map(
    moduleSummaries.map((row) => [row.module, row]),
  );
  const edgeIndex = new Map();
  for (const edge of edges) {
    for (const [clusterId, direction] of [
      [edge.from, "outgoing"],
      [edge.to, "incoming"],
    ]) {
      const indexed = edgeIndex.get(clusterId) ?? { incoming: [], outgoing: [] };
      indexed[direction].push({
        from: edge.from,
        to: edge.to,
        type: edge.type,
        contract: edge.contract,
      });
      indexed[direction].sort((left, right) =>
        `${left.from}\0${left.to}\0${left.type}`.localeCompare(
          `${right.from}\0${right.to}\0${right.type}`,
        ),
      );
      edgeIndex.set(clusterId, indexed);
    }
  }
  const candidates = clusters.map((cluster) =>
    describeCluster(cluster, operationsById, summariesByModule, edgeIndex),
  );
  const selected = new Set();
  const records = [];
  const portfolioCounts = {};
  for (const portfolio of ledger.records) {
    const pool = candidates.filter(
      (candidate) => candidate.cluster.portfolioId === portfolio.id,
    );
    if (pool.length < 2) {
      throw new Error(`${portfolio.id}: fewer than two reviewed clusters`);
    }
    records.push(publicCandidate(choose(pool, selected, riskTuple), "risk-trace"));
    records.push(publicCandidate(choose(pool, selected, breadthTuple), "breadth"));
    if (LONG_POLE_PORTFOLIOS.has(portfolio.id)) {
      records.push(
        publicCandidate(
          choose(pool, selected, longPoleTuple),
          "long-pole-boundary",
        ),
      );
    }
    portfolioCounts[portfolio.id] = LONG_POLE_PORTFOLIOS.has(portfolio.id)
      ? 3
      : 2;
  }
  records.sort((left, right) =>
    left.portfolioId.localeCompare(right.portfolioId) ||
    left.selectionStratum.localeCompare(right.selectionStratum) ||
    left.clusterId.localeCompare(right.clusterId),
  );
  if (records.length !== 50 || selected.size !== 50) {
    throw new Error(`expected 50 unique pilot clusters, got ${selected.size}`);
  }
  const stratumCounts = {};
  const historicalProviderCoverage = {};
  const focusedProviderCoverage = {};
  for (const record of records) {
    stratumCounts[record.selectionStratum] =
      (stratumCounts[record.selectionStratum] ?? 0) + 1;
    for (const provider of Object.keys(record.historicalProviderClues)) {
      historicalProviderCoverage[provider] =
        (historicalProviderCoverage[provider] ?? 0) + 1;
    }
    for (const provider of Object.keys(record.focusedProviderClues)) {
      focusedProviderCoverage[provider] =
        (focusedProviderCoverage[provider] ?? 0) + 1;
    }
  }
  return {
    schemaVersion: 1,
    selectionPolicyVersion: "m2-pilot-balanced-portfolios-v1",
    target: {
      sageVersion: "10.9",
      sageCommit: SAGE_COMMIT,
      sageJsImplementationBase: SAGEJS_IMPLEMENTATION_BASE,
      m1ClosureSha256: M1_CLOSURE_SHA256,
    },
    inputReceipts: {
      clusterManifest: receipt(root, clusterManifestPath),
      backendAttributionManifest: receipt(root, backendManifestPath),
      capabilityLedger: receipt(root, ledgerPath),
      m1Closure: receipt(root, closurePath),
    },
    policy: {
      seed: SELECTION_SEED,
      portfolioRule: "two clusters per portfolio",
      longPoleRule:
        "one additional boundary cluster for commutative algebra, fields/valuations, groups/representations, and symbolics/calculus",
      riskRule:
        "prefer historical-backend clues, then reviewed dependency endpoints and focused-provider clues",
      breadthRule:
        "prefer no historical-backend clue, reviewed 5-30-operation boundaries, mixed evidence kinds, and source-local ownership",
      noCompatibilityInference: true,
    },
    counts: {
      selectedClusters: records.length,
      portfolios: ledger.records.length,
      longPolePortfolios: LONG_POLE_PORTFOLIOS.size,
      portfolioSelections: portfolioCounts,
      selectionStrata: Object.fromEntries(
        Object.entries(stratumCounts).sort(([left], [right]) =>
          left.localeCompare(right),
        ),
      ),
      historicalProviderClusterCoverage: Object.fromEntries(
        Object.entries(historicalProviderCoverage).sort(([left], [right]) =>
          left.localeCompare(right),
        ),
      ),
      focusedProviderClusterCoverage: Object.fromEntries(
        Object.entries(focusedProviderCoverage).sort(([left], [right]) =>
          left.localeCompare(right),
        ),
      ),
    },
    clusters: records,
  };
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  const generated = `${JSON.stringify(generate(args.root), null, 2)}\n`;
  if (args.check) {
    if (!existsSync(args.output)) throw new Error(`missing output: ${args.output}`);
    const existing = readFileSync(args.output, "utf8");
    if (existing !== generated) throw new Error("pilot selection differs");
    process.stdout.write(`pilot selection is current: ${args.output}\n`);
    return;
  }
  writeFileSync(args.output, generated);
  const stats = statSync(args.output);
  process.stdout.write(
    `wrote 50 pilot clusters to ${args.output} (${stats.size} bytes)\n`,
  );
}

main();

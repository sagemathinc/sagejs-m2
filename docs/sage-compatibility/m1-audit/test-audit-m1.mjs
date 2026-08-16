#!/usr/bin/env node

import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { gzipSync, gunzipSync } from "node:zlib";

const here = dirname(fileURLToPath(import.meta.url));
const tool = join(here, "audit-m1.mjs");
const planId = "sagejs-m1-audit-v1";
const sageCommit = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const createdAt = "2026-08-16T00:00:00.000Z";
const censusIds = ["reference-areas", "packages"];
const sampleIds = [
  "documented-module-source-links",
  "source-records-and-classifications",
  "flattened-public-symbol-facts",
  "flattened-namespace-export-facts",
  "native-parsed-doctest-examples-and-metadata",
  "generated-fact-to-cluster-assignments",
];

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function json(path, value) {
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`);
}

function jsonl(path, values) {
  writeFileSync(path, values.map((value) => `${JSON.stringify(value)}\n`).join(""));
}

function manifestEntry(path, name, rows) {
  const bytes = readFileSync(path);
  return { name, rows, bytes: bytes.byteLength, sha256: sha256(bytes) };
}

function gzipManifestEntry(path, name, rows) {
  const bytes = readFileSync(path);
  const decoded = gunzipSync(bytes);
  return {
    name,
    rows,
    bytes: bytes.byteLength,
    sha256: sha256(bytes),
    uncompressedBytes: decoded.byteLength,
    uncompressedSha256: sha256(decoded),
  };
}

function syntheticPlan(path) {
  json(path, {
    schemaVersion: 1,
    planId,
    target: { sageVersion: "10.9", sageCommit },
    riskSupplements: { strata: ["synthetic-risk-strata"] },
    exactFrameReconciliations: Array.from({ length: 7 }, (_, index) => ({ id: `frame-${index}`, acceptance: "synthetic exact frame" })),
    sample: {
      familywiseConfidence: 0.95,
      populations: 8,
      bonferroniAlphaPerPopulation: 1 / 160,
      maximumRecordsPerNonCensusPopulation: 505,
      materialErrorAcceptance: "exact one-sided Clopper-Pearson upper confidence bound below 0.01 in every population",
      minorFieldErrorAcceptance: "exact one-sided Clopper-Pearson upper confidence bound below 0.03 in every population",
      zeroDefectMaterialUpperBoundAt505: 0.009999518,
      censusPopulations: censusIds,
      samplePopulations: sampleIds,
    },
  });
}

function source(artifact, prefix) {
  return {
    artifact,
    expectedRecords: 600,
    identity: { prefix, fields: [{ scope: "row", pointer: "/id" }] },
    payload: "row",
  };
}

function syntheticAdapters(path, options = {}) {
  const populations = [...censusIds, ...sampleIds].map((id) => ({
    id,
    selection: censusIds.includes(id) ? "census" : "sample",
    authority: "authoritative",
    authorityScope: "synthetic exact accounting frame",
    source: source("generated.jsonl", id),
  }));
  const frameReconciliations = Array.from({ length: 7 }, (_, index) => ({
    id: `frame-${index}`,
    contractAcceptance: "synthetic exact frame",
    generated: source("generated.jsonl", `frame-${index}`),
    independent: source("independent.jsonl", `frame-${index}`),
    comparison: { mode: "identity-and-selected-payload", payloadFields: [{ scope: "row", pointer: "/class" }] },
    allowedReasonCodes: ["predeclared-benign-difference"],
    allowedReasonCodesByDifferenceKind: {
      addition: ["predeclared-benign-difference"],
      omission: ["predeclared-benign-difference"],
      "payload-mismatch": ["predeclared-benign-difference"],
    },
    differenceSeverity: "critical",
  }));
  json(path, {
    schemaVersion: 1,
    planId,
    manifest: { file: "manifest.json", schemaVersion: 1, generatorVersion: 1, verifyAllArtifacts: true },
    artifactContracts: [
      { name: "generated.jsonl", format: "jsonl" },
      { name: "independent.jsonl", format: "jsonl" },
    ],
    populations,
    frameReconciliations,
    reviewers: [{ id: "synthetic-independent-reviewer", excludedPopulationIds: [] }],
    riskStrataCoverage: [{
      planStratum: "synthetic-risk-strata",
      status: "ready",
      mappings: [{ populationId: sampleIds[0], stratumId: "class" }],
    }],
    riskSupplements: [{ populationId: sampleIds[0], strata: [{ id: "class", scope: "row", pointer: "/class" }] }],
    ...options,
  });
}

function typedOmissionAdapters(path, originalAdapters, mutate = () => {}) {
  const value = JSON.parse(readFileSync(originalAdapters));
  for (const frame of value.frameReconciliations) {
    frame.independent.expectedRecords = 601;
    frame.allowedReasonCodes.push("alternate-benign-difference");
    frame.allowedReasonCodesByDifferenceKind.omission.push("alternate-benign-difference");
    frame.predeclaredTypedDifferences = {
      expectedRecords: 1,
      independentRecordPointer: "/reasonCode",
      differenceKind: "omission",
      authorityScope: "synthetic independently typed omission",
      reasonCodeCounts: { "predeclared-benign-difference": 1 },
      acceptanceClasses: { "predeclared-benign-difference": "synthetic-benign" },
    };
  }
  mutate(value);
  json(path, value);
}

function syntheticSnapshot(root, { duplicate = false, omission = false, omissionReasonCode = "predeclared-benign-difference", payloadMismatch = false } = {}) {
  const snapshot = join(root, "snapshot");
  mkdirSync(snapshot, { recursive: true });
  const generated = Array.from({ length: 600 }, (_, id) => ({ id: `item-${String(id).padStart(4, "0")}`, class: id % 2 ? "odd" : "even" }));
  if (duplicate) generated.push(generated[0]);
  const independent = generated.map((row) => ({ ...row }));
  if (omission) independent.push({
    id: "omitted-item",
    class: "even",
    ...(omissionReasonCode === null ? {} : { reasonCode: omissionReasonCode }),
  });
  if (payloadMismatch) independent[0].class = "changed-class";
  jsonl(join(snapshot, "generated.jsonl"), generated);
  jsonl(join(snapshot, "independent.jsonl"), independent);
  json(join(snapshot, "manifest.json"), {
    schemaVersion: 1,
    generatorVersion: 1,
    sageVersion: "10.9",
    sageCommit,
    artifacts: [
      manifestEntry(join(snapshot, "generated.jsonl"), "generated.jsonl", generated.length),
      manifestEntry(join(snapshot, "independent.jsonl"), "independent.jsonl", independent.length),
    ],
  });
  return snapshot;
}

function syntheticShardedSnapshot(root, { crossShardDuplicate = false, drift = false } = {}) {
  const snapshot = syntheticSnapshot(root);
  const rows = Array.from({ length: 600 }, (_, id) => ({
    id: `shard-${String(id).padStart(4, "0")}`,
    class: id % 2 ? "odd" : "even",
    ...(drift && id === 599 ? { changed: true } : {}),
  }));
  if (crossShardDuplicate) rows[300] = rows[0];
  const shards = [rows.slice(0, 300), rows.slice(300)];
  const names = ["shards/items-000.jsonl.gz", "shards/items-001.jsonl.gz"];
  mkdirSync(join(snapshot, "shards"), { recursive: true });
  for (let index = 0; index < shards.length; index += 1) {
    const decoded = Buffer.from(shards[index].map((row) => `${JSON.stringify(row)}\n`).join(""));
    writeFileSync(join(snapshot, names[index]), gzipSync(decoded, { level: 9, mtime: 0 }));
  }
  const manifestPath = join(snapshot, "manifest.json");
  const manifest = JSON.parse(readFileSync(manifestPath));
  manifest.artifacts.push(...names.map((name, index) => gzipManifestEntry(join(snapshot, name), name, shards[index].length)));
  json(manifestPath, manifest);
  return snapshot;
}

function shardedAdapters(path, originalAdapters, mutate = () => {}) {
  const value = JSON.parse(readFileSync(originalAdapters));
  const names = ["shards/items-000.jsonl.gz", "shards/items-001.jsonl.gz"];
  value.artifactContracts.push(...names.map((name) => ({ name, format: "jsonl-gzip" })));
  const population = value.populations.find(({ id }) => id === sampleIds[4]);
  population.source = {
    artifacts: names,
    expectedRecords: 600,
    identity: { prefix: "sharded-item", fields: [{ scope: "row", pointer: "/id" }] },
    payload: "row",
  };
  mutate(population.source, value);
  json(path, value);
}

function run(args, expectedStatus = 0) {
  const result = spawnSync(process.execPath, [tool, ...args], { encoding: "utf8" });
  assert(result.status === expectedStatus, `expected exit ${expectedStatus}, got ${result.status}: ${result.stderr || result.stdout}`);
  return result;
}

function common(plan, adapters, snapshot, output, roundId) {
  return ["--plan", plan, "--adapters", adapters, "--snapshot", snapshot, "--output", output, "--round-id", roundId, "--created-at", createdAt];
}

function readJsonl(path) {
  return readFileSync(path, "utf8").trim().split("\n").filter(Boolean).map(JSON.parse);
}

function expectRejected(args, pattern, message) {
  const result = spawnSync(process.execPath, [tool, ...args], { encoding: "utf8" });
  assert(result.status !== 0 && pattern.test(result.stderr), message);
}

function judgmentsFor(planDirectory, path, mutate = () => true) {
  const samples = readJsonl(join(planDirectory, "audit-sample.jsonl"));
  const judgments = samples.filter(mutate).map((sample) => ({
    schemaVersion: 1,
    roundId: sample.roundId,
    sampleId: sample.sampleId,
    outcome: sample.selectionKind === "frame-difference" ? "defect" : "correct",
    severity: sample.selectionKind === "frame-difference" ? "critical" : null,
    reasonCode: sample.selectionKind === "frame-difference" ? "unexplained-omission" : null,
    reviewer: "synthetic-independent-reviewer",
    reviewedAt: createdAt,
  }));
  jsonl(path, judgments);
  return judgments;
}

const root = mkdtempSync(join(tmpdir(), "sagejs-m1-audit-"));
try {
  const plan = join(root, "plan.json");
  const adapters = join(root, "adapters.json");
  syntheticPlan(plan);
  syntheticAdapters(adapters);

  // Zero defects: all 505 hash-ranked records in each sample population pass.
  const snapshot = syntheticSnapshot(join(root, "zero"));

  // Adapters cannot weaken plan topology or manifest verification.
  for (const [label, mutate, pattern] of [
    ["missing-frame", (value) => value.frameReconciliations.pop(), /missing required frame reconciliation/],
    ["demoted-census", (value) => { value.populations.find(({ id }) => id === censusIds[0]).selection = "sample"; }, /selection disagrees with the audit plan/],
    ["partial-hash-verification", (value) => { value.manifest.verifyAllArtifacts = false; }, /must verify every manifest artifact/],
    ["empty-authoritative-population", (value) => { value.populations[0].source.expectedRecords = 0; }, /authoritative population must be nonempty/],
    ["overlapping-frame-sources", (value) => { value.frameReconciliations[0].independent = structuredClone(value.frameReconciliations[0].generated); }, /frame artifacts must be disjoint/],
    ["empty-frame-payload", (value) => { value.frameReconciliations[0].comparison.payloadFields = []; }, /payloadFields must not be empty/],
    ["missing-reviewer-roster", (value) => { delete value.reviewers; }, /reviewers must be an array/],
    ["missing-risk-coverage", (value) => { value.riskStrataCoverage = []; }, /missing risk coverage/],
  ]) {
    const value = JSON.parse(readFileSync(adapters));
    mutate(value);
    const badAdapter = join(root, `${label}.json`);
    json(badAdapter, value);
    expectRejected(["plan", ...common(plan, badAdapter, snapshot, join(root, `${label}-output`), label)], pattern, `${label} adapter was accepted`);
  }

  for (const [label, mutate, pattern] of [
    ["wrong-population-count", (value) => { value.sample.populations = 7; value.sample.bonferroniAlphaPerPopulation = 1 / 140; }, /population count does not match/],
    ["duplicate-population-id", (value) => { value.sample.samplePopulations[0] = value.sample.censusPopulations[0]; }, /population IDs must be unique/],
  ]) {
    const value = JSON.parse(readFileSync(plan));
    mutate(value);
    const badPlan = join(root, `${label}.plan.json`);
    json(badPlan, value);
    expectRejected(["plan", ...common(badPlan, adapters, snapshot, join(root, `${label}-output`), label)], pattern, `${label} plan was accepted`);
  }

  // Multi-artifact sources are explicit, nonempty, duplicate-free, and canonically ordered.
  const shardedSnapshot = syntheticShardedSnapshot(join(root, "sharded"));
  for (const [label, mutate, pattern] of [
    ["missing-shard-list", (source) => { delete source.artifacts; }, /exactly one of artifact or artifacts/],
    ["empty-shard-list", (source) => { source.artifacts = []; }, /artifacts must not be empty/],
    ["duplicate-shard-list", (source) => { source.artifacts.push(source.artifacts[0]); }, /contains duplicate artifact/],
    ["reordered-shard-list", (source) => { source.artifacts.reverse(); }, /strictly increasing canonical order/],
    ["utf16-not-bytewise-order", (source) => { source.artifacts = ["shards/𐀀.jsonl.gz", "shards/.jsonl.gz"]; }, /strictly increasing canonical order/],
    ["ambiguous-shard-source", (source) => { source.artifact = source.artifacts[0]; }, /exactly one of artifact or artifacts/],
  ]) {
    const badAdapter = join(root, `${label}.json`);
    shardedAdapters(badAdapter, adapters, mutate);
    expectRejected(["plan", ...common(plan, badAdapter, shardedSnapshot, join(root, `${label}-output`), label)], pattern, `${label} adapter was accepted`);
  }
  const shardedAdapter = join(root, "sharded.adapters.json");
  shardedAdapters(shardedAdapter, adapters);
  const shardedPlan = join(root, "sharded-plan");
  run(["plan", ...common(plan, shardedAdapter, shardedSnapshot, shardedPlan, "sharded")]);
  const shardedSamples = readJsonl(join(shardedPlan, "audit-sample.jsonl"))
    .filter(({ populationId, selectionKind }) => populationId === sampleIds[4] && selectionKind === "statistical");
  assert(shardedSamples.length === 505, "sharded source produced the wrong sample size");
  assert(shardedSamples.every(({ locator }) => locator.artifact.startsWith("shards/items-")), "sharded locator lost its artifact provenance");
  const omittedShardAdapter = join(root, "omitted-shard.adapters.json");
  shardedAdapters(omittedShardAdapter, adapters, (sourceValue) => { sourceValue.artifacts.pop(); });
  const omittedShardPlan = join(root, "omitted-shard-plan");
  run(["plan", ...common(plan, omittedShardAdapter, shardedSnapshot, omittedShardPlan, "omitted-shard")]);
  assert(
    readJsonl(join(omittedShardPlan, "audit-failures.jsonl")).some(({ code, severity }) => code === "population-size-mismatch" && severity === "critical"),
    "omitting a shard from an exact source list did not trigger expectedRecords",
  );

  const planned = join(root, "zero-plan");
  run(["plan", ...common(plan, adapters, snapshot, planned, "zero")]);
  const planSummary = JSON.parse(readFileSync(join(planned, "audit-summary.json")));
  assert(planSummary.phase === "pre-audit/sample-plan" && !planSummary.acceptanceClaim, "planning must never claim acceptance");
  assert(planSummary.sampleCounts.statistical === 6 * 505, "wrong statistical sample count");
  assert(planSummary.sampleCounts.census === 2 * 600, "wrong census count");
  assert(planSummary.riskSupplements.affectConfidenceCalculation === false, "risk supplements entered confidence estimate");
  const planReceipt = JSON.parse(readFileSync(join(planned, "audit-receipt.json")));
  assert(planReceipt.inputs.tool.path === "audit-m1.mjs" && /^[0-9a-f]{64}$/.test(planReceipt.inputs.tool.sha256), "receipt did not bind the audit tool source");
  const repeatPlan = join(root, "zero-plan-repeat");
  run(["plan", ...common(plan, adapters, snapshot, repeatPlan, "zero")]);
  for (const name of ["audit-sample.jsonl", "audit-judgments.jsonl", "audit-summary.json", "audit-receipt.json", "audit-failures.jsonl"]) {
    assert(readFileSync(join(planned, name)).equals(readFileSync(join(repeatPlan, name))), `${name} is not reproducible`);
  }
  const zeroJudgments = join(root, "zero-judgments.jsonl");
  judgmentsFor(planned, zeroJudgments);

  // Reviewer identities and exclusions are fixed before sampling.
  const unknownReviewerJudgments = join(root, "unknown-reviewer-judgments.jsonl");
  const unknownReviewer = judgmentsFor(planned, unknownReviewerJudgments);
  unknownReviewer[0].reviewer = "not-predeclared";
  jsonl(unknownReviewerJudgments, unknownReviewer);
  expectRejected(
    ["finalize", ...common(plan, adapters, snapshot, join(root, "unknown-reviewer-final"), "zero"), "--judgments", unknownReviewerJudgments],
    /reviewer was not predeclared/,
    "unregistered reviewer was accepted",
  );
  const excludedReviewerAdapter = join(root, "excluded-reviewer.adapters.json");
  const excludedReviewerValue = JSON.parse(readFileSync(adapters));
  excludedReviewerValue.reviewers[0].excludedPopulationIds = [sampleIds[0]];
  json(excludedReviewerAdapter, excludedReviewerValue);
  const excludedReviewerPlan = join(root, "excluded-reviewer-plan");
  run(["plan", ...common(plan, excludedReviewerAdapter, snapshot, excludedReviewerPlan, "excluded-reviewer")]);
  const excludedReviewerJudgments = join(root, "excluded-reviewer-judgments.jsonl");
  judgmentsFor(excludedReviewerPlan, excludedReviewerJudgments);
  expectRejected(
    ["finalize", ...common(plan, excludedReviewerAdapter, snapshot, join(root, "excluded-reviewer-final"), "excluded-reviewer"), "--judgments", excludedReviewerJudgments],
    /reviewer is excluded from this population/,
    "reviewer author-exclusion was not enforced",
  );
  const zeroFinal = join(root, "zero-final");
  run(["finalize", ...common(plan, adapters, snapshot, zeroFinal, "zero"), "--judgments", zeroJudgments]);
  const zeroSummary = JSON.parse(readFileSync(join(zeroFinal, "audit-summary.json")));
  assert(zeroSummary.status === "passed" && zeroSummary.acceptanceClaim, "zero-defect audit did not pass");
  const bound = zeroSummary.populations.find(({ id }) => id === sampleIds[0]).estimate.materialUpperBound;
  assert(Math.abs(bound - 0.009999518) < 0.000001, `unexpected zero-defect upper bound ${bound}`);

  // One observed minor defect is a repair-required failed round, with a nonzero bound.
  const nonzeroJudgments = join(root, "nonzero-judgments.jsonl");
  const nonzero = judgmentsFor(planned, nonzeroJudgments);
  const statisticalId = readJsonl(join(planned, "audit-sample.jsonl")).find(({ selectionKind }) => selectionKind === "statistical").sampleId;
  const changed = nonzero.find(({ sampleId }) => sampleId === statisticalId);
  changed.outcome = "defect";
  changed.severity = "minor";
  changed.reasonCode = "synthetic-minor";
  jsonl(nonzeroJudgments, nonzero);
  const nonzeroFinal = join(root, "nonzero-final");
  run(["finalize", ...common(plan, adapters, snapshot, nonzeroFinal, "zero"), "--judgments", nonzeroJudgments], 1);
  const nonzeroSummary = JSON.parse(readFileSync(join(nonzeroFinal, "audit-summary.json")));
  assert(nonzeroSummary.status === "failed", "observed defect did not fail the round");
  assert(nonzeroSummary.populations.find(({ id }) => id === sampleIds[0]).estimate.minorUpperBound > bound, "nonzero defect did not increase bound");

  // Missing judgments produce an incomplete, never-passing receipt.
  const missingJudgments = join(root, "missing-judgments.jsonl");
  let kept = true;
  judgmentsFor(planned, missingJudgments, () => kept ? (kept = false) : true);
  const missingFinal = join(root, "missing-final");
  run(["finalize", ...common(plan, adapters, snapshot, missingFinal, "zero"), "--judgments", missingJudgments], 2);
  assert(JSON.parse(readFileSync(join(missingFinal, "audit-summary.json"))).status === "incomplete", "missing judgment was not incomplete");

  // Manifest hashing detects tampering before any sample or receipt is emitted.
  const tamperRoot = join(root, "tamper");
  const tamperSnapshot = syntheticSnapshot(tamperRoot);
  writeFileSync(join(tamperSnapshot, "generated.jsonl"), `${readFileSync(join(tamperSnapshot, "generated.jsonl"), "utf8")} `);
  const tampered = spawnSync(process.execPath, [tool, "plan", ...common(plan, adapters, tamperSnapshot, join(root, "tamper-plan"), "tamper")], { encoding: "utf8" });
  assert(tampered.status !== 0 && /byte count does not match manifest/.test(tampered.stderr), "tampering was not rejected");

  // Duplicate identities are critical pre-audit blockers and cannot be sampled twice.
  const duplicateSnapshot = syntheticSnapshot(join(root, "duplicate"), { duplicate: true });
  const duplicatePlan = join(root, "duplicate-plan");
  run(["plan", ...common(plan, adapters, duplicateSnapshot, duplicatePlan, "duplicate")]);
  const duplicateFailures = readJsonl(join(duplicatePlan, "audit-failures.jsonl"));
  assert(duplicateFailures.some(({ code, severity }) => code === "duplicate-population-identity" && severity === "critical"), "duplicate identity was not critical");
  assert(duplicateFailures.some(({ code, severity }) => code === "frame-duplicate-identity" && severity === "critical"), "frame duplicate identity was not an unconditional critical blocker");
  assert(duplicateFailures.some(({ code, severity }) => code === "frame-count-mismatch" && severity === "critical"), "frame count mismatch was not an unconditional critical blocker");
  const duplicateSamples = readJsonl(join(duplicatePlan, "audit-sample.jsonl"));
  assert(new Set(duplicateSamples.map(({ sampleId }) => sampleId)).size === duplicateSamples.length, "duplicate sample IDs were emitted");
  assert(duplicateSamples.some(({ differenceKind }) => differenceKind === "generated-count-mismatch"), "generated frame expectedRecords mismatch escaped reconciliation");

  // Identities must be unique across shard boundaries, not merely within each file.
  const crossShardSnapshot = syntheticShardedSnapshot(join(root, "cross-shard-duplicate"), { crossShardDuplicate: true });
  const crossShardPlan = join(root, "cross-shard-duplicate-plan");
  run(["plan", ...common(plan, shardedAdapter, crossShardSnapshot, crossShardPlan, "cross-shard-duplicate")]);
  const crossShardFailures = readJsonl(join(crossShardPlan, "audit-failures.jsonl"));
  assert(
    crossShardFailures.some(({ code, severity, detail }) => code === "duplicate-population-identity" && severity === "critical" && detail.includes("items-000") && detail.includes("items-001")),
    "cross-shard duplicate identity was not a provenance-rich critical blocker",
  );

  // Gzip artifacts bind both their raw transport bytes and decoded JSONL bytes.
  for (const [label, mutate, pattern] of [
    ["gzip-raw-hash", (entry) => { entry.sha256 = "0".repeat(64); }, /SHA-256 does not match manifest/],
    ["gzip-decoded-hash", (entry) => { entry.uncompressedSha256 = "0".repeat(64); }, /uncompressed SHA-256 does not match manifest/],
    ["gzip-missing-decoded-hash", (entry) => { delete entry.uncompressedSha256; }, /uncompressed digest must be/],
    ["gzip-missing-decoded-bytes", (entry) => { delete entry.uncompressedBytes; }, /invalid uncompressed byte count/],
  ]) {
    const badSnapshot = syntheticShardedSnapshot(join(root, label));
    const manifestPath = join(badSnapshot, "manifest.json");
    const manifest = JSON.parse(readFileSync(manifestPath));
    mutate(manifest.artifacts.find(({ name }) => name === "shards/items-000.jsonl.gz"));
    json(manifestPath, manifest);
    expectRejected(["plan", ...common(plan, shardedAdapter, badSnapshot, join(root, `${label}-plan`), label)], pattern, `${label} tampering was accepted`);
  }
  const corruptGzipSnapshot = syntheticShardedSnapshot(join(root, "gzip-invalid-payload"));
  const corruptGzipPath = join(corruptGzipSnapshot, "shards/items-000.jsonl.gz");
  writeFileSync(corruptGzipPath, "not a gzip stream");
  const corruptManifestPath = join(corruptGzipSnapshot, "manifest.json");
  const corruptManifest = JSON.parse(readFileSync(corruptManifestPath));
  const corruptEntry = corruptManifest.artifacts.find(({ name }) => name === "shards/items-000.jsonl.gz");
  const corruptBytes = readFileSync(corruptGzipPath);
  corruptEntry.bytes = corruptBytes.byteLength;
  corruptEntry.sha256 = sha256(corruptBytes);
  json(corruptManifestPath, corruptManifest);
  expectRejected(
    ["plan", ...common(plan, shardedAdapter, corruptGzipSnapshot, join(root, "gzip-invalid-payload-plan"), "gzip-invalid-payload")],
    /invalid gzip payload/,
    "corrupt gzip with a recomputed raw receipt was accepted",
  );
  const missingShardContract = join(root, "missing-shard-contract.adapters.json");
  shardedAdapters(missingShardContract, adapters, (_source, value) => {
    value.artifactContracts = value.artifactContracts.filter(({ name }) => name !== "shards/items-001.jsonl.gz");
  });
  expectRejected(
    ["plan", ...common(plan, missingShardContract, shardedSnapshot, join(root, "missing-shard-contract-plan"), "missing-shard-contract")],
    /artifact has no versioned adapter contract/,
    "listed shard without an artifact contract was accepted",
  );

  // Any valid population-set drift changes the manifest-bound review contract.
  const shardedJudgments = join(root, "sharded-judgments.jsonl");
  judgmentsFor(shardedPlan, shardedJudgments);
  const driftSnapshot = syntheticShardedSnapshot(join(root, "sharded-drift"), { drift: true });
  expectRejected(
    ["finalize", ...common(plan, shardedAdapter, driftSnapshot, join(root, "sharded-drift-final"), "sharded"), "--judgments", shardedJudgments],
    /judgment references unknown sample/,
    "population set drift retained the prior review-bound sample IDs",
  );

  // A false omission is found by exact frame reconciliation even though hash samples could all be correct.
  const omissionSnapshot = syntheticSnapshot(join(root, "omission"), { omission: true });
  const omissionPlan = join(root, "omission-plan");
  run(["plan", ...common(plan, adapters, omissionSnapshot, omissionPlan, "omission")]);
  const omissionSamples = readJsonl(join(omissionPlan, "audit-sample.jsonl"));
  assert(omissionSamples.some(({ selectionKind, differenceKind }) => selectionKind === "frame-difference" && differenceKind === "omission"), "false omission escaped exact reconciliation");
  assert(omissionSamples.some(({ differenceKind }) => differenceKind === "independent-count-mismatch"), "independent frame expectedRecords mismatch escaped reconciliation");
  const omissionPlanFailures = readJsonl(join(omissionPlan, "audit-failures.jsonl"));
  assert(omissionPlanFailures.some(({ code }) => code === "frame-count-mismatch"), "frame count mismatch was not an unconditional plan blocker");
  assert(omissionPlanFailures.some(({ code }) => code === "unexplained-frame-differences"), "untyped set difference escaped the unconditional blocker");
  assert(JSON.parse(readFileSync(join(omissionPlan, "audit-summary.json"))).frameReconciliations.every(({ unexplainableDifferences }) => unexplainableDifferences > 0), "untyped set difference was not counted as unexplainable");
  const omissionJudgments = join(root, "omission-judgments.jsonl");
  judgmentsFor(omissionPlan, omissionJudgments);
  const omissionFinal = join(root, "omission-final");
  run(["finalize", ...common(plan, adapters, omissionSnapshot, omissionFinal, "omission"), "--judgments", omissionJudgments], 1);
  assert(JSON.parse(readFileSync(join(omissionFinal, "audit-summary.json"))).failures.critical > 0, "false omission did not fail critically");
  assert(readJsonl(join(omissionFinal, "audit-failures.jsonl")).some(({ code }) => code === "frame-count-mismatch"), "frame expectedRecords mismatch was not an unconditional blocker");

  // A generic reason allowlist is not an exact typed-difference contract.
  const payloadMismatchSnapshot = syntheticSnapshot(join(root, "payload-mismatch"), { payloadMismatch: true });
  const payloadMismatchPlan = join(root, "payload-mismatch-plan");
  run(["plan", ...common(plan, adapters, payloadMismatchSnapshot, payloadMismatchPlan, "payload-mismatch")]);
  const payloadMismatchPlanSummary = JSON.parse(readFileSync(join(payloadMismatchPlan, "audit-summary.json")));
  assert(payloadMismatchPlanSummary.failures.critical > 0, "untyped payload mismatch escaped the unconditional blocker");
  assert(payloadMismatchPlanSummary.frameReconciliations.every(({ unexplainableDifferences }) => unexplainableDifferences === 1), "untyped payload mismatch was not counted as unexplainable");

  // Exact predeclared, independently reason-coded omissions require review but do not block the plan.
  const typedAdaptersPath = join(root, "typed-omission.adapters.json");
  typedOmissionAdapters(typedAdaptersPath, adapters);
  const typedSnapshot = syntheticSnapshot(join(root, "typed-omission"), { omission: true });
  const typedPlan = join(root, "typed-omission-plan");
  run(["plan", ...common(plan, typedAdaptersPath, typedSnapshot, typedPlan, "typed-omission")]);
  const typedSamples = readJsonl(join(typedPlan, "audit-sample.jsonl"));
  const typedFrameSamples = typedSamples.filter(({ selectionKind }) => selectionKind === "frame-difference");
  const typedPlanSummary = JSON.parse(readFileSync(join(typedPlan, "audit-summary.json")));
  assert(typedPlanSummary.failures.total === 0, "exact typed omissions incorrectly blocked the audit plan");
  assert(typedFrameSamples.length === 7, "typed omission fixture did not emit one difference per frame");
  assert(typedFrameSamples.every(({ allowedReasonCodes }) => JSON.stringify(allowedReasonCodes) === JSON.stringify(["predeclared-benign-difference"])), "typed omission was not bound to its row-specific reason");
  assert(typedPlanSummary.frameReconciliations.every(({ reviewRequiredDifferences, unexplainableDifferences }) => reviewRequiredDifferences === 1 && unexplainableDifferences === 0), "typed omission was not classified as review-required");

  const missingFrameJudgmentsPath = join(root, "missing-frame-judgments.jsonl");
  judgmentsFor(typedPlan, missingFrameJudgmentsPath, (sample) => sample.selectionKind !== "frame-difference");
  const missingFrameFinal = join(root, "missing-frame-final");
  run(["finalize", ...common(plan, typedAdaptersPath, typedSnapshot, missingFrameFinal, "typed-omission"), "--judgments", missingFrameJudgmentsPath], 1);
  const missingFrameSummary = JSON.parse(readFileSync(join(missingFrameFinal, "audit-summary.json")));
  assert(!missingFrameSummary.acceptanceClaim && ["incomplete", "failed"].includes(missingFrameSummary.status), "missing frame judgments were accepted");
  assert(readJsonl(join(missingFrameFinal, "audit-failures.jsonl")).some(({ code }) => code === "missing-judgment"), "missing frame judgment was not reported");

  const explainedJudgmentsPath = join(root, "explained-judgments.jsonl");
  const explainedJudgments = judgmentsFor(typedPlan, explainedJudgmentsPath);
  for (const judgment of explainedJudgments) {
    const sample = typedSamples.find(({ sampleId }) => sampleId === judgment.sampleId);
    if (sample?.selectionKind !== "frame-difference") continue;
    judgment.outcome = "explained";
    judgment.severity = null;
    judgment.reasonCode = "predeclared-benign-difference";
  }
  jsonl(explainedJudgmentsPath, explainedJudgments);

  const wrongReasonJudgments = structuredClone(explainedJudgments);
  wrongReasonJudgments.find((judgment) => typedFrameSamples.some(({ sampleId }) => sampleId === judgment.sampleId)).reasonCode = "alternate-benign-difference";
  const wrongReasonJudgmentsPath = join(root, "wrong-reason-judgments.jsonl");
  jsonl(wrongReasonJudgmentsPath, wrongReasonJudgments);
  expectRejected(
    ["finalize", ...common(plan, typedAdaptersPath, typedSnapshot, join(root, "wrong-reason-final"), "typed-omission"), "--judgments", wrongReasonJudgmentsPath],
    /reasonCode was not predeclared before sampling/,
    "globally allowed but row-incorrect typed reason was accepted",
  );

  for (const [label, outcome, severity, expectedCode] of [
    ["correct-frame", "correct", null, "invalid-frame-judgment"],
    ["defect-frame", "defect", "critical", "frame-defect"],
  ]) {
    const judgments = structuredClone(explainedJudgments);
    const changed = judgments.find((judgment) => typedFrameSamples.some(({ sampleId }) => sampleId === judgment.sampleId));
    changed.outcome = outcome;
    changed.severity = severity;
    changed.reasonCode = outcome === "defect" ? "synthetic-defect" : null;
    const path = join(root, `${label}-judgments.jsonl`);
    jsonl(path, judgments);
    const output = join(root, `${label}-final`);
    run(["finalize", ...common(plan, typedAdaptersPath, typedSnapshot, output, "typed-omission"), "--judgments", path], 1);
    assert(readJsonl(join(output, "audit-failures.jsonl")).some(({ code }) => code === expectedCode), `${outcome} frame judgment did not fail`);
  }

  const explainedFinal = join(root, "explained-final");
  run(["finalize", ...common(plan, typedAdaptersPath, typedSnapshot, explainedFinal, "typed-omission"), "--judgments", explainedJudgmentsPath]);
  const explainedSummary = JSON.parse(readFileSync(join(explainedFinal, "audit-summary.json")));
  const explainedFrame = explainedSummary.frameReconciliations.find(({ id }) => id === "frame-0");
  assert(explainedSummary.status === "passed" && explainedSummary.acceptanceClaim, "fully explained predeclared differences did not pass");
  assert(explainedSummary.failures.total === 0, "fully explained predeclared differences retained an unconditional blocker");
  assert(explainedFrame.explainedDifferences > 0 && explainedFrame.explanationsByReason["predeclared-benign-difference"] > 0, "summary omitted explained frame-difference accounting");

  for (const [label, reasonCode, pattern] of [
    ["typed-undeclared-reason", "not-declared", /undeclared reason code/],
    ["typed-missing-reason", null, /missing JSON pointer/],
  ]) {
    const badSnapshot = syntheticSnapshot(join(root, label), { omission: true, omissionReasonCode: reasonCode });
    expectRejected(["plan", ...common(plan, typedAdaptersPath, badSnapshot, join(root, `${label}-plan`), label)], pattern, `${label} was accepted`);
  }
  const wrongTypedCountAdapters = join(root, "wrong-typed-count.adapters.json");
  typedOmissionAdapters(wrongTypedCountAdapters, adapters, (value) => {
    for (const frame of value.frameReconciliations) {
      frame.predeclaredTypedDifferences.expectedRecords = 2;
      frame.predeclaredTypedDifferences.reasonCodeCounts["predeclared-benign-difference"] = 2;
    }
  });
  expectRejected(
    ["plan", ...common(plan, wrongTypedCountAdapters, typedSnapshot, join(root, "wrong-typed-count-plan"), "wrong-typed-count")],
    /expected 2 predeclared typed differences, observed 1/,
    "typed difference count mismatch was accepted",
  );

  for (const [label, fixtureOptions, expectedCode] of [
    ["typed-count-blocker", { omission: true }, "frame-count-mismatch"],
    ["typed-duplicate-blocker", { omission: true, duplicate: true }, "frame-duplicate-identity"],
  ]) {
    const adapterPath = join(root, `${label}.adapters.json`);
    typedOmissionAdapters(adapterPath, adapters, (value) => {
      if (label === "typed-count-blocker") for (const frame of value.frameReconciliations) frame.independent.expectedRecords = 600;
      if (label === "typed-duplicate-blocker") {
        for (const frame of value.frameReconciliations) {
          frame.generated.expectedRecords = 601;
          frame.independent.expectedRecords = 602;
        }
      }
    });
    const fixture = syntheticSnapshot(join(root, label), fixtureOptions);
    const output = join(root, `${label}-plan`);
    run(["plan", ...common(plan, adapterPath, fixture, output, label)]);
    assert(readJsonl(join(output, "audit-failures.jsonl")).some(({ code, severity }) => code === expectedCode && severity === "critical"), `${expectedCode} did not survive typed explanations`);
  }

  // Existing nonempty rounds are immutable, including failed rounds.
  const overwrite = spawnSync(process.execPath, [tool, "plan", ...common(plan, adapters, snapshot, planned, "zero")], { encoding: "utf8" });
  assert(overwrite.status !== 0 && /refusing to modify existing audit round/.test(overwrite.stderr), "existing audit round was overwritten");

  console.log("M1 audit synthetic tests passed");
} finally {
  rmSync(root, { recursive: true, force: true });
}

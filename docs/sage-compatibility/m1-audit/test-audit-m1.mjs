#!/usr/bin/env node

import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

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

function syntheticPlan(path) {
  json(path, {
    schemaVersion: 1,
    planId,
    target: { sageVersion: "10.9", sageCommit },
    exactFrameReconciliations: Array.from({ length: 7 }, (_, index) => ({ id: `frame-${index}`, acceptance: "synthetic exact frame" })),
    sample: {
      familywiseConfidence: 0.95,
      populations: 7,
      bonferroniAlphaPerPopulation: 1 / 140,
      maximumRecordsPerNonCensusPopulation: 492,
      materialErrorAcceptance: "exact one-sided Clopper-Pearson upper confidence bound below 0.01 in every population",
      minorFieldErrorAcceptance: "exact one-sided Clopper-Pearson upper confidence bound below 0.03 in every population",
      zeroDefectMaterialUpperBoundAt492: 0.0099937,
      censusPopulations: censusIds,
      samplePopulations: sampleIds,
    },
  });
}

function source(artifact, prefix) {
  return {
    artifact,
    identity: { prefix, fields: [{ scope: "row", pointer: "/id" }] },
    payload: "row",
  };
}

function syntheticAdapters(path, options = {}) {
  const populations = [...censusIds, ...sampleIds].map((id) => ({
    id,
    selection: censusIds.includes(id) ? "census" : "sample",
    authority: "authoritative",
    source: source("generated.jsonl", id),
  }));
  const frameReconciliations = Array.from({ length: 7 }, (_, index) => ({
    id: `frame-${index}`,
    contractAcceptance: "synthetic exact frame",
    generated: source("generated.jsonl", `frame-${index}`),
    independent: source("independent.jsonl", `frame-${index}`),
    comparison: { mode: "identity-and-selected-payload", payloadFields: [{ scope: "row", pointer: "/class" }] },
    allowedReasonCodes: ["predeclared-benign-difference"],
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
    riskSupplements: [{ populationId: sampleIds[0], strata: [{ id: "class", scope: "row", pointer: "/class" }] }],
    ...options,
  });
}

function syntheticSnapshot(root, { duplicate = false, omission = false } = {}) {
  const snapshot = join(root, "snapshot");
  mkdirSync(snapshot, { recursive: true });
  const generated = Array.from({ length: 600 }, (_, id) => ({ id: `item-${String(id).padStart(4, "0")}`, class: id % 2 ? "odd" : "even" }));
  if (duplicate) generated.push(generated[0]);
  const independent = omission ? [...generated, { id: "omitted-item", class: "even" }] : generated;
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

  // Zero defects: all 492 hash-ranked records in each sample population pass.
  const snapshot = syntheticSnapshot(join(root, "zero"));

  // Adapters cannot weaken plan topology or manifest verification.
  for (const [label, mutate, pattern] of [
    ["missing-frame", (value) => value.frameReconciliations.pop(), /missing required frame reconciliation/],
    ["demoted-census", (value) => { value.populations.find(({ id }) => id === censusIds[0]).selection = "sample"; }, /selection disagrees with the audit plan/],
    ["partial-hash-verification", (value) => { value.manifest.verifyAllArtifacts = false; }, /must verify every manifest artifact/],
  ]) {
    const value = JSON.parse(readFileSync(adapters));
    mutate(value);
    const badAdapter = join(root, `${label}.json`);
    json(badAdapter, value);
    expectRejected(["plan", ...common(plan, badAdapter, snapshot, join(root, `${label}-output`), label)], pattern, `${label} adapter was accepted`);
  }

  const planned = join(root, "zero-plan");
  run(["plan", ...common(plan, adapters, snapshot, planned, "zero")]);
  const planSummary = JSON.parse(readFileSync(join(planned, "audit-summary.json")));
  assert(planSummary.phase === "pre-audit/sample-plan" && !planSummary.acceptanceClaim, "planning must never claim acceptance");
  assert(planSummary.sampleCounts.statistical === 6 * 492, "wrong statistical sample count");
  assert(planSummary.sampleCounts.census === 2 * 600, "wrong census count");
  assert(planSummary.riskSupplements.affectConfidenceCalculation === false, "risk supplements entered confidence estimate");
  const repeatPlan = join(root, "zero-plan-repeat");
  run(["plan", ...common(plan, adapters, snapshot, repeatPlan, "zero")]);
  for (const name of ["audit-sample.jsonl", "audit-judgments.jsonl", "audit-summary.json", "audit-receipt.json", "audit-failures.jsonl"]) {
    assert(readFileSync(join(planned, name)).equals(readFileSync(join(repeatPlan, name))), `${name} is not reproducible`);
  }
  const zeroJudgments = join(root, "zero-judgments.jsonl");
  judgmentsFor(planned, zeroJudgments);
  const zeroFinal = join(root, "zero-final");
  run(["finalize", ...common(plan, adapters, snapshot, zeroFinal, "zero"), "--judgments", zeroJudgments]);
  const zeroSummary = JSON.parse(readFileSync(join(zeroFinal, "audit-summary.json")));
  assert(zeroSummary.status === "passed" && zeroSummary.acceptanceClaim, "zero-defect audit did not pass");
  const bound = zeroSummary.populations.find(({ id }) => id === sampleIds[0]).estimate.materialUpperBound;
  assert(Math.abs(bound - 0.0099937) < 0.000001, `unexpected zero-defect upper bound ${bound}`);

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
  const duplicateSamples = readJsonl(join(duplicatePlan, "audit-sample.jsonl"));
  assert(new Set(duplicateSamples.map(({ sampleId }) => sampleId)).size === duplicateSamples.length, "duplicate sample IDs were emitted");

  // A false omission is found by exact frame reconciliation even though hash samples could all be correct.
  const omissionSnapshot = syntheticSnapshot(join(root, "omission"), { omission: true });
  const omissionPlan = join(root, "omission-plan");
  run(["plan", ...common(plan, adapters, omissionSnapshot, omissionPlan, "omission")]);
  const omissionSamples = readJsonl(join(omissionPlan, "audit-sample.jsonl"));
  assert(omissionSamples.some(({ selectionKind, differenceKind }) => selectionKind === "frame-difference" && differenceKind === "omission"), "false omission escaped exact reconciliation");
  const posthocJudgments = join(root, "posthoc-judgments.jsonl");
  const posthoc = judgmentsFor(omissionPlan, posthocJudgments);
  for (const judgment of posthoc) {
    if (!omissionSamples.find(({ sampleId }) => sampleId === judgment.sampleId)?.differenceKind) continue;
    judgment.outcome = "explained";
    judgment.severity = null;
    judgment.reasonCode = "invented-after-sampling";
  }
  jsonl(posthocJudgments, posthoc);
  expectRejected(
    ["finalize", ...common(plan, adapters, omissionSnapshot, join(root, "posthoc-final"), "omission"), "--judgments", posthocJudgments],
    /reasonCode was not predeclared before sampling/,
    "post-hoc frame explanation was accepted",
  );
  const changedAdapterValue = JSON.parse(readFileSync(adapters));
  for (const frame of changedAdapterValue.frameReconciliations) frame.allowedReasonCodes.push("invented-after-sampling");
  const changedAdapter = join(root, "changed-after-sampling.adapters.json");
  json(changedAdapter, changedAdapterValue);
  expectRejected(
    ["finalize", ...common(plan, changedAdapter, omissionSnapshot, join(root, "changed-adapter-final"), "omission"), "--judgments", posthocJudgments],
    /judgment references unknown sample/,
    "changing the allowed reason-code contract after sampling preserved sample IDs",
  );
  const omissionJudgments = join(root, "omission-judgments.jsonl");
  judgmentsFor(omissionPlan, omissionJudgments);
  const omissionFinal = join(root, "omission-final");
  run(["finalize", ...common(plan, adapters, omissionSnapshot, omissionFinal, "omission"), "--judgments", omissionJudgments], 1);
  assert(JSON.parse(readFileSync(join(omissionFinal, "audit-summary.json"))).failures.critical > 0, "false omission did not fail critically");

  // Existing nonempty rounds are immutable, including failed rounds.
  const overwrite = spawnSync(process.execPath, [tool, "plan", ...common(plan, adapters, snapshot, planned, "zero")], { encoding: "utf8" });
  assert(overwrite.status !== 0 && /refusing to modify existing audit round/.test(overwrite.stderr), "existing audit round was overwritten");

  console.log("M1 audit synthetic tests passed");
} finally {
  rmSync(root, { recursive: true, force: true });
}

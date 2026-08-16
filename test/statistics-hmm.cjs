"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const test = require("node:test");

const root = path.resolve(__dirname, "..");
const evidence = path.join(
  root,
  "docs/sage-compatibility/m2/implementations/clu-000291",
);
const load = (name) => JSON.parse(fs.readFileSync(path.join(evidence, name), "utf8"));
const sha256 = (name) =>
  crypto.createHash("sha256").update(fs.readFileSync(path.join(evidence, name))).digest("hex");

function floatBytesSha256(values) {
  const buffer = Buffer.alloc(8 * values.length);
  values.forEach((value, index) => buffer.writeDoubleBE(value, 8 * index));
  return crypto.createHash("sha256").update(buffer).digest("hex");
}

function approximatelyEqual(left, right, tolerance = 1e-14) {
  assert.ok(Math.abs(left - right) <= tolerance * Math.max(1, Math.abs(left), Math.abs(right)));
}

test("clu-000291 scope and evidence receipts are exact and reproducible", () => {
  const scope = load("scope.json");
  const receipt = load("receipt.json");
  const generated = spawnSync(
    "python3",
    [path.join(evidence, "generate-scope.py"), "--check", path.join(evidence, "scope.json")],
    { cwd: root, encoding: "utf8" },
  );
  assert.equal(generated.status, 0, generated.stderr || generated.stdout);
  assert.equal(scope.operationCount, 15);
  assert.equal(scope.occurrenceCount, 15);
  assert.equal(scope.operationOccurrences.length, 15);
  const operationIds = new Set(scope.operationOccurrences.map((row) => row.id));
  const occurrenceIds = new Set(
    scope.operationOccurrences.flatMap((row) => row.occurrences.map((occurrence) => occurrence.id)),
  );
  assert.equal(operationIds.size, 15);
  assert.equal(occurrenceIds.size, 15);
  assert.ok(scope.operationOccurrences.every((row) => row.occurrences.length === 1));
  assert.equal(scope.resourceFiles.length, 100);
  assert.equal(scope.scopeSha256, receipt.scopeEvidence.canonicalScopeSha256);
  assert.equal(sha256("scope.json"), receipt.scopeEvidence.fixtureSha256);
  assert.equal(sha256("generate-scope.py"), receipt.scopeEvidence.generatorSha256);
  for (const binding of scope.reviewBindings) {
    const target = path.join(root, binding.path);
    assert.equal(fs.statSync(target).size, binding.bytes);
    assert.equal(
      crypto.createHash("sha256").update(fs.readFileSync(target)).digest("hex"),
      binding.sha256,
    );
  }
  const dispositions = new Map(
    receipt.operationDispositions.map((row) => [row.id, row.occurrenceId]),
  );
  assert.deepEqual(new Set(dispositions.keys()), operationIds);
  assert.deepEqual(new Set(dispositions.values()), occurrenceIds);
});

test("clu-000291 Sage oracle has deterministic algebraic and statistical certificates", () => {
  const oracle = load("sage-10.9-oracle.json");
  const receipt = load("receipt.json");
  assert.equal(oracle.sageVersion, "10.9");
  assert.equal(oracle.sourceCommit, receipt.sageOracle.sourceCommit);
  assert.equal(sha256("sage-10.9-oracle.json"), receipt.sageOracle.fixtureSha256);
  assert.equal(sha256("capture-sage-10.9.py"), receipt.sageOracle.captureSha256);
  assert.equal(oracle.providers.length, 11);
  for (const provider of oracle.providers) {
    assert.match(provider.sha256, /^[0-9a-f]{64}$/);
    assert.ok(provider.bytes > 0);
  }
  oracle.mixture.componentProbability.forEach((components, index) => {
    approximatelyEqual(
      components.reduce((sum, value) => sum + value, 0),
      oracle.mixture.probability[index],
    );
  });
  assert.equal(oracle.mixture.componentSumMaximumError, 0);
  for (const sample of oracle.seededSamples) {
    assert.equal(sample.values.length, 6);
    assert.equal(floatBytesSha256(sample.values), sample.floatBytesSha256);
  }
  const certificate = oracle.statisticalCertificate;
  const components = oracle.mixture.items;
  const analyticMean = components.reduce((sum, [weight, mean]) => sum + weight * mean, 0);
  const analyticVariance = components.reduce(
    (sum, [weight, mean, standardDeviation]) =>
      sum + weight * (standardDeviation ** 2 + (mean - analyticMean) ** 2),
    0,
  );
  approximatelyEqual(analyticMean, certificate.analyticMean);
  approximatelyEqual(analyticVariance, certificate.analyticVariance);
  assert.ok(Math.abs(certificate.empiricalMean - analyticMean) <= certificate.meanTolerance);
  assert.ok(
    Math.abs(certificate.empiricalSecondCentralMoment - analyticVariance) <=
      certificate.secondCentralMomentTolerance,
  );
  assert.ok(certificate.unionFailureBound <= 0.02);
  for (const normalization of oracle.normalization.cases) {
    assert.equal(normalization.return, null);
    if (normalization.stop > normalization.start) {
      const selected = normalization.values.slice(normalization.start, normalization.stop);
      assert.ok(selected.every((value) => value >= 0));
      approximatelyEqual(selected.reduce((sum, value) => sum + value, 0), 1);
    } else {
      assert.deepEqual(normalization.values, normalization.input);
    }
  }
  assert.equal(oracle.plot.primitiveCount, 1);
  assert.equal(oracle.plot.primitiveType, "Line");
  assert.match(oracle.plot.xFloatBytesSha256, /^[0-9a-f]{64}$/);
  assert.match(oracle.plot.yFloatBytesSha256, /^[0-9a-f]{64}$/);
});

test("clu-000291 benchmark ladder and current Sage.js gap are measured", () => {
  const benchmark = load("benchmark-sage-10.9.json");
  const baseline = load("sagejs-baseline.json");
  const receipt = load("receipt.json");
  assert.equal(sha256("benchmark-sage-10.9.json"), receipt.benchmarkEvidence.fixtureSha256);
  assert.equal(sha256("benchmark-sage-10.9.py"), receipt.benchmarkEvidence.scriptSha256);
  assert.equal(sha256("sagejs-baseline.json"), receipt.sageJsBaseline.fixtureSha256);
  assert.equal(sha256("probe-sagejs.cjs"), receipt.sageJsBaseline.probeSha256);
  const probe = spawnSync(
    process.execPath,
    [
      path.join(evidence, "probe-sagejs.cjs"),
      "--check",
      path.join(evidence, "sagejs-baseline.json"),
    ],
    { cwd: root, encoding: "utf8", timeout: 120_000 },
  );
  assert.equal(probe.status, 0, probe.stderr || probe.stdout);
  assert.equal(probe.stdout, "");
  assert.deepEqual(benchmark.policy.sizes, [1000, 10000, 100000, 1000000]);
  assert.equal(benchmark.policy.warmupsPerSize, 1);
  assert.equal(benchmark.policy.repetitionsPerSize, 5);
  for (const family of ["sample", "prob", "normalize"]) {
    const measurements = benchmark.measurements[family];
    assert.equal(measurements.length, 4);
    assert.ok(measurements.every((row) => row.maximumToMedian <= 1.5));
    const ratio = measurements[3].medianSeconds / measurements[2].medianSeconds;
    assert.ok(ratio <= benchmark.policy.candidateMaximum100kTo1mRatio);
    assert.ok(
      measurements[3].medianSeconds <=
        benchmark.policy.candidateCeilingsAtOneMillionSeconds[family],
    );
  }
  assert.ok(benchmark.maximumResidentKiB * 1024 <= benchmark.policy.candidatePeakResidentBytes);
  assert.equal(baseline.gaussianMixtureSymbol, "missing");
  assert.equal(baseline.timeSeriesCapabilities.mutableIndexing, true);
  assert.equal(baseline.timeSeriesCapabilities.sum, false);
  assert.notDeepEqual(
    baseline.randomValues.slice(0, 3),
    [0.16484754168544857, 0.19262661871633346, 0.6449526079804885],
  );
});

test("clu-000291 generated bounded assessment is closed and review-gated", () => {
  const assessment = load("assessment.json");
  const generated = spawnSync(
    "python3",
    [path.join(evidence, "generate_assessment.py"), "--check"],
    { cwd: root, encoding: "utf8" },
  );
  assert.equal(generated.status, 0, generated.stderr || generated.stdout);
  const validation = spawnSync(
    "python3",
    [
      "-c",
      [
        "import json,jsonschema,sys",
        "schema=json.load(open(sys.argv[1]))",
        "document=json.load(open(sys.argv[2]))",
        "jsonschema.Draft202012Validator.check_schema(schema)",
        "jsonschema.Draft202012Validator(schema).validate(document)",
      ].join(";"),
      path.join(evidence, "assessment.schema.json"),
      path.join(evidence, "assessment.json"),
    ],
    { cwd: root, encoding: "utf8" },
  );
  assert.equal(validation.status, 0, validation.stderr || validation.stdout);
  assert.match(assessment.assessmentFactSha256, /^[0-9a-f]{64}$/);
  assert.deepEqual(
    assessment.providerClueDispositions.map((row) => [row.kind, row.clueCount]),
    [
      ["historical", 0],
      ["focused", 0],
    ],
  );
  const reviewApproved = assessment.reviewReceipt.verdict === "approved";
  assert.equal(
    assessment.reviewState,
    reviewApproved ? "reviewed" : "candidate-awaiting-independent-review",
  );
  assert.equal(assessment.gates.independentReviewApproved, reviewApproved);
});

test("clu-000291 bounded work packages form a finite closed DAG", () => {
  const scope = load("scope.json");
  const receipt = load("receipt.json");
  assert.equal(receipt.disposition, "bounded-feasibility-candidate");
  assert.equal(receipt.workPackageDag.closed, true);
  assert.equal(receipt.workPackageDag.acyclic, true);
  assert.deepEqual(receipt.workPackageDag.externalDependencies, []);
  const packages = receipt.workPackages;
  const packageIds = new Set(packages.map((row) => row.id));
  assert.equal(packageIds.size, 5);
  for (const workPackage of packages) {
    assert.ok(workPackage.dependsOn.every((dependency) => packageIds.has(dependency)));
    assert.equal(workPackage.operations.length, workPackage.occurrenceIds.length);
    assert.ok(workPackage.oracleAndCertificates.length >= 2);
    assert.ok(workPackage.benchmarkLadder.runs >= 5);
    assert.deepEqual(workPackage.platformPolicy.targets, [
      "linux-x64",
      "linux-arm64",
      "macos-arm64",
      "windows-x64",
    ]);
    assert.ok(workPackage.platformPolicy.windowsFallback);
    assert.ok(workPackage.resourceEnvelope.cpuCores > 0);
    assert.ok(workPackage.resourceEnvelope.rssMiB > 0);
    assert.ok(workPackage.resourceEnvelope.diskMiB > 0);
    assert.ok(workPackage.resourceEnvelope.largestCaseSeconds > 0);
    assert.ok(workPackage.estimateImplementerDays.low > 0);
    assert.ok(workPackage.estimateImplementerDays.high >= workPackage.estimateImplementerDays.low);
    assert.equal(workPackage.acceptanceReceipt, "required-not-produced");
  }
  const implementationPackages = packages.filter(
    (row) => row.id !== "clu-000291-platform-receipts",
  );
  const assignedOperations = implementationPackages.flatMap((row) => row.operations);
  const assignedOccurrences = implementationPackages.flatMap((row) => row.occurrenceIds);
  assert.equal(assignedOperations.length, new Set(assignedOperations).size);
  assert.equal(assignedOccurrences.length, new Set(assignedOccurrences).size);
  assert.deepEqual(
    new Set(assignedOperations),
    new Set(scope.operationOccurrences.map((row) => row.id)),
  );
  assert.deepEqual(
    new Set(assignedOccurrences),
    new Set(scope.operationOccurrences.flatMap((row) => row.occurrences.map((item) => item.id))),
  );
  const totals = packages.reduce(
    (result, row) => ({
      low: result.low + row.estimateImplementerDays.low,
      high: result.high + row.estimateImplementerDays.high,
    }),
    { low: 0, high: 0 },
  );
  assert.deepEqual(totals, receipt.workPackageDag.totalImplementerDays);
  assert.deepEqual(receipt.workPackageDag.criticalPathDays, { low: 6, high: 10 });
});

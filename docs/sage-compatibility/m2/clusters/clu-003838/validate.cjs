"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const { gunzipSync } = require("node:zlib");

const repositoryRoot = path.resolve(__dirname, "../../../../..");
const { createSage } = require(path.join(repositoryRoot, "dist/tools/kernel.js"));

const clusterDirectory = __dirname;
const oracleBytes = fs.readFileSync(
  path.join(clusterDirectory, "sage-10.9-oracle.json"),
);
const oracle = JSON.parse(oracleBytes);
const assessment = JSON.parse(
  fs.readFileSync(path.join(clusterDirectory, "assessment.json"), "utf8"),
);
const schema = JSON.parse(
  fs.readFileSync(path.join(clusterDirectory, "assessment.schema.json"), "utf8"),
);

function readJsonLines(relativePath) {
  return gunzipSync(fs.readFileSync(path.join(repositoryRoot, relativePath)))
    .toString("utf8")
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
}

test("bounded receipt binds the operation, occurrences, clues, and source", () => {
  const workflow = readJsonLines(
    "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz",
  ).find((candidate) => candidate.clusterId === assessment.clusterId);
  const clues = readJsonLines(
    "docs/sage-compatibility/m2/generated/workflows/pilot-static-historical-clues.jsonl.gz",
  ).filter((clue) => clue.clusterIds.includes(assessment.clusterId));

  assert.deepEqual(assessment.scopeReceipt.operationIds, [oracle.operationId]);
  assert.deepEqual(
    workflow.selectedOperationIds,
    assessment.scopeReceipt.operationIds,
  );
  assert.equal(assessment.scopeReceipt.occurrences, 7);
  assert.deepEqual(
    workflow.source.statements.map((statement) => statement.exampleId),
    assessment.scopeReceipt.occurrenceIds,
  );
  assert.equal(new Set(assessment.scopeReceipt.occurrenceIds).size, 7);
  assert.deepEqual(
    clues.map((clue) => clue.clueId).sort(),
    [...assessment.scopeReceipt.historicalProviderClueIds].sort(),
  );
  assert.ok(
    clues.every(
      (clue) =>
        clue.sourceBlob.sha256 === assessment.scopeReceipt.sageSourceSha256,
    ),
  );
  assert.equal(
    oracle.sageSource.commit,
    assessment.measurementReceipt.sageOracle.sageCommit,
  );
  assert.equal(
    oracle.sageSource.sha256,
    assessment.scopeReceipt.sageSourceSha256,
  );
  assert.equal(
    createHash("sha256").update(oracleBytes).digest("hex"),
    assessment.measurementReceipt.sageOracle.sha256,
  );
});

test("assessment and closed schema are deterministically generated", () => {
  const check = spawnSync(
    "python3",
    [path.join(clusterDirectory, "generate_assessment.py"), "--check"],
    { cwd: repositoryRoot, encoding: "utf8" },
  );
  assert.equal(check.status, 0, check.stderr || check.stdout);
  assert.equal(
    assessment.artifactKind,
    "sagejs-m2-bounded-feasibility-assessment",
  );
  assert.equal(
    assessment.assessmentContract,
    "sagejs-m2-bounded-feasibility-v1",
  );
  assert.equal(assessment.dispositionCandidate, "bounded-feasibility");
  assert.equal(
    assessment.reviewState,
    "lane-remediated-awaiting-independent-re-review",
  );
  assert.equal(assessment.gates.reviewedDispositionCandidate, false);
  assert.deepEqual(new Set(schema.required), new Set(Object.keys(assessment)));
  assert.equal(schema.additionalProperties, false);
  assert.equal(schema.properties.dispositionCandidate.const, "bounded-feasibility");
});

test("Sage 10.9 oracle freezes the adversarial method contract", () => {
  const cases = oracle.cases;
  assert.deepEqual(cases.concrete, { status: "passed" });
  assert.deepEqual(cases.incomplete, {
    status: "raised",
    type: "AssertionError",
    message: "Not implemented method: required",
  });
  assert.equal(
    cases.firstFailureIsAlphabetical.message,
    "Not implemented method: alpha",
  );
  assert.deepEqual(cases.nonRaisingTester.messages, [
    "Not implemented method: alpha",
    "Not implemented method: zeta",
  ]);
  assert.deepEqual(cases.warningAttribute, {
    outcome: { status: "passed" },
    warningsObserved: 0,
  });
  assert.equal(cases.baseExceptionPropagates.type, "KeyboardInterrupt");
  assert.deepEqual(cases.warningFiltersAfterBaseException, {
    afterLength: cases.warningFiltersAfterBaseException.beforeLength,
    beforeLength: cases.warningFiltersAfterBaseException.beforeLength,
    restored: true,
    sentinelAction: "error",
  });
  assert.deepEqual(cases.ordinaryNotImplemented, { status: "passed" });
  assert.deepEqual(cases.caseSensitiveSubstring, { status: "passed" });
  assert.equal(
    cases.misleadingSubstring.message,
    "Not implemented method: value",
  );
});

test("provider evidence separates the selected workflow from initialization", () => {
  const workflowId = assessment.scopeReceipt.workflowId;
  const providerRows = readJsonLines(
    "docs/sage-compatibility/m2/generated/traces/native-provider-calls.jsonl.gz",
  ).filter((row) => row.workflowId === workflowId);
  const processRows = readJsonLines(
    "docs/sage-compatibility/m2/generated/traces/process-events.jsonl.gz",
  ).filter((row) => row.workflowId === workflowId);
  const interposer = JSON.parse(
    gunzipSync(
      fs.readFileSync(
        path.join(
          repositoryRoot,
          "docs/sage-compatibility/m2/generated/traces/native-interposer-manifest.json.gz",
        ),
      ),
    ),
  );
  const selected = { gap: 0, pari: 0, singular: 0 };
  const initialization = { gap: 0, pari: 0, singular: 0 };
  for (const row of providerRows) {
    const target =
      row.tracePhase === "initialization" ? initialization : selected;
    target[row.providerId] += row.count;
  }
  assert.deepEqual(Object.keys(interposer.symbolsByProvider).sort(), [
    "gap",
    "pari",
    "singular",
  ]);
  assert.deepEqual(selected, { gap: 0, pari: 0, singular: 0 });
  assert.deepEqual(initialization, { gap: 0, pari: 11, singular: 4 });
  assert.equal(providerRows.length, 13);
  assert.equal(processRows.length, 6);
  assert.deepEqual(
    assessment.measurementReceipt.providers.selectedWorkflowCalls,
    selected,
  );
  assert.deepEqual(
    assessment.measurementReceipt.providers.initializationOnlyCalls,
    initialization,
  );
  assert.deepEqual(assessment.providerPolicy.collectorUncoveredProviders, [
    "maxima",
  ]);
  const maxima = assessment.historicalProviderResolution.find(
    (row) => row.providerId === "maxima",
  );
  assert.equal(maxima.selectedWorkflowCalls, null);
  assert.match(maxima.disposition, /no-numeric-dynamic-claim/);
});

test("every static clue has an explicit allowed disposition", () => {
  const allowed = new Set([
    "observed",
    "unobserved",
    "unreachable",
    "data-only",
    "optional",
    "unresolved",
  ]);
  const expected = new Set(
    assessment.scopeReceipt.historicalProviderClueIds,
  );
  const rows = assessment.staticClueResolutions;
  assert.equal(rows.length, 17);
  assert.deepEqual(new Set(rows.map((row) => row.clueId)), expected);
  for (const row of rows) {
    assert.ok(allowed.has(row.disposition));
    assert.equal(row.disposition, "unreachable");
    assert.equal(row.path, "src/sage/structure/sage_object.pyx");
    assert.ok(row.line > 633);
    assert.match(row.owner, /^SageObject\./);
    assert.match(row.reason, /does not call its body/);
    assert.ok(row.traceQualifier);
  }
});

test("finite implementation packages form a closed acyclic DAG", () => {
  const packages = new Map(
    assessment.workPackages.map((workPackage) => [workPackage.id, workPackage]),
  );
  assert.deepEqual(new Set(packages.keys()), new Set([
    "wp-003838-distinct-sage-object",
    "wp-003838-instance-tester",
    "wp-003838-abstract-method",
    "wp-003838-lazy-attribute",
    "wp-003838-test-not-implemented",
  ]));
  const visiting = new Set();
  const visited = new Set();
  const visit = (id) => {
    assert.ok(packages.has(id), `missing package ${id}`);
    assert.ok(!visiting.has(id), `dependency cycle at ${id}`);
    if (visited.has(id)) return;
    visiting.add(id);
    const row = packages.get(id);
    for (const dependency of row.dependsOn) visit(dependency);
    visiting.delete(id);
    visited.add(id);
    assert.ok(row.oraclePlan);
    assert.ok(row.benchmarkPlan);
    assert.ok(row.platformPlan);
    assert.ok(row.resourceEnvelope);
  };
  for (const id of packages.keys()) visit(id);
  assert.equal(visited.size, 5);
  assert.equal(
    assessment.implementationReceipts.benchmark.status,
    "not-run-no-implementation",
  );
  assert.equal(
    assessment.implementationReceipts.fallback.status,
    "not-run-no-implementation",
  );
  assert.deepEqual(
    Object.keys(assessment.implementationReceipts.platforms).sort(),
    ["linux-arm64", "linux-x64", "macos-arm64", "windows-x64"],
  );
  assert.deepEqual(assessment.effort.implementationForecast, {
    acyclic: true,
    criticalPathPersonDays: { high: 5, low: 2.5 },
    dependencyIdsClosed: true,
    packageCount: 5,
    totalPersonDays: { high: 7, low: 3.5 },
  });
});

test("current object alias proves the bounded-feasibility blocker", async (t) => {
  const session = await createSage();
  t.after(() => session.close());
  const result = await session.evaluate(
    [
      "print(SageObject is object)",
      "print(hasattr(object(), '_test_not_implemented_methods'))",
      "print(hasattr(SageObject(), '_test_not_implemented_methods'))",
    ].join("\n"),
  );
  assert.equal(result.stdout.trim(), "True\nFalse\nFalse");
  assert.equal(assessment.dispositionCandidate, "bounded-feasibility");
  assert.equal(assessment.compatibilityGap.status, "preserved-not-implemented");
  assert.equal(assessment.sourceModeReceipt.byteIdentical, true);
});

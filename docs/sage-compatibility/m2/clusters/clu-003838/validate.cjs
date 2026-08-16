"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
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

  assert.deepEqual(assessment.operationIds, [oracle.operationId]);
  assert.deepEqual(workflow.selectedOperationIds, assessment.operationIds);
  assert.equal(assessment.occurrenceCount, 7);
  assert.deepEqual(
    workflow.source.statements.map((statement) => statement.exampleId),
    assessment.occurrenceIds,
  );
  assert.equal(new Set(assessment.occurrenceIds).size, 7);
  assert.deepEqual(
    clues.map((clue) => clue.clueId).sort(),
    [...assessment.staticClues.ids].sort(),
  );
  assert.ok(
    clues.every(
      (clue) => clue.sourceBlob.sha256 === assessment.evidence.sageSourceSha256,
    ),
  );
  assert.equal(oracle.sageSource.commit, assessment.evidence.sageSourceCommit);
  assert.equal(oracle.sageSource.sha256, assessment.evidence.sageSourceSha256);
  assert.equal(
    createHash("sha256").update(oracleBytes).digest("hex"),
    assessment.evidence.sageOracleSha256,
  );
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
  assert.deepEqual(cases.ordinaryNotImplemented, { status: "passed" });
  assert.deepEqual(cases.caseSensitiveSubstring, { status: "passed" });
  assert.equal(
    cases.misleadingSubstring.message,
    "Not implemented method: value",
  );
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
  assert.equal(assessment.finalDisposition, "reviewed-bounded-feasibility");
});

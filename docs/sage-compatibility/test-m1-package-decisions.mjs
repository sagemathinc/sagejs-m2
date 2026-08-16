#!/usr/bin/env node

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import {
  buildPackageDecisions,
  validateDecisionRecords,
} from "./generate-m1-package-decisions.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const OUTPUT = resolve(HERE, "generated/sage-10.9/package-decisions.seed.jsonl");
const SUMMARY = resolve(HERE, "generated/sage-10.9/package-decisions.summary.json");
const SUMMARY_MD = resolve(HERE, "generated/sage-10.9/package-decisions.summary.md");
const SCHEMA = resolve(HERE, "package-decisions.schema.json");

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

const built = await buildPackageDecisions();
const [outputText, summaryText, summaryMarkdown, schemaText] = await Promise.all([
  readFile(OUTPUT, "utf8"),
  readFile(SUMMARY, "utf8"),
  readFile(SUMMARY_MD, "utf8"),
  readFile(SCHEMA, "utf8"),
]);
const records = outputText.trimEnd().split("\n").map(JSON.parse);
const summary = JSON.parse(summaryText);
const schema = JSON.parse(schemaText);

assert.equal(outputText, built.outputText, "generated JSONL must be byte-deterministic");
assert.equal(summaryText, built.summaryText, "generated summary must be byte-deterministic");
assert.equal(summaryMarkdown, built.summaryMarkdown, "generated Markdown summary must be byte-deterministic");
assert.equal(schema.$schema, "https://json-schema.org/draft/2020-12/schema");
assert.equal(records.length, 437);
assert.equal(new Set(records.map((record) => record.package)).size, 437);
assert.deepEqual(records.map((record) => record.package), [...records.map((record) => record.package)].sort());
assert.equal(records.filter((record) => record.priority.mathMarked).length, 163);
assert.equal(records.filter((record) => record.priority.forbiddenDependencyPath).length, 24);
assert.equal(records.filter((record) => record.proposedSagejsRoute.disposition === "accepted").length, 8);
assert.equal(summary.output.sha256, sha256(outputText));
assert.equal(summary.counts.packages, 437);
assert.equal(summary.counts.mathMarked, 163);
assert.equal(summary.counts.forbiddenDependencyPath, 24);
assert.equal(summary.acceptanceInvariants.acceptedForbiddenPathsWithoutRemovalEvidence, 0);
assert.deepEqual(summary.acceptanceInvariants.forbiddenProviderFamilies, ["gap", "maxima", "pari", "singular"]);
assert.deepEqual(summary.acceptanceInvariants.forbiddenProviderPackageRecords, ["gap", "gap3", "maxima", "pari", "singular"]);
assert.equal(summary.acceptanceInvariants.forbiddenProviderFamilyCount, 4);
assert.equal(summary.acceptanceInvariants.forbiddenProviderPackageRecordCount, 5);

for (const packageName of ["pari", "singular", "gap", "gap3", "maxima"]) {
  const record = records.find((candidate) => candidate.package === packageName);
  assert(record, `missing forbidden provider ${packageName}`);
  assert.equal(record.proposedSagejsRoute.route, "offline-oracle-and-source-study-only");
  assert.equal(record.proposedSagejsRoute.disposition, "rejected");
  assert.equal(record.proposedSagejsRoute.status, "reviewed");
}

const eclib = records.find((record) => record.package === "eclib");
assert(eclib);
assert.equal(eclib.proposedSagejsRoute.route, "fork-remove-forbidden-dependency");
assert.equal(eclib.proposedSagejsRoute.disposition, "blocked");
assert.equal(eclib.proposedSagejsRoute.status, "unresolved");
assert.equal(eclib.proposedSagejsRoute.forbiddenDependencyRemoval.required, true);
assert.equal(eclib.proposedSagejsRoute.forbiddenDependencyRemoval.status, "not-evidenced");

const decisionFields = [
  "functionalRole",
  "taxonomyPortfolios",
  "featureTags",
  "licenseAssessment",
  "platformAssessment",
  "proposedSagejsRoute",
];
const spdxAllowlist = new Set(schema.properties.licenseAssessment.properties.spdxIdentifiers.items.enum);
for (const record of records) {
  const reviewedFields = [];
  for (const field of decisionFields) {
    assert(record[field].status);
    assert(Array.isArray(record[field].evidence));
    assert("reviewer" in record[field]);
    assert(Array.isArray(record[field].unresolvedReasons));
    if (record[field].status === "reviewed") {
      reviewedFields.push(field);
      assert(record[field].reviewer, `${record.package}.${field}: reviewed field needs reviewer`);
      assert.equal(record[field].unresolvedReasons.length, 0, `${record.package}.${field}: reviewed field cannot be unresolved`);
      assert(record[field].evidence.some((item) => item.kind === "reviewed-provider-decision"), `${record.package}.${field}: reviewed field needs reviewed evidence`);
    } else {
      assert.equal(record[field].reviewer, null, `${record.package}.${field}: non-reviewed field cannot name a reviewer`);
    }
  }
  assert.deepEqual(record.review.reviewedFields, reviewedFields.sort(), `${record.package}: reviewedFields mismatch`);
  assert.deepEqual(record.unresolved, decisionFields.flatMap((field) => record[field].unresolvedReasons), `${record.package}: unresolved concatenation mismatch`);
  assert.notEqual(record.licenseAssessment.status, "reviewed", `${record.package}: free-text license evidence is not clearance`);
  assert.equal(record.licenseAssessment.reviewer, null);
  assert.equal(record.licenseAssessment.clearance.status, "not-provided");
  assert.deepEqual(record.licenseAssessment.clearance.evidence, []);
  assert(["review-required", "restricted-review-required", "unknown"].includes(record.licenseAssessment.redistribution));
  for (const identifier of record.licenseAssessment.spdxIdentifiers) {
    assert(spdxAllowlist.has(identifier), `${record.package}: non-allowlisted SPDX candidate ${identifier}`);
    assert(!identifier.toLowerCase().includes("compatible"));
  }
}

const gmp = records.find((record) => record.package === "gmp");
assert(gmp);
assert.equal(gmp.licenseAssessment.status, "proposed");
assert.equal(gmp.licenseAssessment.clearance.status, "not-provided");
assert(gmp.licenseAssessment.evidence.some((item) => item.kind === "reviewed-provider-decision"));

const nauty = records.find((record) => record.package === "nauty");
assert(nauty);
assert.deepEqual(nauty.licenseAssessment.spdxIdentifiers, []);
assert.equal(nauty.licenseAssessment.declarationClassification, "custom-or-ambiguous");
assert(nauty.licenseAssessment.expressionFlags.includes("custom-token"));

const openssl = records.find((record) => record.package === "openssl");
assert(openssl);
assert.deepEqual(openssl.licenseAssessment.spdxIdentifiers, ["Apache-2.0"]);
assert.equal(openssl.licenseAssessment.declarationClassification, "spdx-single-candidate");

const pariElldata = records.find((record) => record.package === "pari_elldata");
assert(pariElldata);
assert.deepEqual(pariElldata.licenseAssessment.spdxIdentifiers, ["GPL-2.0-or-later"]);
assert.equal(pariElldata.licenseAssessment.declarationClassification, "spdx-single-candidate");

const fflasFfpack = records.find((record) => record.package === "fflas_ffpack");
assert(fflasFfpack);
assert.deepEqual(fflasFfpack.licenseAssessment.spdxIdentifiers, ["LGPL-2.1-or-later"]);
assert.equal(fflasFfpack.licenseAssessment.declarationClassification, "custom-or-ambiguous");
assert(fflasFfpack.licenseAssessment.expressionFlags.includes("custom-token"));
assert(fflasFfpack.licenseAssessment.expressionFlags.includes("compound"));

const unsafe = structuredClone(records);
const unsafeEclib = unsafe.find((record) => record.package === "eclib");
unsafeEclib.proposedSagejsRoute.disposition = "accepted";
assert.throws(
  () => validateDecisionRecords(unsafe, built.sourceRecords, built.portfolios),
  /accepted route has an unevidenced transitive forbidden-provider path/,
);

const inconsistent = structuredClone(records);
inconsistent[0].unresolved = [];
assert.throws(
  () => validateDecisionRecords(inconsistent, built.sourceRecords, built.portfolios),
  /unresolved list is not the ordered concatenation/,
);

const unsupportedSpdx = structuredClone(records);
unsupportedSpdx[0].licenseAssessment.spdxIdentifiers.push("GPL-compatible");
assert.throws(
  () => validateDecisionRecords(unsupportedSpdx, built.sourceRecords, built.portfolios),
  /SPDX identifier is not allowlisted/,
);

const reviewedWithoutEvidence = structuredClone(records);
const reviewedRecord = reviewedWithoutEvidence.find((record) => record.functionalRole.status === "reviewed");
reviewedRecord.functionalRole.evidence = reviewedRecord.functionalRole.evidence.filter((item) => item.kind !== "reviewed-provider-decision");
assert.throws(
  () => validateDecisionRecords(reviewedWithoutEvidence, built.sourceRecords, built.portfolios),
  /reviewed functionalRole lacks reviewed decision evidence/,
);

execFileSync("python", [resolve(HERE, "test_m1_package_decisions_schema.py")], {
  stdio: "inherit",
});

const duplicate = structuredClone(records);
duplicate[1].package = duplicate[0].package;
assert.throws(
  () => validateDecisionRecords(duplicate, built.sourceRecords, built.portfolios),
  /duplicate package decision record/,
);

process.stdout.write("package decision generator and invariants pass\n");

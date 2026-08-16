#!/usr/bin/env node

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

import {
  buildPackageAuditComposite,
  classifyArtifact,
  platformRouteClass,
  sourceFormClass,
  validateCompositeRecords,
} from "./generate.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const GENERATED = resolve(HERE, "../generated/sage-10.9/package-audit-composite");

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

assert.equal(sourceFormClass([]), "none");
assert.equal(
  sourceFormClass([{ value: "example.tar.gz", wheelTags: null }]),
  "source-archive",
);
assert.equal(
  sourceFormClass([{ value: "example-py3-none-any.whl", wheelTags: null }]),
  "wheel",
);
assert.equal(
  sourceFormClass([
    { value: "example.tar.gz", wheelTags: null },
    { value: "example-py3-none-any.whl", wheelTags: { platform: "any" } },
  ]),
  "mixed",
);
assert.equal(sourceFormClass([{ value: "example.spkg", wheelTags: null }]), "other");
assert.equal(classifyArtifact(null), "other");

const first = await buildPackageAuditComposite();
const second = await buildPackageAuditComposite();
assert.deepEqual(first.outputBytes, second.outputBytes, "uncompressed output is deterministic");
assert.deepEqual(first.compressed, second.compressed, "gzip output is deterministic");
assert.equal(first.manifestText, second.manifestText, "manifest is deterministic");
assert.equal(first.rows.length, 437);
assert.equal(new Set(first.rows.map((row) => row.package)).size, 437);
assert.deepEqual(first.manifest.counts.packageTypeClass, {
  base: 1,
  experimental: 8,
  optional: 157,
  standard: 271,
});
assert.deepEqual(first.manifest.counts.mathMarkerClass, { false: 274, true: 163 });
assert.deepEqual(first.manifest.counts.sourceFormClass, {
  mixed: 2,
  none: 64,
  other: 1,
  "source-archive": 236,
  wheel: 134,
});
assert.deepEqual(first.manifest.counts.licenseClass, {
  absent: 70,
  "compound-or-multiple": 11,
  "custom-or-ambiguous": 157,
  "spdx-single-candidate": 199,
});
assert(Object.values(first.manifest.gates).every(Boolean));

const clarabel = first.rows.find((row) => row.package === "clarabel");
assert(clarabel);
assert.equal(clarabel.sourceFormClass, "mixed");
const planarity = first.rows.find((row) => row.sourceFormClass === "other");
assert(planarity);
assert.equal(planarity.rawEvidence.packageManifest.declared.artifacts[0].value.endsWith(".spkg"), true);
const pari = first.rows.find((row) => row.package === "pari");
assert(pari);
assert.equal(
  pari.platformRouteClass,
  "offline-oracle-and-source-study-only|rejected|platform-reviewed",
);
assert.equal(pari.platformRouteClass, platformRouteClass(pari.rawEvidence.packageDecision));

const onDiskCompressed = await readFile(resolve(GENERATED, "package-audit-records.jsonl.gz"));
const onDiskManifest = await readFile(resolve(GENERATED, "manifest.json"), "utf8");
assert.deepEqual(onDiskCompressed, first.compressed, "checked-in gzip is stale");
assert.equal(onDiskManifest, first.manifestText, "checked-in manifest is stale");
assert.deepEqual(gunzipSync(onDiskCompressed), first.outputBytes);
assert.equal(first.manifest.artifacts[0].compressedSha256, sha256(onDiskCompressed));
assert.equal(first.manifest.artifacts[0].uncompressedSha256, sha256(first.outputBytes));

const hashDrift = structuredClone(first.rows);
hashDrift[0].inputRecords.packageManifest.recordSha256 = "0".repeat(64);
assert.throws(
  () =>
    validateCompositeRecords(
      hashDrift,
      first.inputRows.packageManifests,
      first.inputRows.packageDecisions,
    ),
  /package manifest record hash drift/,
);

const omission = structuredClone(first.rows);
omission.pop();
assert.throws(
  () =>
    validateCompositeRecords(
      omission,
      first.inputRows.packageManifests,
      first.inputRows.packageDecisions,
    ),
  /expected 437 composite rows/,
);

const duplicateInputs = structuredClone(first.inputRows.packageDecisions);
duplicateInputs[1].name = duplicateInputs[0].name;
assert.throws(
  () => validateCompositeRecords(first.rows, first.inputRows.packageManifests, duplicateInputs),
  /duplicate package decision input name/,
);

execFileSync("python", [resolve(HERE, "test_schema.py")], { stdio: "inherit" });
execFileSync(process.execPath, [resolve(HERE, "generate.mjs"), "--check"], {
  stdio: "inherit",
});
process.stdout.write("package audit composite generation and invariants pass\n");

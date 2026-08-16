import assert from "node:assert/strict";
import { createReadStream } from "node:fs";
import { readFile } from "node:fs/promises";
import { createInterface } from "node:readline";
import { createGunzip } from "node:zlib";

import {
  artifactSources,
  classifyDataset,
  columnsFor,
  computedValue,
  fetchArtifactSource,
  filterRecords,
  groupNumberedArtifacts,
  manifestDatasets,
  manifestIdentity,
  packageWarnings,
  parseJsonl,
  recordSearchText,
  summaryCards,
} from "./m1-viewer.mjs";

const fixture = JSON.parse(await readFile(new URL("m1-viewer.fixtures.json", import.meta.url), "utf8"));
const records = parseJsonl(fixture.jsonl);

assert.equal(records.length, 2);
assert.throws(() => parseJsonl("{bad}\n"), /line 1/);
assert.equal(classifyDataset("package-manifests.jsonl"), "package");
assert.equal(classifyDataset("documented-python-domain-objects.jsonl"), "sphinx");
assert.equal(classifyDataset("reviewed-clusters.jsonl.gz"), "cluster");
assert.equal(classifyDataset("native-doctests.jsonl.gz"), "doctest");
assert.equal(classifyDataset("canonical-operations-000.jsonl.gz"), "canonical_operation");
assert.equal(classifyDataset("proposed-assignments-000.jsonl.gz"), "proposal_assignment");
assert.equal(classifyDataset("reviewed-assignments-000.jsonl.gz"), "review_assignment");
assert.equal(columnsFor("sagejs-provider-platform.jsonl")[0][0], "Fact ID");
assert.deepEqual(columnsFor("proposed-assignments-000.jsonl.gz").map(([label]) => label), ["Occurrence", "Proposal", "Status", "Record type"]);
assert.deepEqual(columnsFor("reviewed-assignments-000.jsonl.gz").map(([label]) => label), ["Occurrence", "Disposition", "Reason", "Record type"]);
assert.deepEqual(columnsFor("canonical-operations-000.jsonl.gz").map(([label]) => label), ["Operation", "Type", "Status", "Portfolio", "Occurrences", "Source module"]);

assert.deepEqual(computedValue(records[0], "$dependencies"), ["pari"]);
assert.equal(computedValue(records[0], "$policy"), "FORBIDDEN PATH (1)");
assert.equal(packageWarnings(records[0]).warning, true);
assert.equal(packageWarnings(records[1]).warning, false);
assert.deepEqual(filterRecords(records, "ECLIB"), [records[0]]);
assert.deepEqual(filterRecords(records, "", "declared.type", "standard"), [records[1]]);
assert.match(recordSearchText(fixture.surface), /affinespace/);
assert.equal(computedValue(fixture.surface, "$providers")[0], "FLINT");
const forbiddenProvider = { policyEvidence: { forbiddenProviderPackage: true, forbiddenDependencyPaths: [] } };
assert.equal(packageWarnings(forbiddenProvider).forbiddenProvider, true);
assert.equal(computedValue(forbiddenProvider, "$policy"), "FORBIDDEN PROVIDER");

const sources = artifactSources(fixture.manifest.artifacts[1], "https://example.test/data/");
assert.equal(sources.length, 2);
assert.equal(sources[1].url, "https://example.test/data/native-doctests-001.jsonl.gz");
assert.equal(sources[1].rows, 10);
assert.equal(sources[0].bytes, 120);
assert.equal(sources[0].sha256, "abc");
assert.equal(sources[0].uncompressedSha256, "def");
assert.equal(groupNumberedArtifacts([
  { name: "examples-001.jsonl.gz", rows: 2, compressedBytes: 10 },
  { name: "examples-002.jsonl.gz", rows: 3, compressedBytes: 11 },
  { name: "other-001.jsonl.gz", rows: 1, compressedBytes: 5 },
])[0].rows, 5);

const datasets = manifestDatasets(fixture.manifest, "https://example.test/data/manifest.json", "Fixture");
assert.equal(datasets.length, 2);
assert.equal(datasets[0].kind, "package");
assert.equal(datasets[1].sources.length, 2);

const cards = summaryCards({ sage: { manifest: fixture.manifest } });
assert.deepEqual(cards, [
  ["Sage reference areas", 78],
  ["Forbidden dependency paths", 1, "warning"],
]);

// Smoke-test the adapters against the checked-in manifests without loading their
// large JSONL artifacts. This also guards the viewer's no-eager-corpus contract.
const sageManifest = JSON.parse(await readFile(new URL("generated/sage-10.9/manifest.json", import.meta.url), "utf8"));
const sagejsManifest = JSON.parse(await readFile(new URL("generated/sagejs-950f0134/manifest.json", import.meta.url), "utf8"));
const sphinxManifest = JSON.parse(await readFile(new URL("generated/sage-10.9/sphinx/sphinx-manifest.json", import.meta.url), "utf8"));
const actualDatasets = [
  ...manifestDatasets(sageManifest, "https://example.test/sage/manifest.json", "Sage"),
  ...manifestDatasets(sagejsManifest, "https://example.test/sagejs/manifest.json", "Sage.js"),
  ...manifestDatasets(sphinxManifest, "https://example.test/sphinx/manifest.json", "Sphinx"),
];
for (const expectedKind of ["package", "export", "surface", "evidence", "provider", "link", "sphinx"]) {
  assert.ok(actualDatasets.some(({ kind }) => kind === expectedKind), `missing ${expectedKind} adapter`);
}
assert.ok(actualDatasets.every(({ sources }) => sources.length >= 1));
assert.ok(actualDatasets.some(({ kind, sources }) => kind === "doctest" && sources.length > 1 && sources[0].url.includes("/native-doctests/")));

const compressed = Buffer.from("H4sIAAAAAAACAwXBMQrDMAxA0b2nCH+taSFLQXOP0UVJDBEY2VhOl5C7570T2xC0tF1JuA77569Fq2HDqiP0w12Xkkk0HTtC9PWtrx6DRDHPyCcR9ehrRpin5zT/nOtxA/PETwFdAAAA", "base64");
const exactSource = {
  name: "fixture.jsonl.gz",
  url: "https://example.test/fixture.jsonl.gz",
  bytes: 105,
  sha256: "dc8fdec4302623ae2d5c77483c9671c591bf39cac3438069f2b6cbb9ffef27e5",
  uncompressedBytes: 93,
  uncompressedSha256: "b6873346a55ed25477a3e30ae237e1f2eaefbed408a6b4cf884f50f80707f8fc",
};
const decoded = await fetchArtifactSource(
  exactSource,
  async () => new Response(compressed),
);
assert.equal(decoded.gzip, true);
assert.equal(decoded.records.length, 1);
assert.equal(decoded.hash, exactSource.sha256);
assert.equal(decoded.uncompressedHash, exactSource.uncompressedSha256);
await assert.rejects(
  fetchArtifactSource(exactSource, async () => new Response(compressed.subarray(0, -1))),
  /Byte-count mismatch/,
);
const corrupted = Buffer.from(compressed);
corrupted[20] ^= 1;
await assert.rejects(fetchArtifactSource(exactSource, async () => new Response(corrupted)), /SHA-256 mismatch/);
await assert.rejects(
  fetchArtifactSource(exactSource, async () => new Response(compressed), null),
  /WebCrypto is unavailable/,
);
await assert.rejects(
  fetchArtifactSource({ ...exactSource, sha256: undefined, uncompressedSha256: "0".repeat(64) }, async () => new Response(compressed)),
  /Uncompressed SHA-256 mismatch/,
);
await assert.rejects(
  fetchArtifactSource({ ...exactSource, uncompressedBytes: 92 }, async () => new Response(compressed)),
  /Uncompressed byte-count mismatch/,
);

async function firstGzipRecord(relative, predicate = () => true) {
  const input = createReadStream(new URL(relative, import.meta.url));
  const lines = createInterface({ input: input.pipe(createGunzip()), crlfDelay: Infinity });
  for await (const line of lines) {
    lines.close();
    input.destroy();
    if (line) {
      const record = JSON.parse(line);
      if (predicate(record)) return record;
    }
  }
  throw new Error(`No rows in ${relative}`);
}

const actualSphinx = await firstGzipRecord("generated/sage-10.9/sphinx/documented-python-domain-objects.jsonl.gz");
assert.equal(computedValue(actualSphinx, "$module"), actualSphinx.documentedByModule);
assert.equal(computedValue(actualSphinx, "$source"), actualSphinx.renderedSource);

const actualDoctest = await firstGzipRecord("generated/sage-10.9/native-doctests/native-doctest-examples-001.jsonl.gz");
assert.equal(computedValue(actualDoctest, "$status"), actualDoctest.nativeDisposition);
assert.equal(computedValue(actualDoctest, "$source"), actualDoctest.path);
assert.equal(computedValue(actualDoctest, "$input"), actualDoctest.source);

const actualOperation = await firstGzipRecord("generated/sage-10.9/clusters/canonical-operations-000.jsonl.gz");
assert.equal(computedValue(actualOperation, "$identity"), actualOperation.publicName);
assert.equal(computedValue(actualOperation, "$status"), "canonical-operation");
assert.equal(computedValue(actualOperation, "$source"), actualOperation.module);
assert.equal(computedValue(actualOperation, "$size"), actualOperation.occurrenceIds.length);

const actualDoctestOperation = await firstGzipRecord(
  "generated/sage-10.9/clusters/canonical-operations-000.jsonl.gz",
  (record) => record.kind === "doctest-block",
);
assert.equal(computedValue(actualDoctestOperation, "$identity"), actualDoctestOperation.doctestName);
assert.equal(computedValue(actualDoctestOperation, "$objectType"), "doctest-block");
assert.equal(computedValue(actualDoctestOperation, "$status"), "canonical-operation");
assert.equal(computedValue(actualDoctestOperation, "$source"), actualDoctestOperation.module);
assert.equal(computedValue(actualDoctestOperation, "$size"), actualDoctestOperation.occurrenceIds.length);

const actualProposal = await firstGzipRecord("generated/sage-10.9/clusters/proposed-clusters-000.jsonl.gz");
assert.equal(computedValue(actualProposal, "$status"), actualProposal.status);
assert.equal(computedValue(actualProposal, "$size"), actualProposal.operationCount);
assert.equal(computedValue(actualProposal, "$source"), actualProposal.affinitySignals.sourceNeighborhood);

const actualProposedAssignment = await firstGzipRecord("generated/sage-10.9/clusters/proposed-assignments-000.jsonl.gz");
assert.equal(computedValue(actualProposedAssignment, "$identity"), actualProposedAssignment.occurrenceId);
assert.equal(computedValue(actualProposedAssignment, "$source"), actualProposedAssignment.proposalId);
assert.equal(computedValue(actualProposedAssignment, "$status"), actualProposedAssignment.status);
assert.equal(computedValue(actualProposedAssignment, "$objectType"), "proposed-assignment");

const actualReviewedAssignment = await firstGzipRecord("generated/sage-10.9/clusters/reviewed-assignments-000.jsonl.gz");
assert.equal(computedValue(actualReviewedAssignment, "$identity"), actualReviewedAssignment.occurrenceId);
assert.equal(computedValue(actualReviewedAssignment, "$status"), actualReviewedAssignment.disposition);
assert.equal(computedValue(actualReviewedAssignment, "$reason"), actualReviewedAssignment.reasonCode);
assert.equal(computedValue(actualReviewedAssignment, "$objectType"), "reviewed-assignment");

const clusterManifest = JSON.parse(await readFile(new URL("generated/sage-10.9/clusters/manifest.json", import.meta.url), "utf8"));
assert.match(manifestIdentity({ id: "clusters", manifest: clusterManifest }), /M1 clusters · Sage [0-9a-f]{12} · Sage\.js [0-9a-f]{12}/);
const actualCards = summaryCards({
  sage: { manifest: sageManifest },
  sagejs: { manifest: sagejsManifest },
  sphinx: { manifest: sphinxManifest },
  clusters: { manifest: clusterManifest },
});
assert.ok(actualCards.some(([label, value]) => label === "Native doctest examples" && value > 400_000));
assert.ok(actualCards.some(([label, value]) => label === "Canonical operations" && value > 30_000));

console.log("m1-viewer deterministic helper tests: pass");

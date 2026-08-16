#!/usr/bin/env node

/** Merge independently reviewed M1 proposal slices without weakening provenance.
 *
 * The generated proposal order and the six reviewer ID ranges are part of the
 * review protocol.  This tool refuses gaps, overlaps, a different census
 * manifest, or a fragment that silently reviews a proposal from another slice.
 */

import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { readFile, readdir, writeFile } from "node:fs/promises";
import { basename, dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const EXPECTED_MANIFEST_SHA256 = "23e12e2ab61cee85d74b422cdb4b1a424fc10f549612f9b3e3dedc06b0cc16e6";
const DEFAULT_RANGES = [
  [0, 981],
  [982, 1963],
  [1964, 2945],
  [2946, 3927],
  [3928, 4909],
  [4910, 5892],
];
const UNRESOLVED_REASONS = new Set([
  "ambiguous-capability-boundary",
  "insufficient-source-provenance",
  "missing-documentation-context",
  "missing-native-doctest-input",
]);

const sha256 = (value) => createHash("sha256").update(value).digest("hex");
const canonical = (value) => {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
};

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function readJson(path) {
  return JSON.parse(await readFile(path, "utf8"));
}

async function readShards(root, artifacts, label) {
  const records = [];
  for (const artifact of artifacts) {
    const compressed = await readFile(join(root, artifact.name));
    assert(compressed.length === artifact.compressedBytes, `${artifact.name}: compressed byte count differs`);
    assert(sha256(compressed) === artifact.compressedSha256, `${artifact.name}: compressed digest differs`);
    const plain = gunzipSync(compressed);
    assert(plain.length === artifact.uncompressedBytes, `${artifact.name}: uncompressed byte count differs`);
    assert(sha256(plain) === artifact.uncompressedSha256, `${artifact.name}: uncompressed digest differs`);
    const rows = plain.toString("utf8").trimEnd().split("\n").filter(Boolean).map(JSON.parse);
    assert(rows.length === artifact.rows, `${artifact.name}: row count differs`);
    records.push(...rows);
  }
  assert(new Set(records.map((item) => item.id)).size === records.length, `duplicate ${label} identity`);
  return records;
}

async function readClusterFrame(manifestPath, expectedManifestSha256) {
  const manifestBytes = await readFile(manifestPath);
  assert(sha256(manifestBytes) === expectedManifestSha256, `${manifestPath}: unexpected cluster manifest digest`);
  const manifest = JSON.parse(manifestBytes);
  const root = dirname(manifestPath);
  const proposalArtifacts = manifest.artifacts
    .filter((item) => /^proposed-clusters-[0-9]+\.jsonl\.gz$/.test(item.name))
    .sort((left, right) => left.name.localeCompare(right.name));
  const operationArtifacts = manifest.artifacts
    .filter((item) => /^canonical-operations-[0-9]+\.jsonl\.gz$/.test(item.name))
    .sort((left, right) => left.name.localeCompare(right.name));
  const occurrenceArtifacts = manifest.artifacts
    .filter((item) => /^input-occurrences-[0-9]+\.jsonl\.gz$/.test(item.name))
    .sort((left, right) => left.name.localeCompare(right.name));
  assert(proposalArtifacts.length > 0, `${manifestPath}: no proposed cluster shards`);
  assert(operationArtifacts.length > 0, `${manifestPath}: no canonical operation shards`);
  assert(occurrenceArtifacts.length > 0, `${manifestPath}: no input occurrence shards`);
  const proposals = await readShards(root, proposalArtifacts, "proposal");
  const operations = await readShards(root, operationArtifacts, "operation");
  const occurrences = await readShards(root, occurrenceArtifacts, "occurrence");
  assert(proposals.length === manifest.counts.generatedProposals, "proposal frame differs from manifest count");
  assert(operations.length === manifest.counts.canonicalOperations, "operation frame differs from manifest count");
  assert(occurrences.length === manifest.counts.occurrences, "occurrence frame differs from manifest count");
  const proposedOperationIds = proposals.flatMap((item) => item.operationIds).sort();
  const operationIds = operations.map((item) => item.id).sort();
  assert(canonical(proposedOperationIds) === canonical(operationIds), "generated proposals do not partition the exact canonical operation frame");
  const operationOccurrenceIds = operations.flatMap((item) => item.occurrenceIds).sort();
  const occurrenceIds = occurrences.map((item) => item.id).sort();
  assert(canonical(operationOccurrenceIds) === canonical(occurrenceIds), "canonical operations do not partition the exact occurrence frame");
  return { manifest, proposals, operations };
}

function expectedClusterId(index) {
  return `clu-${String(index + 1).padStart(6, "0")}`;
}

function assertReview(review, label, sliceIndex) {
  assert(review && typeof review === "object" && !Array.isArray(review), `${label}: review must be an object`);
  assert(Object.keys(review).every((key) => ["reviewedBy", "revision", "notes"].includes(key)), `${label}: unsupported review property`);
  assert(review.reviewedBy === `codex-cluster-review-slice-${sliceIndex}`, `${label}: unexpected reviewer identity`);
  assert(review.revision === "c7ebc850/23e12e2a", `${label}: unexpected review revision`);
  if (review.notes !== undefined) assert(typeof review.notes === "string", `${label}: review notes must be text`);
}

function validateFragment(fragment, sliceIndex, range, proposals, operationById, portfolioIds, target) {
  const [start, end] = range;
  const expectedCount = end - start + 1;
  assert(fragment.schemaVersion === 1 && fragment.reviewKind === "m1-cluster-review", `slice ${sliceIndex}: unsupported review contract`);
  assert(Object.keys(fragment).every((key) => ["$schema", "schemaVersion", "reviewKind", "target", "clusters", "unresolved", "dependencyEdges"].includes(key)), `slice ${sliceIndex}: unsupported root property`);
  if (fragment.$schema !== undefined) assert(typeof fragment.$schema === "string", `slice ${sliceIndex}: $schema must be text`);
  assert(canonical(fragment.target) === canonical(target), `slice ${sliceIndex}: target differs`);
  assert(Array.isArray(fragment.clusters) && Array.isArray(fragment.unresolved) && Array.isArray(fragment.dependencyEdges), `slice ${sliceIndex}: review collections must be arrays`);
  assert(fragment.clusters.length === expectedCount, `slice ${sliceIndex}: expected ${expectedCount} reviewed clusters`);
  assert((fragment.dependencyEdges ?? []).length === 0, `slice ${sliceIndex}: dependency edges belong in the independent edge review`);

  const clusters = [...fragment.clusters].sort((left, right) => left.id.localeCompare(right.id));
  const allowedProposals = proposals.slice(start, end + 1);
  const allowedProposalIds = new Set(allowedProposals.map((item) => item.id));
  const allowedOperationIds = new Set(allowedProposals.flatMap((item) => item.operationIds));
  const allowedOccurrenceIds = new Set([...allowedOperationIds].flatMap((id) => {
    const operation = operationById.get(id);
    assert(operation, `slice ${sliceIndex}: missing canonical operation ${id}`);
    return operation.occurrenceIds;
  }));
  const selectedOperationIds = new Set();
  const acceptedProposalIds = new Set();
  for (let offset = 0; offset < expectedCount; offset += 1) {
    const cluster = clusters[offset];
    const expectedId = expectedClusterId(start + offset);
    assert(cluster.id === expectedId, `slice ${sliceIndex}: expected cluster ${expectedId}, got ${cluster.id}`);
    assert(typeof cluster.title === "string" && cluster.title.length > 0, `${cluster.id}: title must be nonempty text`);
    assert(typeof cluster.portfolioId === "string" && portfolioIds.has(cluster.portfolioId), `${cluster.id}: unknown or null portfolioId ${cluster.portfolioId}`);
    for (const key of ["acceptProposalIds", "operationIds", "supersedes", "splitFrom"]) assert(Array.isArray(cluster[key]), `${cluster.id}: ${key} must be an array`);
    assert(cluster.supersedes.every((id) => /^clu-[0-9]{6}$/.test(id)), `${cluster.id}: invalid supersedes identity`);
    assert(cluster.splitFrom.every((id) => /^clu-[0-9]{6}$/.test(id)), `${cluster.id}: invalid splitFrom identity`);
    assertReview(cluster.review, cluster.id, sliceIndex);
    assert(cluster.acceptProposalIds.length + cluster.operationIds.length > 0, `${cluster.id}: empty reviewed selection`);
    for (const proposalId of cluster.acceptProposalIds) {
      assert(allowedProposalIds.has(proposalId), `${cluster.id}: accepted a proposal outside slice ${sliceIndex}`);
      assert(!acceptedProposalIds.has(proposalId), `${proposalId}: accepted by multiple slice clusters`);
      acceptedProposalIds.add(proposalId);
      const proposal = allowedProposals.find((item) => item.id === proposalId);
      for (const operationId of proposal.operationIds) {
        assert(!selectedOperationIds.has(operationId), `${operationId}: selected by multiple slice clusters`);
        selectedOperationIds.add(operationId);
      }
    }
    for (const operationId of cluster.operationIds) {
      assert(allowedOperationIds.has(operationId), `${cluster.id}: selected an operation outside slice ${sliceIndex}`);
      assert(!selectedOperationIds.has(operationId), `${operationId}: selected by multiple slice clusters`);
      selectedOperationIds.add(operationId);
    }
    const operationCount = cluster.acceptProposalIds
      .flatMap((id) => allowedProposals.find((item) => item.id === id).operationIds)
      .concat(cluster.operationIds).length;
    if (operationCount < 5 || operationCount > 30) {
      assert(typeof cluster.sizeException?.reason === "string" && cluster.sizeException.reason.length > 0, `${cluster.id}: ${operationCount}-operation cluster requires a size exception`);
    }
  }

  const coveredOccurrences = new Set();
  for (const operationId of selectedOperationIds) {
    for (const occurrenceId of operationById.get(operationId).occurrenceIds) {
      assert(!coveredOccurrences.has(occurrenceId), `${occurrenceId}: assigned through multiple reviewed operations`);
      coveredOccurrences.add(occurrenceId);
    }
  }
  for (const unresolved of fragment.unresolved) {
    assert(typeof unresolved.occurrenceId === "string" && unresolved.occurrenceId.length > 0, `slice ${sliceIndex}: invalid unresolved occurrence identity`);
    assert(UNRESOLVED_REASONS.has(unresolved.reasonCode), `${unresolved.occurrenceId}: invalid unresolved reasonCode`);
    if (unresolved.detail !== undefined) assert(typeof unresolved.detail === "string", `${unresolved.occurrenceId}: unresolved detail must be text`);
    assertReview(unresolved.review, unresolved.occurrenceId, sliceIndex);
    assert(allowedOccurrenceIds.has(unresolved.occurrenceId), `${unresolved.occurrenceId}: unresolved occurrence lies outside slice ${sliceIndex}`);
    assert(!coveredOccurrences.has(unresolved.occurrenceId), `${unresolved.occurrenceId}: both clustered and unresolved`);
    coveredOccurrences.add(unresolved.occurrenceId);
  }
  assert(coveredOccurrences.size === allowedOccurrenceIds.size, `slice ${sliceIndex}: reviewed coverage ${coveredOccurrences.size} differs from exact occurrence frame ${allowedOccurrenceIds.size}`);
  return clusters;
}

export async function mergeReviewFragments(options) {
  const ranges = options.ranges ?? DEFAULT_RANGES;
  const { manifest, proposals, operations } = await readClusterFrame(options.manifest, options.expectedManifestSha256 ?? EXPECTED_MANIFEST_SHA256);
  const operationById = new Map(operations.map((item) => [item.id, item]));
  const ledger = await readJson(options.portfolioLedger);
  const ledgerBytes = await readFile(options.portfolioLedger);
  assert(ledgerBytes.length === manifest.inputs.portfolioLedger.bytes, "portfolio ledger byte count differs from cluster manifest input receipt");
  assert(sha256(ledgerBytes) === manifest.inputs.portfolioLedger.sha256, "portfolio ledger digest differs from cluster manifest input receipt");
  assert(canonical(ledger.target) === canonical(manifest.target), "portfolio ledger target differs from cluster frame");
  const portfolioIds = new Set(ledger.records.map((item) => item.id));
  assert(ranges.length === options.fragments.length, "fragment count differs from review range count");
  assert(ranges[0][0] === 0 && ranges.at(-1)[1] === proposals.length - 1, "review ranges do not span the exact proposal frame");
  for (let index = 1; index < ranges.length; index += 1) {
    assert(ranges[index][0] === ranges[index - 1][1] + 1, "review ranges contain a gap or overlap");
  }

  const clusters = [];
  const unresolved = [];
  for (let sliceIndex = 0; sliceIndex < options.fragments.length; sliceIndex += 1) {
    const fragment = await readJson(options.fragments[sliceIndex]);
    clusters.push(...validateFragment(fragment, sliceIndex, ranges[sliceIndex], proposals, operationById, portfolioIds, manifest.target));
    unresolved.push(...fragment.unresolved);
  }
  assert(new Set(clusters.map((item) => item.id)).size === clusters.length, "duplicate reviewed cluster ID across fragments");
  assert(new Set(unresolved.map((item) => item.occurrenceId)).size === unresolved.length, "duplicate unresolved occurrence across fragments");

  let dependencyEdges = [];
  if (options.edgeReview) {
    const edgeReview = await readJson(options.edgeReview);
    assert(canonical(edgeReview.target) === canonical(manifest.target), "dependency-edge review target differs");
    dependencyEdges = edgeReview.dependencyEdges;
  }
  const output = {
    $schema: "./cluster-m1.review.schema.json",
    schemaVersion: 1,
    reviewKind: "m1-cluster-review",
    target: manifest.target,
    clusters,
    unresolved: unresolved.sort((left, right) => left.occurrenceId.localeCompare(right.occurrenceId)),
    dependencyEdges: [...dependencyEdges].sort((left, right) => canonical(left).localeCompare(canonical(right))),
  };
  const bytes = Buffer.from(`${JSON.stringify(output, null, 2)}\n`);
  if (options.check) {
    const existing = await readFile(options.output);
    assert(existing.equals(bytes), `${options.output}: merged review drift`);
  } else {
    await writeFile(options.output, bytes);
  }
  return { output, bytes: bytes.length, sha256: sha256(bytes) };
}

function parseArguments(argv) {
  const options = { fragments: [], check: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--check") options.check = true;
    else if (argument === "--fragment") options.fragments.push(argv[++index]);
    else if (argument === "--manifest") options.manifest = argv[++index];
    else if (argument === "--portfolio-ledger") options.portfolioLedger = argv[++index];
    else if (argument === "--edge-review") options.edgeReview = argv[++index];
    else if (argument === "--output") options.output = argv[++index];
    else throw new Error(`unexpected argument ${argument}`);
  }
  assert(options.manifest && options.portfolioLedger && options.output, "--manifest, --portfolio-ledger, and --output are required");
  assert(options.fragments.length === DEFAULT_RANGES.length, `exactly ${DEFAULT_RANGES.length} --fragment arguments are required`);
  return options;
}

const thisFile = fileURLToPath(import.meta.url);
if (process.argv[1] && resolve(process.argv[1]) === resolve(thisFile)) {
  mergeReviewFragments(parseArguments(process.argv.slice(2))).then((receipt) => {
    console.log(`Merged ${receipt.output.clusters.length} reviewed clusters (${receipt.sha256})`);
  }).catch((error) => {
    console.error(error.stack ?? error.message);
    process.exitCode = 1;
  });
}

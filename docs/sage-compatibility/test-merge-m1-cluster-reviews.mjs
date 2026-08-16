#!/usr/bin/env node

import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { gzipSync } from "node:zlib";
import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { mergeReviewFragments } from "./merge-m1-cluster-reviews.mjs";

const sha256 = (value) => createHash("sha256").update(value).digest("hex");

async function main() {
  const root = await mkdtemp(join(tmpdir(), "merge-m1-reviews-"));
  try {
    const outputDir = join(root, "clusters");
    await mkdir(outputDir);
    const operations = [0, 1].map((index) => ({ id: `op-${String(index).repeat(24)}`, occurrenceIds: [`occ-${index}`] }));
    const proposals = [0, 1].map((index) => ({ id: `proposal-${String(index).repeat(24)}`, operationIds: [operations[index].id] }));
    const proposalPlain = Buffer.from(proposals.map((item) => JSON.stringify(item)).join("\n") + "\n");
    const proposalCompressed = gzipSync(proposalPlain, { level: 9, mtime: 0 });
    const operationPlain = Buffer.from(operations.map((item) => JSON.stringify(item)).join("\n") + "\n");
    const operationCompressed = gzipSync(operationPlain, { level: 9, mtime: 0 });
    const occurrencePlain = Buffer.from(operations.map((item, index) => JSON.stringify({ id: item.occurrenceIds[0], kind: "synthetic", index })).join("\n") + "\n");
    const occurrenceCompressed = gzipSync(occurrencePlain, { level: 9, mtime: 0 });
    await writeFile(join(outputDir, "proposed-clusters-000.jsonl.gz"), proposalCompressed);
    await writeFile(join(outputDir, "canonical-operations-000.jsonl.gz"), operationCompressed);
    await writeFile(join(outputDir, "input-occurrences-000.jsonl.gz"), occurrenceCompressed);
    const target = { sageVersion: "10.9", sageCommit: "sage", sagejsCommit: "sagejs", observedAt: "date" };
    const manifest = {
      target,
      counts: { generatedProposals: 2, canonicalOperations: 2, occurrences: 2 },
      inputs: { portfolioLedger: null },
      artifacts: [
        {
          name: "proposed-clusters-000.jsonl.gz",
          rows: 2,
          compressedBytes: proposalCompressed.length,
          compressedSha256: sha256(proposalCompressed),
          uncompressedBytes: proposalPlain.length,
          uncompressedSha256: sha256(proposalPlain),
        },
        {
          name: "canonical-operations-000.jsonl.gz",
          rows: 2,
          compressedBytes: operationCompressed.length,
          compressedSha256: sha256(operationCompressed),
          uncompressedBytes: operationPlain.length,
          uncompressedSha256: sha256(operationPlain),
        },
        {
          name: "input-occurrences-000.jsonl.gz",
          rows: 2,
          compressedBytes: occurrenceCompressed.length,
          compressedSha256: sha256(occurrenceCompressed),
          uncompressedBytes: occurrencePlain.length,
          uncompressedSha256: sha256(occurrencePlain),
        },
      ],
    };
    const manifestBytes = Buffer.from(`${JSON.stringify(manifest)}\n`);
    const manifestPath = join(outputDir, "manifest.json");
    await writeFile(manifestPath, manifestBytes);
    const ledgerPath = join(root, "ledger.json");
    const ledgerBytes = Buffer.from(`${JSON.stringify({ target, records: [{ id: "portfolio" }] })}\n`);
    await writeFile(ledgerPath, ledgerBytes);
    manifest.inputs.portfolioLedger = { bytes: ledgerBytes.length, sha256: sha256(ledgerBytes) };
    const finalManifestBytes = Buffer.from(`${JSON.stringify(manifest)}\n`);
    await writeFile(manifestPath, finalManifestBytes);
    const fragments = [];
    const fragmentObjects = [];
    for (let index = 0; index < 2; index += 1) {
      const fragment = {
        schemaVersion: 1,
        reviewKind: "m1-cluster-review",
        target,
        clusters: [{
          id: `clu-${String(index + 1).padStart(6, "0")}`,
          title: `cluster ${index}`,
          portfolioId: "portfolio",
          acceptProposalIds: [proposals[index].id],
          operationIds: [],
          supersedes: [],
          splitFrom: [],
          sizeException: { reason: "One-operation synthetic review slice." },
          review: { reviewedBy: `codex-cluster-review-slice-${index}`, revision: "c7ebc850/23e12e2a" },
        }],
        unresolved: [],
        dependencyEdges: [],
      };
      const path = join(root, `fragment-${index}.json`);
      await writeFile(path, `${JSON.stringify(fragment)}\n`);
      fragments.push(path);
      fragmentObjects.push(fragment);
    }
    const output = join(root, "review.json");
    const options = {
      manifest: manifestPath,
      portfolioLedger: ledgerPath,
      expectedManifestSha256: sha256(finalManifestBytes),
      fragments,
      ranges: [[0, 0], [1, 1]],
      output,
    };
    const first = await mergeReviewFragments(options);
    assert.equal(first.output.clusters.length, 2);
    await mergeReviewFragments({ ...options, check: true });

    let broken = structuredClone(fragmentObjects[1]);
    broken.clusters[0].acceptProposalIds = [proposals[0].id];
    await writeFile(fragments[1], `${JSON.stringify(broken)}\n`);
    await assert.rejects(mergeReviewFragments(options), /outside slice 1/);

    broken = structuredClone(fragmentObjects[1]);
    broken.clusters[0].portfolioId = null;
    await writeFile(fragments[1], `${JSON.stringify(broken)}\n`);
    await assert.rejects(mergeReviewFragments(options), /unknown or null portfolioId/);

    broken = structuredClone(fragmentObjects[1]);
    broken.unresolved.push({
      occurrenceId: "foreign-occurrence",
      reasonCode: "missing-documentation-context",
      review: { reviewedBy: "codex-cluster-review-slice-1", revision: "c7ebc850/23e12e2a" },
    });
    await writeFile(fragments[1], `${JSON.stringify(broken)}\n`);
    await assert.rejects(mergeReviewFragments(options), /lies outside slice 1/);

    broken = structuredClone(fragmentObjects[1]);
    broken.unresolved.push({
      occurrenceId: "occ-1",
      reasonCode: "invented-reason",
      review: { reviewedBy: "codex-cluster-review-slice-1", revision: "c7ebc850/23e12e2a" },
    });
    await writeFile(fragments[1], `${JSON.stringify(broken)}\n`);
    await assert.rejects(mergeReviewFragments(options), /invalid unresolved reasonCode/);

    const malformedProposals = structuredClone(proposals);
    malformedProposals[1].operationIds = [operations[0].id];
    const malformedPlain = Buffer.from(malformedProposals.map((item) => JSON.stringify(item)).join("\n") + "\n");
    const malformedCompressed = gzipSync(malformedPlain, { level: 9, mtime: 0 });
    await writeFile(join(outputDir, "proposed-clusters-000.jsonl.gz"), malformedCompressed);
    const malformedManifest = structuredClone(manifest);
    const malformedReceipt = malformedManifest.artifacts.find((item) => item.name === "proposed-clusters-000.jsonl.gz");
    Object.assign(malformedReceipt, {
      compressedBytes: malformedCompressed.length,
      compressedSha256: sha256(malformedCompressed),
      uncompressedBytes: malformedPlain.length,
      uncompressedSha256: sha256(malformedPlain),
    });
    const malformedManifestBytes = Buffer.from(`${JSON.stringify(malformedManifest)}\n`);
    await writeFile(manifestPath, malformedManifestBytes);
    await assert.rejects(
      mergeReviewFragments({ ...options, expectedManifestSha256: sha256(malformedManifestBytes) }),
      /proposals do not partition/,
    );

    await writeFile(join(outputDir, "proposed-clusters-000.jsonl.gz"), proposalCompressed);
    await writeFile(manifestPath, finalManifestBytes);
    await writeFile(ledgerPath, `${JSON.stringify({ target, records: [{ id: "portfolio" }, { id: "forged" }] })}\n`);
    await assert.rejects(mergeReviewFragments(options), /portfolio ledger (?:byte count|digest) differs/);
  } finally {
    await rm(root, { recursive: true, force: true });
  }
}

main().then(() => console.log("M1 cluster review merge tests passed")).catch((error) => {
  console.error(error.stack ?? error.message);
  process.exitCode = 1;
});

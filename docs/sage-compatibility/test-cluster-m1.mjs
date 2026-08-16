#!/usr/bin/env node

import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { gunzipSync, gzipSync } from "node:zlib";
import { mkdtemp, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { tmpdir } from "node:os";
import {
  canonicalizeOperations,
  dependencyAnalysis,
  generate,
  proposeClusters,
  readDoctestInput,
  tarjan,
} from "./cluster-m1.mjs";

const sha256 = (value) => createHash("sha256").update(value).digest("hex");
const line = (value) => `${JSON.stringify(value)}\n`;

function review(revision = "review-r1") {
  return { reviewedBy: "synthetic-independent-reviewer", revision };
}

async function fixture(root) {
  const sphinxDir = join(root, "sphinx");
  const doctestDir = join(root, "doctests");
  await mkdir(sphinxDir, { recursive: true });
  await mkdir(doctestDir, { recursive: true });
  const sphinxRecords = [];
  for (let index = 0; index < 7; index += 1) {
    sphinxRecords.push({
      name: `sage.rings.integer_ring.IntegerRing.operation_${index}`,
      objectType: "method",
      documentedByModule: "sage.rings.integer_ring",
      signature: `(value_${index})`,
      nodeIds: [`node-${index}`],
      autodocEvent: { definitionLine: 100 + index },
      renderedSource: `synthetic:${index}`,
      renderedSourceLine: 1,
    });
  }
  // A second Sphinx registration is an occurrence of the same operation.
  sphinxRecords.push({ ...sphinxRecords[0], nodeIds: ["alias-node"] });
  const sphinxBody = sphinxRecords.map(line).join("");
  await writeFile(join(sphinxDir, "documented-python-domain-objects.jsonl"), sphinxBody);
  const sphinxManifest = {
    schemaVersion: 1,
    sageCommit: "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
    artifacts: [{
      name: "documented-python-domain-objects.jsonl",
      rows: sphinxRecords.length,
      bytes: Buffer.byteLength(sphinxBody),
      sha256: sha256(sphinxBody),
    }],
  };
  await writeFile(join(sphinxDir, "sphinx-manifest.json"), `${JSON.stringify(sphinxManifest)}\n`);

  const doctestRecords = [0, 1].map((index) => ({
    schemaVersion: 1,
    id: sha256(`doctest-${index}`),
    path: "src/sage/rings/integer_ring.pyx",
    line: 200 + index,
    endLine: 200 + index,
    groupStartLine: 190,
    doctestName: "sage.rings.integer_ring.IntegerRing.synthetic",
    language: "sage",
    nativeDisposition: "runnable",
    markers: {},
    tags: {},
    logicalSourceSha256: sha256(`source-${index}`),
    sourceSha256: sha256("file"),
    ordinal: index,
  }));
  const doctestBody = doctestRecords.map(line).join("");
  const compressed = gzipSync(doctestBody, { level: 9, mtime: 0 });
  const shardName = "native-doctest-examples-000.jsonl.gz";
  await writeFile(join(doctestDir, shardName), compressed);
  const summary = {
    schemaVersion: 1,
    sageVersion: "10.9",
    sageCommit: "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
    counts: { examples: doctestRecords.length },
    artifacts: [{
      name: shardName,
      rows: doctestRecords.length,
      compressedBytes: compressed.length,
      compressedSha256: sha256(compressed),
      uncompressedBytes: Buffer.byteLength(doctestBody),
      uncompressedSha256: sha256(doctestBody),
    }],
  };
  await writeFile(join(doctestDir, "native-doctest-summary.json"), `${JSON.stringify(summary)}\n`);

  const target = {
    sageVersion: "10.9",
    sageCommit: "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
    sagejsCommit: "950f0134dd51ca66776dc3d6290a5807cf3fd77f",
    observedAt: "2026-08-15",
  };
  const ledger = {
    schemaVersion: 1,
    ledgerKind: "portfolio-seed",
    target,
    records: [{
      id: "exact-arithmetic",
      title: "Exact arithmetic",
      sageSourceRoots: ["sage.rings"],
      decomposition: ["integer/rational completion", "finite rings and fields"],
    }],
  };
  await writeFile(join(root, "ledger.json"), `${JSON.stringify(ledger)}\n`);
  const providers = {
    schemaVersion: 1,
    target,
    forbiddenRuntimeProviders: ["pari", "singular", "gap", "maxima"],
    decisions: [
      { id: "flint", decision: "focused-library" },
      { id: "pari", runtimePolicy: "forbidden" },
      { id: "singular", runtimePolicy: "forbidden" },
      { id: "gap", runtimePolicy: "forbidden" },
      { id: "maxima", runtimePolicy: "forbidden" },
    ],
  };
  await writeFile(join(root, "providers.json"), `${JSON.stringify(providers)}\n`);
  return {
    target,
    ledger: join(root, "ledger.json"),
    providers: join(root, "providers.json"),
    providerRecords: providers,
    sphinx: join(sphinxDir, "sphinx-manifest.json"),
    doctests: join(doctestDir, "native-doctest-summary.json"),
  };
}

async function readGeneratedJsonl(directory, stem) {
  const names = (await readdir(directory)).filter((name) => name.startsWith(`${stem}-`) && name.endsWith(".jsonl.gz")).sort();
  const body = (await Promise.all(names.map(async (name) => gunzipSync(await readFile(join(directory, name))).toString("utf8")))).join("");
  return body.trim() ? body.trimEnd().split("\n").map(JSON.parse) : [];
}

async function directoryBytes(path) {
  const names = (await readdir(path)).sort();
  return Promise.all(names.map(async (name) => [name, await readFile(join(path, name))]));
}

async function main() {
  assert.deepEqual(tarjan(new Set(["a", "b", "c", "d"]), [
    { from: "a", to: "b" },
    { from: "b", to: "a" },
    { from: "c", to: "b" },
  ]), [["a", "b"], ["c"], ["d"]]);

  const directOccurrences = [
    { id: "x1", kind: "documented-public-symbol", name: "sage.rings.Foo.a", objectType: "method", documentedByModule: "sage.rings.foo" },
    { id: "x2", kind: "documented-public-symbol", name: "sage.rings.Foo.a", objectType: "method", documentedByModule: "sage.rings.foo" },
  ];
  const directLedger = { records: [{ id: "rings", sageSourceRoots: ["sage.rings"], decomposition: ["ring arithmetic"] }] };
  const directOperations = canonicalizeOperations(directOccurrences, directLedger);
  assert.equal(directOperations.length, 1);
  assert.deepEqual(directOperations[0].occurrenceIds, ["x1", "x2"]);
  assert.equal(proposeClusters(directOperations)[0].status, "generated-proposal-not-reviewed");
  const blockOperations = canonicalizeOperations([
    { id: "d1", kind: "native-doctest", path: "src/sage/rings/foo.py", doctestName: "foo", groupStartLine: 10 },
    { id: "d2", kind: "native-doctest", path: "src/sage/rings/foo.py", doctestName: "foo", groupStartLine: 20 },
  ], directLedger);
  assert.equal(blockOperations.length, 2, "distinct native parser blocks must not collapse");

  const root = await mkdtemp(join(tmpdir(), "sage-m1-clusters-"));
  try {
    const inputs = await fixture(root);
    const invalidDirectory = join(root, "invalid-doctests");
    await mkdir(invalidDirectory);
    const invalidSummary = JSON.parse(await readFile(inputs.doctests, "utf8"));
    const invalidArtifact = invalidSummary.artifacts[0];
    const validCompressed = await readFile(join(root, "doctests", invalidArtifact.name));
    const invalidRecords = gunzipSync(validCompressed).toString("utf8").trimEnd().split("\n").map(JSON.parse);
    delete invalidRecords[0].groupStartLine;
    const invalidBody = invalidRecords.map(line).join("");
    const invalidCompressed = gzipSync(invalidBody, { level: 9, mtime: 0 });
    invalidArtifact.compressedBytes = invalidCompressed.length;
    invalidArtifact.compressedSha256 = sha256(invalidCompressed);
    invalidArtifact.uncompressedBytes = Buffer.byteLength(invalidBody);
    invalidArtifact.uncompressedSha256 = sha256(invalidBody);
    await writeFile(join(invalidDirectory, invalidArtifact.name), invalidCompressed);
    const invalidSummaryPath = join(invalidDirectory, "native-doctest-summary.json");
    await writeFile(invalidSummaryPath, `${JSON.stringify(invalidSummary)}\n`);
    await assert.rejects(readDoctestInput(invalidSummaryPath), /integer groupStartLine/);

    const provisional = join(root, "provisional");
    const provisionalManifest = await generate({
      portfolioLedger: inputs.ledger,
      providers: inputs.providers,
      sphinxManifest: inputs.sphinx,
      doctestSummary: inputs.doctests,
      output: provisional,
    });
    assert.equal(provisionalManifest.counts.occurrences, 10);
    assert.equal(provisionalManifest.counts.canonicalOperations, 8);
    assert.equal(provisionalManifest.counts.orphanOccurrences, 0);
    assert.equal(provisionalManifest.counts.unreviewedOccurrences, 10);
    assert.equal(provisionalManifest.gates.m1ClusterGatePassed, false);
    const proposal = (await readGeneratedJsonl(provisional, "proposed-clusters"))[0];
    assert.equal(proposal.status, "generated-proposal-not-reviewed");
    assert.ok(proposal.affinitySignals.portfolioSourceRoot);
    assert.ok(proposal.affinitySignals.sourceNeighborhood);
    assert.ok(proposal.affinitySignals.semanticDecomposition);

    const operationIds = (await readGeneratedJsonl(provisional, "canonical-operations")).map((item) => item.id);
    const first = operationIds.slice(0, 5);
    const second = operationIds.slice(5);
    const overlay = {
      schemaVersion: 1,
      reviewKind: "m1-cluster-review",
      target: inputs.target,
      clusters: [
        { id: "clu-000001", title: "Reviewed integer operations", portfolioId: "exact-arithmetic", acceptProposalIds: [], operationIds: first, supersedes: [], splitFrom: [], review: review() },
        { id: "clu-000002", title: "Reviewed integer examples", portfolioId: "exact-arithmetic", acceptProposalIds: [], operationIds: second, supersedes: [], splitFrom: ["clu-000001"], sizeException: { reason: "Three tightly coupled residual operations in the synthetic frame." }, review: review() },
      ],
      unresolved: [],
      dependencyEdges: [
        { from: "clu-000001", to: "clu-000002", type: "semantic_requires", rationale: "Synthetic semantic contract", contract: "integer parent contract v1", review: review() },
        { from: "clu-000002", to: "clu-000001", type: "algorithm_requires", rationale: "Synthetic algorithm cycle", contract: "integer algorithm contract v1", review: review() },
        { from: "clu-000001", to: "clu-000002", type: "oracle_uses", rationale: "Independent differential check", contract: "historical oracle only", providerId: "pari", review: review() },
      ],
    };
    const overlayPath = join(root, "review.json");
    await writeFile(overlayPath, `${JSON.stringify(overlay)}\n`);
    const outputOne = join(root, "output-one");
    const outputTwo = join(root, "output-two");
    const options = { portfolioLedger: inputs.ledger, providers: inputs.providers, sphinxManifest: inputs.sphinx, doctestSummary: inputs.doctests, reviewOverlay: overlayPath };
    const manifest = await generate({ ...options, output: outputOne });
    await generate({ ...options, output: outputTwo });
    assert.equal(manifest.counts.reviewedAssignedOccurrences, 10);
    assert.equal(manifest.counts.unreviewedOccurrences, 0);
    assert.equal(manifest.counts.hardDependencyEdges, 2);
    assert.equal(manifest.counts.nonblockingDependencyEdges, 1);
    assert.equal(manifest.counts.cyclicSerialBlockerSccs, 1);
    assert.equal(manifest.gates.m1ClusterGatePassed, true);
    const left = await directoryBytes(outputOne);
    const right = await directoryBytes(outputTwo);
    assert.deepEqual(left.map(([name, data]) => [name, sha256(data)]), right.map(([name, data]) => [name, sha256(data)]));

    const badEdges = [{
      from: "clu-000001",
      to: "clu-000002",
      type: "distribution_requires",
      rationale: "forbidden by policy",
      contract: "run the GAP workspace",
      providerId: "cypari2",
      review: review(),
    }];
    assert.throws(() => dependencyAnalysis(overlay.clusters, badEdges, inputs.providerRecords), /forbidden whole-system/);
    assert.throws(() => dependencyAnalysis(overlay.clusters, [{
      from: "clu-000001",
      to: "clu-000002",
      type: "accelerates_with",
      rationale: "Focused optional accelerator",
      contract: "accelerator contract",
      review: review(),
    }], inputs.providerRecords), /explicit providerId/);
    assert.throws(() => dependencyAnalysis(overlay.clusters, [{
      from: "clu-000001",
      to: "clu-000002",
      type: "accelerates_with",
      rationale: "Unknown provider must not pass",
      contract: "accelerator contract",
      providerId: "not-canonical",
      review: review(),
    }], inputs.providerRecords), /fail closed/);

    // The command-line adapter follows the same contract.
    execFileSync(process.execPath, [
      new URL("./cluster-m1.mjs", import.meta.url).pathname,
      "--portfolio-ledger", inputs.ledger,
      "--providers", inputs.providers,
      "--sphinx-manifest", inputs.sphinx,
      "--doctest-summary", inputs.doctests,
      "--output", join(root, "cli-output"),
    ], { stdio: "pipe" });
    execFileSync(process.execPath, [
      new URL("./cluster-m1.mjs", import.meta.url).pathname,
      "--portfolio-ledger", inputs.ledger,
      "--providers", inputs.providers,
      "--sphinx-manifest", inputs.sphinx,
      "--doctest-summary", inputs.doctests,
      "--output", join(root, "cli-output"),
      "--check",
    ], { stdio: "pipe" });
  } finally {
    await rm(root, { recursive: true, force: true });
  }
  console.log("M1 cluster synthetic tests passed");
}

main().catch((error) => {
  console.error(error.stack ?? error.message);
  process.exitCode = 1;
});

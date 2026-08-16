#!/usr/bin/env node

import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { gunzipSync } from "node:zlib";
import { existsSync, lstatSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { basename, dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const self = fileURLToPath(import.meta.url);
const sageCommit = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";

function fail(message) { throw new Error(message); }
function sha256(value) { return createHash("sha256").update(value).digest("hex"); }
function compareText(left, right) { return left < right ? -1 : left > right ? 1 : 0; }
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort(compareText).map((key) => [key, canonical(value[key])]));
  return value;
}
function json(value) { return `${JSON.stringify(canonical(value), null, 2)}\n`; }
function isWithin(parent, child) {
  const path = relative(parent, child);
  return path === "" || (!path.startsWith("../") && path !== "..");
}

function parseArguments(argv) {
  const options = {
    output: join(here, "m1-closure.json"),
    snapshot: join(here, "generated/sage-10.9"),
    contracts: join(here, "m1-artifact-contracts.json"),
    baselineDescriptor: join(here, "m1-baseline-descriptor.json"),
    selfCheck: join(here, "generated/m1-drift-selfcheck"),
    releaseComparison: join(here, "m1-release-comparison.json"),
    auditDirectory: join(here, "generated/m1-audit-sage-10.9/m1-final-002"),
    check: false,
  };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    const next = () => resolve(argv[++index] ?? "");
    if (argument === "--audit-directory") options.auditDirectory = next();
    else if (argument === "--output") options.output = next();
    else if (argument === "--snapshot") options.snapshot = next();
    else if (argument === "--contracts") options.contracts = next();
    else if (argument === "--baseline-descriptor") options.baselineDescriptor = next();
    else if (argument === "--self-check") options.selfCheck = next();
    else if (argument === "--release-comparison") options.releaseComparison = next();
    else if (argument === "--check") options.check = true;
    else fail(`unknown argument: ${argument}`);
  }
  return options;
}

function regularBytes(path, context) {
  if (!lstatSync(path).isFile() || lstatSync(path).isSymbolicLink()) fail(`${context} must be a regular non-symlink file`);
  return readFileSync(path);
}
function parseJson(path, context) { return JSON.parse(regularBytes(path, context).toString("utf8")); }
function receipt(path) {
  const bytes = regularBytes(path, path);
  return { path: relative(here, path), bytes: bytes.byteLength, sha256: sha256(bytes) };
}
function assertReceipt(actual, expected, context) {
  if (actual.bytes !== expected.bytes || actual.sha256 !== expected.sha256) fail(`${context} receipt mismatch`);
}
function readJsonLines(path) {
  const text = regularBytes(path, path).toString("utf8");
  if (text && !text.endsWith("\n")) fail(`${path}: JSONL must end with a newline`);
  return text ? text.slice(0, -1).split("\n").map((line) => JSON.parse(line)) : [];
}
function readGzipJsonLines(path, visit) {
  const bytes = regularBytes(path, path);
  const text = gunzipSync(bytes).toString("utf8");
  if (text && !text.endsWith("\n")) fail(`${path}: gzip JSONL must end with a newline`);
  const lines = text ? text.slice(0, -1).split("\n") : [];
  for (let index = 0; index < lines.length; index += 1) visit(JSON.parse(lines[index]), index);
  return lines.length;
}
function sameSet(left, right) {
  return left.size === right.size && [...left].every((value) => right.has(value));
}
function increment(map, key) { map.set(key, (map.get(key) ?? 0) + 1); }
function sameMap(left, right) {
  return left.size === right.size && [...left].every(([key, value]) => right.get(key) === value);
}
function matchingChildRows(root, childManifest, pattern, visit) {
  let rows = 0;
  const names = new Set();
  for (const artifact of (childManifest.artifacts ?? []).filter(({ name }) => pattern.test(name))) {
    if (names.has(artifact.name)) fail(`duplicate child artifact ${artifact.name}`);
    names.add(artifact.name);
    const path = join(root, artifact.name);
    const actual = receipt(path);
    assertReceipt(actual, {
      bytes: artifact.compressedBytes ?? artifact.bytes,
      sha256: artifact.compressedSha256 ?? artifact.sha256,
    }, artifact.name);
    const actualRows = readGzipJsonLines(path, visit);
    if (actualRows !== artifact.rows) fail(`${artifact.name}: manifest row count mismatch`);
    rows += actualRows;
  }
  if (!names.size) fail(`no child artifacts match ${pattern}`);
  return rows;
}

function main() {
  const options = parseArguments(process.argv.slice(2));
  const committedPaths = {
    output: join(here, "m1-closure.json"),
    snapshot: join(here, "generated/sage-10.9"),
    contracts: join(here, "m1-artifact-contracts.json"),
    baselineDescriptor: join(here, "m1-baseline-descriptor.json"),
    selfCheck: join(here, "generated/m1-drift-selfcheck"),
    releaseComparison: join(here, "m1-release-comparison.json"),
  };
  if (resolve(options.output) !== resolve(committedPaths.output)) fail("complete M1 closure output must be the committed in-tree descriptor");
  for (const key of ["snapshot", "contracts", "baselineDescriptor", "selfCheck", "releaseComparison"]) {
    if (realpathSync(options[key]) !== realpathSync(committedPaths[key])) fail(`complete M1 closure ${key} must use the committed in-tree input`);
  }
  const snapshotReal = realpathSync(options.snapshot);
  const manifestPath = join(snapshotReal, "manifest.json");
  const manifest = parseJson(manifestPath, "frozen snapshot manifest");
  if (manifest.sageCommit !== sageCommit) fail("closure snapshot is not the pinned Sage 10.9 commit");

  const publicManifestPath = join(snapshotReal, "public-symbol-accounting/manifest.json");
  const publicManifest = parseJson(publicManifestPath, "public-symbol accounting manifest");
  const publicCounts = publicManifest.counts;
  if (publicManifest.gates?.exactAccountingFrame !== true || publicManifest.gates?.pinnedPublicSymbolAuthority !== false
      || publicManifest.gates?.allGapIdsUnique !== true || publicManifest.gates?.allGapFactsHaveSemanticGapIds !== true
      || publicManifest.gates?.semanticGapMultiplicityAccounted !== true || publicManifest.gates?.noSemanticGapHashCollisions !== true
      || publicManifest.gates?.gapPublicFactIdsAreGapIds !== true || publicManifest.gates?.allPublicFactIdsUnique !== true) fail("public-symbol authority or semantic-multiplicity gates are not honest");
  if (publicCounts.normalizedPublicSurfaceFacts !== 64799 || publicCounts.accountingFacts !== 59797
      || publicCounts.namespaceExports !== 5002 || publicCounts.typedGapFacts !== 15940
      || publicCounts.semanticGapGroups !== 15548 || publicCounts.semanticGapGroupFacts !== 15548
      || publicCounts.repeatedSemanticGapObservations !== 392
      || JSON.stringify(publicCounts.semanticGapMultiplicityHistogram) !== JSON.stringify({ 1: 15158, 2: 388, 3: 2 })) fail("public-symbol accounting totals drifted");
  const gapReviewManifestPath = join(snapshotReal, "public-symbol-accounting/gap-review/manifest.json");
  const gapReviewManifest = parseJson(gapReviewManifestPath, "public-symbol gap-review manifest");
  const gapGates = gapReviewManifest.gates ?? {};
  if (gapReviewManifest.counts?.reviewedGapFacts !== 15940 || gapReviewManifest.counts?.unresolvedCompatibilityGaps !== 15940
      || gapGates.allGapFactsReviewedExactlyOnce !== true || gapGates.noGapHasPrimaryCluster !== true
      || gapGates.noPublicSymbolPromotion !== true || gapGates.pinnedPublicSymbolAuthority !== false) {
    fail("public-symbol gap overlay is not fully reviewed as unresolved");
  }
  if (gapReviewManifest.counts?.semanticGapGroups !== 15548 || gapReviewManifest.counts?.repeatedSemanticGapObservations !== 392
      || gapGates.allGapFactsHaveSemanticGapIds !== true || gapGates.semanticGapMultiplicityAccounted !== true
      || gapGates.noSemanticGapHashCollisions !== true || gapGates.semanticGapIdentityVersionApplied !== true) {
    fail("public-symbol gap overlay does not preserve semantic-group multiplicities");
  }

  const independentManifestPath = join(snapshotReal, "audit-frames/manifest.json");
  const independentManifest = parseJson(independentManifestPath, "independent-frame manifest");
  const clusterManifestPath = join(snapshotReal, "clusters/manifest.json");
  const clusterManifest = parseJson(clusterManifestPath, "reviewed cluster manifest");
  const independentGates = independentManifest.gates ?? {};
  const expectedIndependentGates = {
    clusterAssignmentsExact: true,
    doctestPromptExamplesExact: true,
    doctestPromptUnionExact: true,
    documentedSourceLinksExact: true,
    packageDirectoryFrameExact: true,
    pinnedPublicSymbolAuthority: false,
    publicSurfaceBreakdownExact: true,
    publicSurfaceUnionExact: true,
    publicSymbolGapAccountingExact: true,
    publicSymbolSemanticGapMultiplicityExact: true,
    publicSymbolsRegistered: true,
    referenceOwnersComplete: true,
    doctestPromptBreakdownExact: true,
    clusterAssignmentReconciliationClosed: true,
    namespaceExportSemanticExclusionExact: true,
  };
  if (JSON.stringify(canonical(independentGates)) !== JSON.stringify(canonical(expectedIndependentGates))) fail("independent-frame authority gates drifted");
  const expectedIndependentCounts = {
    "cluster-assignment-reconciliation": 508625,
    "public-surface-union": 64799,
    "public-symbol-gap-facts": 15940,
    "semantic-gap-groups": 15548,
    "namespace-export-facts-pinned-source": 5002,
    publicSurfaceRuntimeOccurrences: 43857,
    publicSurfaceTypedGaps: 15940,
    publicSurfaceSemanticGapGroups: 15548,
    publicSurfaceNamespaceAliases: 5002,
    publicSurfaceTotal: 64799,
    clusterAssignmentsTotal: 508625,
    clusterAssignmentsObservedOccurrences: 492685,
    clusterAssignmentsReviewedGaps: 15940,
    clusterAssignmentsPrimary: 488619,
    clusterAssignmentsUnresolved: 20006,
    clusterAssignmentsUnreviewed: 0,
    clusterAssignmentOrphans: 0,
    namespaceExportsExcludedFromSemanticClustering: 5002,
  };
  for (const [key, value] of Object.entries(expectedIndependentCounts)) {
    if (independentManifest.counts?.[key] !== value) fail(`independent-frame count drifted: ${key}`);
  }
  if (independentManifest.clusterUniverse?.includedObservedOccurrences !== 492685
      || independentManifest.clusterUniverse?.includedReviewedPublicGaps !== 15940
      || independentManifest.clusterUniverse?.excludedNamespaceExports !== 5002) {
    fail("independent-frame cluster universe drifted");
  }

  const accountingGapIds = new Set();
  const reviewedGapIds = new Set();
  const independentGapIds = new Set();
  const accountingSemanticGroups = new Map();
  const accountingSemanticByGap = new Map();
  const reviewedSemanticGroups = new Map();
  const independentSemanticGroups = new Map();
  const generatedGroupReceipt = new Map();
  const independentGroupReceipt = new Map();
  const generatedGroupMultiplicities = new Map();
  const independentGroupMultiplicities = new Map();
  const generatedPublicIds = new Set();
  const generatedPublicGapIds = new Set();
  const independentPublicIds = new Set();
  const independentNamespaceIds = new Set();
  const accountingRows = matchingChildRows(join(snapshotReal, "public-symbol-accounting"), publicManifest, /^accounting-facts-[0-9]{3}\.jsonl\.gz$/, (row) => {
    if (row.accountingKind !== "typed-gap-fact") return;
    const id = row.gapFact?.gapId;
    const semanticId = row.gapFact?.semanticGapId;
    if ("legacyGapId" in (row.gapFact ?? {})) fail("public-symbol accounting retains a forbidden legacyGapId field");
    if (typeof id !== "string" || accountingGapIds.has(id)) fail("public-symbol accounting gap occurrence IDs are missing or duplicated");
    if (typeof semanticId !== "string") fail(`public-symbol accounting gap ${id} has no semantic group ID`);
    accountingGapIds.add(id);
    accountingSemanticByGap.set(id, semanticId);
    increment(accountingSemanticGroups, semanticId);
  });
  if (accountingRows !== 59797 || accountingGapIds.size !== 15940 || accountingSemanticGroups.size !== 15548) fail("public-symbol accounting row, gap-occurrence, or semantic-group cardinality drifted");
  const reviewedRows = matchingChildRows(join(snapshotReal, "public-symbol-accounting/gap-review"), gapReviewManifest, /^reviewed-gap-assignments\.jsonl\.gz$/, (row) => {
    const id = row.gapId;
    const semanticId = row.semanticGapId;
    if ("legacyGapId" in row) fail("reviewed gap retains a forbidden legacyGapId field");
    if (typeof id !== "string" || reviewedGapIds.has(id)) fail("reviewed gap occurrence IDs are missing or duplicated");
    if (typeof semanticId !== "string") fail(`reviewed gap ${id} has no semantic group ID`);
    reviewedGapIds.add(id);
    if (accountingSemanticByGap.get(id) !== semanticId) fail(`reviewed gap ${id} changes its semantic group ID`);
    increment(reviewedSemanticGroups, semanticId);
    if (row.clusterAssignmentStatus !== "unresolved-evidence-gap" || row.primaryClusterId !== null
        || row.promotesToPinnedSourceAuthority !== false || row.promotesToPublicSymbol !== false
        || row.resolvesCompatibilityGap !== false) fail(`reviewed gap ${id} violates unresolved-authority policy`);
  });
  if (reviewedRows !== 15940 || !sameSet(accountingGapIds, reviewedGapIds)
      || !sameMap(accountingSemanticGroups, reviewedSemanticGroups)) fail("reviewed gap occurrences and semantic-group multiplicities do not exactly cover accounting gaps");
  const independentGapRows = matchingChildRows(join(snapshotReal, "audit-frames"), independentManifest, /^public-symbol-gap-facts-[0-9]{3}\.jsonl\.gz$/, (row) => {
    const id = row.gapId;
    const semanticId = row.semanticGapId;
    if ("legacyGapId" in row) fail("independent gap retains a forbidden legacyGapId field");
    if (typeof id !== "string" || independentGapIds.has(id)) fail("independent gap occurrence IDs are missing or duplicated");
    if (typeof semanticId !== "string") fail(`independent gap ${id} has no semantic group ID`);
    independentGapIds.add(id);
    if (accountingSemanticByGap.get(id) !== semanticId) fail(`independent gap ${id} changes its semantic group ID`);
    increment(independentSemanticGroups, semanticId);
  });
  if (independentGapRows !== 15940 || !sameSet(accountingGapIds, independentGapIds)
      || !sameMap(accountingSemanticGroups, independentSemanticGroups)) fail("independent gap occurrences and semantic-group multiplicities do not exactly cover accounting gaps");

  const readGroupRow = (row, target, multiplicities, context) => {
    if (typeof row.semanticGapId !== "string" || target.has(row.semanticGapId)
        || row.semanticGapIdentityVersion !== "m1-semantic-gap-subject-v1"
        || typeof row.factType !== "string" || typeof row.subjectKind !== "string"
        || row.semanticSubjectIdentity === null || typeof row.semanticSubjectIdentity !== "object"
        || !Number.isSafeInteger(row.multiplicity) || row.multiplicity < 1) fail(`${context} has an invalid semantic-group row`);
    target.set(row.semanticGapId, JSON.stringify(canonical(row)));
    multiplicities.set(row.semanticGapId, row.multiplicity);
  };
  const generatedGroupRows = matchingChildRows(join(snapshotReal, "public-symbol-accounting"), publicManifest, /^semantic-gap-groups-[0-9]{3}\.jsonl\.gz$/, (row) => readGroupRow(row, generatedGroupReceipt, generatedGroupMultiplicities, "generated semantic-gap receipt"));
  const independentGroupRows = matchingChildRows(join(snapshotReal, "audit-frames"), independentManifest, /^semantic-gap-groups-[0-9]{3}\.jsonl\.gz$/, (row) => readGroupRow(row, independentGroupReceipt, independentGroupMultiplicities, "independent semantic-gap receipt"));
  if (generatedGroupRows !== 15548 || independentGroupRows !== 15548
      || [...generatedGroupMultiplicities.values()].reduce((sum, count) => sum + count, 0) !== 15940
      || !sameMap(accountingSemanticGroups, generatedGroupMultiplicities)
      || !sameMap(generatedGroupMultiplicities, independentGroupMultiplicities)
      || !sameMap(generatedGroupReceipt, independentGroupReceipt)) {
    fail("semantic-gap group receipts do not preserve the exact 15,548-group/15,940-occurrence multiset");
  }
  const multiplicityHistogram = Object.fromEntries([...generatedGroupMultiplicities.values()].reduce((counts, multiplicity) => {
    counts.set(multiplicity, (counts.get(multiplicity) ?? 0) + 1);
    return counts;
  }, new Map()));
  if (JSON.stringify(multiplicityHistogram) !== JSON.stringify({ 1: 15158, 2: 388, 3: 2 })) fail("semantic-gap group multiplicity histogram drifted");

  const publicKindCounts = { "runtime-object-occurrence": 0, "public-symbol-gap": 0, "namespace-export": 0 };
  const generatedPublicRows = matchingChildRows(join(snapshotReal, "public-symbol-accounting"), publicManifest, /^public-surface-facts-[0-9]{3}\.jsonl\.gz$/, (row) => {
    if (!(row.factKind in publicKindCounts) || typeof row.publicFactId !== "string" || generatedPublicIds.has(row.publicFactId)) fail("generated public-surface union has an invalid or duplicate fact");
    publicKindCounts[row.factKind] += 1;
    generatedPublicIds.add(row.publicFactId);
    if (row.factKind === "public-symbol-gap") generatedPublicGapIds.add(row.publicFactId);
  });
  if (generatedPublicRows !== 64799 || publicKindCounts["runtime-object-occurrence"] !== 43857
      || publicKindCounts["public-symbol-gap"] !== 15940 || publicKindCounts["namespace-export"] !== 5002
      || !sameSet(generatedPublicGapIds, accountingGapIds)) {
    fail("generated public-surface union does not reconcile 64799 = 43857 + 15940 + 5002");
  }
  const independentKindCounts = { "runtime-object-occurrence": 0, "public-symbol-gap": 0, "namespace-export": 0 };
  const independentPublicRows = matchingChildRows(join(snapshotReal, "audit-frames"), independentManifest, /^public-surface-union-[0-9]{3}\.jsonl\.gz$/, (row) => {
    if (!(row.factKind in independentKindCounts) || typeof row.publicFactId !== "string" || independentPublicIds.has(row.publicFactId)) fail("independent public-surface union has an invalid or duplicate fact");
    independentKindCounts[row.factKind] += 1;
    independentPublicIds.add(row.publicFactId);
    if (row.factKind === "namespace-export") independentNamespaceIds.add(row.publicFactId);
  });
  if (independentPublicRows !== 64799 || !sameSet(generatedPublicIds, independentPublicIds)
      || JSON.stringify(independentKindCounts) !== JSON.stringify(publicKindCounts)) fail("independent and generated public-surface unions differ");

  const namespaceFrameIds = new Set();
  const namespaceFrameRows = matchingChildRows(join(snapshotReal, "audit-frames"), independentManifest, /^namespace-export-facts-pinned-source-[0-9]{3}\.jsonl\.gz$/, (row) => {
    if (typeof row.publicFactId !== "string" || namespaceFrameIds.has(row.publicFactId)) fail("independent namespace-export frame has missing or duplicate fact IDs");
    namespaceFrameIds.add(row.publicFactId);
  });
  if (namespaceFrameRows !== 5002 || !sameSet(namespaceFrameIds, independentNamespaceIds)) fail("independent namespace-export frame does not exactly match the public-surface namespace facts");

  const assignmentCounts = { assigned: 0, unresolved: 0 };
  const reviewedAssignments = new Map();
  const reviewedAssignmentRows = matchingChildRows(join(snapshotReal, "clusters"), clusterManifest, /^reviewed-assignments-[0-9]{3}\.jsonl\.gz$/, (row) => {
    if (typeof row.occurrenceId !== "string" || reviewedAssignments.has(row.occurrenceId)) fail("reviewed cluster assignments have missing or duplicate occurrence IDs");
    const primaryClusterId = row.primaryClusterId ?? null;
    if (!['assigned', 'unresolved'].includes(row.disposition)
        || (row.disposition === "assigned") !== (typeof primaryClusterId === "string")
        || (row.disposition === "unresolved" && primaryClusterId !== null)) fail(`reviewed cluster assignment ${row.occurrenceId} has an inconsistent disposition`);
    reviewedAssignments.set(row.occurrenceId, `${row.disposition}\0${primaryClusterId ?? ""}`);
  });
  if (reviewedAssignmentRows !== 492685 || reviewedAssignments.size !== 492685) fail("reviewed cluster assignment universe is not exactly 492,685 occurrences");
  const remainingGapAssignments = new Set(accountingGapIds);
  const assignmentRows = matchingChildRows(join(snapshotReal, "audit-frames"), independentManifest, /^cluster-assignment-reconciliation-[0-9]{3}\.jsonl\.gz$/, (row) => {
    if (typeof row.id !== "string") fail("cluster assignment reconciliation ID is missing");
    if ("legacyGapId" in row) fail("cluster assignment reconciliation retains a forbidden legacyGapId field");
    if (row.disposition === "assigned" && row.primaryClusterId !== null) assignmentCounts.assigned += 1;
    else if (row.disposition === "unresolved" && row.primaryClusterId === null) assignmentCounts.unresolved += 1;
    else fail(`cluster assignment ${row.id} has an inconsistent disposition`);
    if (remainingGapAssignments.delete(row.id)) {
      if (row.disposition !== "unresolved" || row.primaryClusterId !== null
          || row.semanticGapId !== accountingSemanticByGap.get(row.id)) fail(`public-symbol gap ${row.id} is not preserved as unresolved with its semantic group in cluster reconciliation`);
      return;
    }
    const reviewed = reviewedAssignments.get(row.id);
    if (reviewed === undefined) fail(`cluster reconciliation substitutes unknown occurrence ${row.id}`);
    if (reviewed !== `${row.disposition}\0${row.primaryClusterId ?? ""}`) fail(`cluster reconciliation changes reviewed disposition for ${row.id}`);
    reviewedAssignments.delete(row.id);
  });
  if (assignmentRows !== 508625 || reviewedAssignments.size !== 0 || remainingGapAssignments.size !== 0
      || assignmentCounts.assigned !== 488619 || assignmentCounts.unresolved !== 20006
      || assignmentCounts.assigned + assignmentCounts.unresolved !== assignmentRows) {
    fail("cluster assignment reconciliation is not exactly 508625 = 488619 assigned + 20006 unresolved");
  }

  const auditDirectory = realpathSync(options.auditDirectory);
  const expectedAuditDirectory = realpathSync(join(here, "generated/m1-audit-sage-10.9"));
  if (!isWithin(expectedAuditDirectory, auditDirectory) || basename(auditDirectory) !== "m1-final-002") fail("final audit directory is not the committed in-tree M1 final round");
  const auditPaths = Object.fromEntries([
    ["sample", "audit-sample.jsonl"],
    ["suppliedJudgments", "audit-supplied-judgments.jsonl"],
    ["judgments", "audit-judgments.jsonl"],
    ["summary", "audit-summary.json"],
    ["failures", "audit-failures.jsonl"],
    ["receipt", "audit-receipt.json"],
  ].map(([key, name]) => [key, join(auditDirectory, name)]));
  const auditSummary = parseJson(auditPaths.summary, "final audit summary");
  const auditReceipt = parseJson(auditPaths.receipt, "final audit receipt");
  if (auditSummary.toolVersion !== 2 || auditSummary.phase !== "acceptance-audit" || auditSummary.status !== "passed" || auditSummary.acceptanceClaim !== true) fail("final audit did not pass with tool v2");
  if (auditReceipt.toolVersion !== 2 || auditReceipt.phase !== "acceptance-audit" || auditReceipt.status !== "passed" || auditReceipt.acceptanceClaim !== true) fail("final audit receipt does not claim a passed tool-v2 acceptance audit");
  if (auditSummary.target?.sageVersion !== "10.9" || auditSummary.target?.sageCommit !== sageCommit) fail("final audit targets the wrong Sage release");
  if (auditSummary.failures?.total !== 0 || readJsonLines(auditPaths.failures).length !== 0) fail("final audit has failures");

  const planPath = join(here, "audit-plan.json");
  const adaptersPath = join(here, "m1-audit/m1-current.adapters.json");
  const toolPath = join(here, "m1-audit/audit-m1.mjs");
  const planReceipt = receipt(planPath);
  const adaptersReceipt = receipt(adaptersPath);
  const toolReceipt = receipt(toolPath);
  const adapters = parseJson(adaptersPath, "final audit adapters");
  assertReceipt(auditReceipt.inputs.plan, planReceipt, "audit plan");
  assertReceipt(auditReceipt.inputs.adapters, adaptersReceipt, "audit adapters");
  assertReceipt(auditReceipt.inputs.tool, toolReceipt, "audit tool");
  assertReceipt(auditReceipt.inputs.manifest, receipt(manifestPath), "frozen audit manifest");
  for (const key of ["sample", "judgments", "summary", "failures"]) assertReceipt(auditReceipt.outputs[key], receipt(auditPaths[key]), `audit ${key}`);

  const sampleRows = readJsonLines(auditPaths.sample);
  const suppliedJudgmentRows = readJsonLines(auditPaths.suppliedJudgments);
  const judgmentRows = readJsonLines(auditPaths.judgments);
  const judgmentBySampleId = new Map(judgmentRows.map((row) => [row.sampleId, row]));
  const suppliedJudgmentBySampleId = new Map(suppliedJudgmentRows.map((row) => [row.sampleId, JSON.stringify(canonical(row))]));
  const reviewContractHashes = new Set(sampleRows.map(({ reviewContractSha256 }) => reviewContractSha256));
  if (reviewContractHashes.size !== 1 || [...reviewContractHashes][0] === undefined) fail("final audit does not bind one review contract");
  const expectedReviewContractSha256 = sha256(JSON.stringify(canonical({
    toolSha256: toolReceipt.sha256,
    planSha256: planReceipt.sha256,
    adapterSha256: adaptersReceipt.sha256,
    manifestSha256: receipt(manifestPath).sha256,
  })));
  if ([...reviewContractHashes][0] !== expectedReviewContractSha256) fail("final audit review contract digest does not match its frozen inputs");
  if (sampleRows.length !== judgmentRows.length || new Set(sampleRows.map(({ sampleId }) => sampleId)).size !== sampleRows.length
      || new Set(judgmentRows.map(({ sampleId }) => sampleId)).size !== judgmentRows.length
      || sampleRows.some(({ sampleId }) => !judgmentRows.some((judgment) => judgment.sampleId === sampleId))) fail("final audit sample and judgment populations differ");
  if (suppliedJudgmentRows.length !== judgmentRows.length || suppliedJudgmentBySampleId.size !== suppliedJudgmentRows.length
      || judgmentRows.some((row) => suppliedJudgmentBySampleId.get(row.sampleId) !== JSON.stringify(canonical(row)))) {
    fail("preserved supplied judgments and canonical audit judgments differ in row set or content");
  }
  const declaredSampleCount = Object.values(auditSummary.sampleCounts ?? {}).reduce((sum, value) => sum + value, 0);
  if (declaredSampleCount !== sampleRows.length || sampleRows.length !== 10251) fail("final audit summary sample counts do not reconcile to the 10,251-item review");
  const actualSampleCounts = Object.fromEntries(["census", "statistical", "risk-supplement", "frame-difference"].map((kind) => [kind, sampleRows.filter((row) => row.selectionKind === kind).length]));
  if (JSON.stringify(canonical(auditSummary.sampleCounts)) !== JSON.stringify(canonical(actualSampleCounts))) fail("final audit summary redistributes sample selection kinds");
  if ((auditSummary.populations ?? []).length !== 8 || (auditSummary.frameReconciliations ?? []).length !== 7) fail("final audit does not cover eight populations and seven required reconciliations");
  const expectedPopulationIds = (adapters.populations ?? []).map(({ id }) => id);
  if (JSON.stringify(auditSummary.populations.map(({ id }) => id)) !== JSON.stringify(expectedPopulationIds)) fail("final audit population order or identities differ from adapters");
  for (const population of auditSummary.populations) {
    const selectedRows = sampleRows.filter((row) => row.populationId === population.id && ["census", "statistical"].includes(row.selectionKind));
    const reviewed = selectedRows.filter((row) => judgmentBySampleId.has(row.sampleId)).length;
    if (population.selected !== selectedRows.length || population.reviewed !== reviewed) fail(`final audit population ${population.id} selected/reviewed counts do not match rows`);
  }
  if (auditSummary.populations.some((population) => population.reviewed !== population.selected
      || Object.values(population.defects ?? {}).some((count) => count !== 0))) fail("final audit population reviews do not reconcile or contain defects");
  const expectedFrameIds = (adapters.frameReconciliations ?? []).map(({ id }) => id);
  if (JSON.stringify(auditSummary.frameReconciliations.map(({ id }) => id)) !== JSON.stringify(expectedFrameIds)) fail("final audit frame order or identities differ from adapters");
  for (const [frameIndex, frame] of auditSummary.frameReconciliations.entries()) {
    const adapterFrame = adapters.frameReconciliations[frameIndex];
    const frameSamples = sampleRows.filter((row) => row.selectionKind === "frame-difference" && row.populationId === frame.id);
    if (frame.generatedRecords !== adapterFrame.generated.expectedRecords
        || frame.independentRecords !== adapterFrame.independent.expectedRecords
        || frame.reviewedDifferences !== frameSamples.filter((row) => judgmentBySampleId.has(row.sampleId)).length
        || frame.missingJudgments !== frameSamples.filter((row) => !judgmentBySampleId.has(row.sampleId)).length) fail(`final audit frame ${frame.id} row counts do not reconcile`);
  }
  for (const frame of auditSummary.frameReconciliations) {
    const commonFailure = frame.additions !== 0 || frame.duplicates !== 0 || frame.countMismatches !== 0
      || frame.missingJudgments !== 0 || frame.defectDifferences !== 0;
    if (frame.id === "doctests") {
      const expectedReasons = {
        "independent-comment-only-prompt": 317,
        "independent-marker-comment-prompt": 4660,
        "independent-unparsed-noncomment-prompt": 1486,
      };
      if (commonFailure || frame.status !== "differences" || frame.omissions !== 6463
          || frame.reviewRequiredDifferences !== 6463 || frame.unexplainableDifferences !== 0
          || frame.reviewedDifferences !== 6463 || frame.explainedDifferences !== 6463
          || JSON.stringify(canonical(frame.explanationsByReason)) !== JSON.stringify(canonical(expectedReasons))) fail("doctest frame does not preserve exactly 6,463 independently explained typed omissions");
    } else if (commonFailure || frame.status !== "exact" || frame.omissions !== 0
        || frame.reviewRequiredDifferences !== 0 || frame.unexplainableDifferences !== 0
        || frame.reviewedDifferences !== 0 || frame.explainedDifferences !== 0
        || Object.keys(frame.explanationsByReason ?? {}).length !== 0) fail(`final audit frame ${frame.id} is not exact`);
  }
  const explanationCounts = {};
  for (const sample of sampleRows) {
    const judgment = judgmentBySampleId.get(sample.sampleId);
    if (sample.selectionKind === "frame-difference") {
      if (sample.populationId !== "doctests" || sample.differenceKind !== "omission"
          || judgment?.outcome !== "explained" || judgment.reasonCode !== sample.item?.reasonCode
          || !sample.allowedReasonCodes?.includes(judgment.reasonCode)) fail(`invalid explained frame judgment ${sample.sampleId}`);
      explanationCounts[judgment.reasonCode] = (explanationCounts[judgment.reasonCode] ?? 0) + 1;
    } else if (judgment?.outcome !== "correct") fail(`ordinary/risk sample ${sample.sampleId} is not judged correct`);
  }
  if (JSON.stringify(canonical(explanationCounts)) !== JSON.stringify(canonical({
    "independent-comment-only-prompt": 317,
    "independent-marker-comment-prompt": 4660,
    "independent-unparsed-noncomment-prompt": 1486,
  }))) fail("doctest explained-omission judgment reasons drifted");
  const riskSamples = sampleRows.filter((row) => row.selectionKind === "risk-supplement");
  if (riskSamples.length !== 243 || auditSummary.riskSupplements?.selected !== riskSamples.length
      || auditSummary.riskSupplements?.reviewed !== riskSamples.filter((row) => judgmentBySampleId.has(row.sampleId)).length
      || auditSummary.riskSupplements?.affectConfidenceCalculation !== false) fail("final audit risk-supplement summary does not reconcile");
  for (const key of ["planId", "roundId"]) if (auditSummary[key] !== auditReceipt[key]) fail(`final audit ${key} differs between summary and receipt`);
  if (JSON.stringify(canonical(auditSummary.target)) !== JSON.stringify(canonical(auditReceipt.target))) fail("final audit target differs between summary and receipt");
  if (!auditReceipt.inputs.suppliedJudgments) fail("final acceptance-audit receipt omits supplied-judgment provenance");
  assertReceipt(auditReceipt.inputs.suppliedJudgments, receipt(auditPaths.suppliedJudgments), "supplied audit judgments");

  const contractsReceipt = receipt(options.contracts);
  const baselineReceipt = receipt(options.baselineDescriptor);
  const comparatorReceipt = receipt(join(here, "compare-m1.mjs"));
  const driftFinalizerReceipt = receipt(join(here, "finalize-m1-drift.mjs"));
  const baselineDescriptor = parseJson(options.baselineDescriptor, "M1 baseline descriptor");
  if (baselineDescriptor.manifestSha256 !== receipt(manifestPath).sha256 || baselineDescriptor.contractsSha256 !== contractsReceipt.sha256) fail("drift baseline descriptor does not pin the frozen snapshot and contracts");

  const selfManifestPath = join(options.selfCheck, "manifest.json");
  const selfManifest = parseJson(selfManifestPath, "drift self-check manifest");
  const changesPath = join(options.selfCheck, "changes.jsonl");
  const moveHintsPath = join(options.selfCheck, "move-hints.jsonl");
  if (selfManifest.comparatorVersion !== 2 || selfManifest.comparisonKind !== "selfCheck" || readJsonLines(changesPath).length !== 0
      || readJsonLines(moveHintsPath).length !== 0) fail("drift self-check is not an empty self comparison");
  if (selfManifest.baseline?.manifestSha256 !== baselineDescriptor.manifestSha256 || selfManifest.candidate?.manifestSha256 !== baselineDescriptor.manifestSha256) fail("drift self-check does not bind the frozen snapshot");
  const selfArtifacts = new Map((selfManifest.artifacts ?? []).map((entry) => [entry.name, entry]));
  for (const [name, path] of [["changes.jsonl", changesPath], ["move-hints.jsonl", moveHintsPath]]) {
    if (!selfArtifacts.has(name)) fail(`drift self-check manifest omits ${name}`);
    assertReceipt(selfArtifacts.get(name), receipt(path), `drift self-check ${name}`);
  }

  execFileSync(process.execPath, [
    join(here, "finalize-m1-drift.mjs"),
    "--snapshot", options.snapshot,
    "--contracts", options.contracts,
    "--descriptor", options.baselineDescriptor,
    "--self-output", options.selfCheck,
    "--check",
  ], { stdio: "inherit", maxBuffer: 64 * 1024 * 1024 });

  const releaseComparison = parseJson(options.releaseComparison, "release comparison descriptor");
  if (releaseComparison.schemaVersion !== 1 || releaseComparison.status !== "not-applicable"
      || releaseComparison.baseline?.sageVersion !== "10.9" || releaseComparison.baseline?.sageCommit !== sageCommit
      || releaseComparison.candidate !== null || releaseComparison.report !== null
      || typeof releaseComparison.reason !== "string" || !releaseComparison.reason
      || typeof releaseComparison.requiredAction !== "string" || !releaseComparison.requiredAction) fail("M1 release comparison must honestly remain not applicable for the pinned baseline");

  const rootArtifacts = new Map(manifest.artifacts.map((entry) => [entry.name, entry]));
  if ([...rootArtifacts.keys()].some((name) => /^audit\//.test(name) || /(?:^|\/)m1-closure\.json$/.test(name)
      || /(?:^|\/)audit-(?:sample|supplied-judgments|judgments|summary|failures|receipt)\./.test(name))) {
    fail("frozen census manifest recursively includes acceptance-audit or closure outputs");
  }
  const assertFlattenedSet = (prefix, childManifest, childManifestPath) => {
    for (const [name, path, expected] of [
      ["manifest.json", childManifestPath, receipt(childManifestPath)],
      ...(childManifest.artifacts ?? []).map((entry) => [entry.name, join(dirname(childManifestPath), entry.name), {
        bytes: entry.compressedBytes ?? entry.bytes,
        sha256: entry.compressedSha256 ?? entry.sha256,
      }]),
    ]) {
      const rootEntry = rootArtifacts.get(`${prefix}/${name}`);
      if (!rootEntry) fail(`frozen root omits ${prefix}/${name}`);
      const actual = receipt(path);
      assertReceipt(actual, expected, `${prefix}/${name} child`);
      assertReceipt(rootEntry, actual, `${prefix}/${name} root`);
    }
  };
  assertFlattenedSet("public-symbol-accounting", publicManifest, publicManifestPath);
  assertFlattenedSet("public-symbol-accounting/gap-review", gapReviewManifest, gapReviewManifestPath);
  assertFlattenedSet("audit-frames", independentManifest, independentManifestPath);
  assertFlattenedSet("clusters", clusterManifest, clusterManifestPath);
  const tooling = new Map(manifest.toolingContracts.map((entry) => [entry.id, entry.sha256]));
  const publicGeneratorReceipt = receipt(join(here, "generate-m1-public-symbol-accounting.py"));
  const gapReviewGeneratorReceipt = receipt(join(here, "public-symbol-gap-review/review.py"));
  const independentGeneratorReceipt = receipt(join(here, "m1-audit/independent-frames/generate.py"));
  if (tooling.get("m1-public-symbol-accounting-generator") !== publicGeneratorReceipt.sha256
      || tooling.get("m1-public-symbol-gap-review") !== gapReviewGeneratorReceipt.sha256
      || tooling.get("m1-independent-frame-generator") !== independentGeneratorReceipt.sha256) fail("root tooling contracts do not bind public-symbol and independent-frame generators");

  const closure = {
    schemaVersion: 1,
    closureKind: "sagejs-m1-closure",
    status: "complete",
    generator: receipt(self),
    frozenSnapshot: { ...receipt(manifestPath), sageCommit },
    publicSymbolAccounting: {
      manifest: receipt(publicManifestPath),
      generator: publicGeneratorReceipt,
      gapReview: {
        manifest: receipt(gapReviewManifestPath),
        generator: gapReviewGeneratorReceipt,
      },
      gates: {
        exactAccountingFrame: true,
        pinnedPublicSymbolAuthority: false,
        reviewedGapAssignments: gapReviewManifest.counts.reviewedGapFacts,
        unreviewedGapAssignments: 0,
      },
    },
    independentFrames: {
      manifest: receipt(independentManifestPath),
      generator: independentGeneratorReceipt,
    },
    finalAudit: {
      directory: relative(here, auditDirectory),
      plan: planReceipt,
      adapters: adaptersReceipt,
      tool: toolReceipt,
      reviewContract: { sha256: [...reviewContractHashes][0] },
      sample: receipt(auditPaths.sample),
      suppliedJudgments: receipt(auditPaths.suppliedJudgments),
      judgments: receipt(auditPaths.judgments),
      summary: receipt(auditPaths.summary),
      failures: receipt(auditPaths.failures),
      receipt: receipt(auditPaths.receipt),
    },
    drift: {
      comparator: comparatorReceipt,
      finalizer: driftFinalizerReceipt,
      artifactContracts: contractsReceipt,
      baselineDescriptor: baselineReceipt,
      selfCheck: {
        ...receipt(selfManifestPath),
        manifestSha256: sha256(regularBytes(selfManifestPath, "self-check manifest")),
        comparisonKind: "selfCheck",
        changes: 0,
        changesArtifact: receipt(changesPath),
        moveHints: 0,
        moveHintsArtifact: receipt(moveHintsPath),
      },
      releaseComparison: { ...receipt(options.releaseComparison), status: "not-applicable" },
    },
  };
  const expected = json(closure);
  if (options.check) {
    if (regularBytes(options.output, "M1 closure").toString("utf8") !== expected) fail(`M1 closure drift: ${options.output}`);
  } else writeFileSync(options.output, expected);
}

main();

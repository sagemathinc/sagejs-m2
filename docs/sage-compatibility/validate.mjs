#!/usr/bin/env node

import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { gunzipSync } from "node:zlib";

const root = dirname(fileURLToPath(import.meta.url));
const repositoryRoot = resolve(root, "../..");

async function json(name) {
  return JSON.parse(await readFile(resolve(root, name), "utf8"));
}

async function jsonLines(name) {
  const text = await readFile(resolve(root, name), "utf8");
  return text.trimEnd().split("\n").filter(Boolean).map((line) => JSON.parse(line));
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function unique(values, label) {
  assert(new Set(values).size === values.length, `${label} must be unique`);
}

function keysExact(value, expected, label) {
  const actual = Object.keys(value).sort();
  const wanted = [...expected].sort();
  assert(JSON.stringify(actual) === JSON.stringify(wanted), `${label} keys differ: ${actual.join(", ")}`);
}

const baseline = await json("baseline.json");
const ledger = await json("capability-ledger.seed.json");
const providers = await json("providers.json");
const taxonomy = await json("taxonomy.json");
const m1 = await json("generated/sage-10.9/manifest.json");
const exportRuntime = await json("generated/sage-10.9/public-export-runtime-validation.json");
const m1Sagejs = await json("generated/sagejs-950f0134/manifest.json");
const packageAuditComposite = await json("generated/sage-10.9/package-audit-composite/manifest.json");
const publicSymbolAccounting = await json("generated/sage-10.9/public-symbol-accounting/manifest.json");
const publicSymbolGapReview = await json("generated/sage-10.9/public-symbol-accounting/gap-review/manifest.json");
const reviewedCapabilityAccounting = await json("generated/sage-10.9/public-symbol-accounting/reviewed-capability-accounting/manifest.json");
const independentAuditFrames = await json("generated/sage-10.9/audit-frames/manifest.json");
const auditPlan = await json("audit-plan.json");

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

async function verifyExternalArtifactSet(label, set) {
  const directory = resolve(root, "generated/sage-10.9", set.directory);
  const manifestContent = await readFile(resolve(directory, set.receipt.name));
  assert(manifestContent.byteLength === set.receipt.bytes, `${label}: manifest byte count drift`);
  assert(sha256(manifestContent) === set.receipt.sha256, `${label}: manifest digest drift`);
  unique(set.artifacts.map(({ name }) => name), `${label} artifact names`);
  for (const artifact of set.artifacts) {
    const content = await readFile(resolve(directory, artifact.name));
    if (artifact.compressedBytes !== undefined) {
      assert(content.byteLength === artifact.compressedBytes, `${label}/${artifact.name}: compressed byte count drift`);
      assert(sha256(content) === artifact.compressedSha256, `${label}/${artifact.name}: compressed hash drift`);
      const decompressed = gunzipSync(content);
      assert(decompressed.byteLength === artifact.uncompressedBytes, `${label}/${artifact.name}: uncompressed byte count drift`);
      assert(sha256(decompressed) === artifact.uncompressedSha256, `${label}/${artifact.name}: uncompressed hash drift`);
      const rows = decompressed.toString("utf8").trimEnd().split("\n").filter(Boolean).length;
      assert(rows === artifact.rows, `${label}/${artifact.name}: row count drift`);
    } else {
      assert(content.byteLength === artifact.bytes, `${label}/${artifact.name}: byte count drift`);
      assert(sha256(content) === artifact.sha256, `${label}/${artifact.name}: hash drift`);
      if (artifact.rows !== undefined) {
        const lines = content.toString("utf8").trimEnd().split("\n");
        const rows = artifact.format === "json" ? 1 : artifact.format === "markdown" ? lines.length : lines.filter(Boolean).length;
        assert(rows === artifact.rows, `${label}/${artifact.name}: row count drift`);
      }
    }
  }
}

assert(baseline.schemaVersion === 1, "baseline schemaVersion must be 1");
assert(baseline.sage.version === "10.9", "baseline must pin Sage 10.9");
assert(baseline.sage.sourceCommit === "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50", "unexpected Sage source commit");
assert(baseline.sage.census.referenceAreas === 78, "unexpected reference-area count");
assert(baseline.sage.census.documentedModuleTargets === 2361, "unexpected documented-module count");
assert(baseline.sage.census.pythonAndCythonFiles === 2999, "unexpected Sage source count");
assert(Object.values(baseline.sage.census.packageTypes).reduce((a, b) => a + b, 0) === baseline.sage.census.effectivePackageManifests, "package type counts must sum to package total");
assert(Object.values(baseline.sagejs.capabilityDashboard.states).reduce((a, b) => a + b, 0) === baseline.sagejs.capabilityDashboard.records, "capability states must sum to dashboard total");
assert(Object.values(baseline.sagejs.capabilityDashboard.evidenceQualities).reduce((a, b) => a + b, 0) === baseline.sagejs.capabilityDashboard.records, "capability evidence qualities must sum to dashboard total");
assert(Object.values(baseline.sagejs.nativeExports.dispositions).reduce((a, b) => a + b, 0) === baseline.sagejs.nativeExports.total, "native dispositions must sum to export total");

assert(m1.schemaVersion === 1, "M1 manifest schemaVersion must be 1");
assert(m1.generatorVersion === 1, "unexpected M1 generator version");
assert(m1.sageCommit === baseline.sage.sourceCommit, "M1 and baseline Sage commits differ");
const toolingPaths = new Map([
  ["m1-audit-tool", { path: "m1-audit/audit-m1.mjs", version: 2 }],
  ["m1-backend-attribution-extractor", { path: "backend-attribution/extract.py", version: 1 }],
  ["m1-cluster-generator", { path: "cluster-m1.mjs", version: 1 }],
  ["m1-export-extractor", { path: "extract-m1-exports.py", version: 1 }],
  ["m1-independent-frame-generator", { path: "m1-audit/independent-frames/generate.py", version: 1 }],
  ["m1-native-doctest-extractor", { path: "extract-m1-doctests.py", version: 1 }],
  ["m1-package-decision-generator", { path: "generate-m1-package-decisions.mjs", version: 1 }],
  ["m1-package-extractor", { path: "extract-m1-packages.mjs", version: 1 }],
  ["m1-package-audit-composite-generator", { path: "package-audit-composite/generate.mjs", version: 1 }],
  ["m1-package-audit-composite-schema", { path: "package-audit-composite/package-audit-record.schema.json", version: 1 }],
  ["m1-public-symbol-accounting-generator", { path: "generate-m1-public-symbol-accounting.py", version: 1 }],
  ["m1-public-symbol-gap-review", { path: "public-symbol-gap-review/review.py", version: 1 }],
  ["m1-reviewed-capability-accounting-generator", { path: "generate-m1-reviewed-capability-accounting.py", version: 1 }],
  ["m1-root-generator", { path: "generate-m1.mjs", version: 1 }],
  ["m1-sagejs-mapper", { path: "extract-m1-sagejs.mjs", version: 1 }],
  ["m1-sphinx-extractor", { path: "extract-m1-sphinx.py", version: 1 }],
]);
unique(m1.toolingContracts.map(({ id }) => id), "M1 tooling contract IDs");
assert(m1.toolingContracts.length === toolingPaths.size, "M1 tooling contract set is incomplete");
for (const tool of m1.toolingContracts) {
  assert(toolingPaths.has(tool.id), `${tool.id}: unknown tooling contract`);
  const expected = toolingPaths.get(tool.id);
  assert(tool.version === expected.version, `${tool.id}: unexpected tooling contract version`);
  assert(sha256(await readFile(resolve(root, expected.path))) === tool.sha256, `${tool.id}: tooling source digest drift`);
}
assert(m1.counts.referenceAreas === 78, "unexpected generated reference-area count");
assert(m1.counts.documentedModules === 2361, "unexpected generated documented-module count");
assert(m1.counts.trackedSourceFiles === 4180, "unexpected generated source-file count");
assert(m1.counts.publicSymbolCandidates === 13549, "unexpected generated public-symbol candidate count");
assert(m1.counts.publicExportGraph.allModules === 171, "unexpected all.py module count");
assert(m1.counts.publicExportGraph.rootReachableAllModules === 117, "unexpected sage.all reachable module count");
assert(m1.counts.publicExportGraph.sageAllResolvedPublicNames === 1875, "unexpected sage.all candidate count");
assert(m1.counts.publicExportGraph.unresolvedStarImports === 0, "unexpected unresolved star-import count");
assert(exportRuntime.runtime.sageCommit === baseline.sage.sourceCommit, "runtime export receipt targets the wrong Sage commit");
assert(exportRuntime.runtime.runtimeValidatedModules === 170, "unexpected runtime-validated export-module count");
assert(exportRuntime.runtime.nameMismatches === 0, "runtime export receipt contains namespace mismatches");
assert(exportRuntime.runtime.runtimeUnavailableModules.length === 1, "unexpected runtime-unavailable export modules");
assert(m1.counts.nativeDoctests.eligibleTrackedFiles === 4308, "unexpected native doctest Git-tree frame");
assert(m1.counts.nativeDoctests.examples === 448828, "unexpected native doctest example count");
assert(m1.counts.nativeDoctests.lexicalSagePromptLines === 455260, "unexpected lexical Sage prompt count");
assert(m1.counts.nativeDoctests.nativePythonExamplePromptLines === 31, "native Python prompts must remain explicit");
assert(m1.counts.nativeDoctests.failures === 0, "native doctest extraction failures must be zero");
assert(m1.counts.sphinx.documentedModules === 2361, "Sphinx frame must cover every documented module");
assert(m1.counts.sphinx.pythonDomainOccurrences === 43857, "unexpected Sphinx Python-domain occurrence count");
const sphinxLimitation = m1.knownLimitations.find(({ scope }) => scope === "sphinx-public-symbol-frame");
assert(sphinxLimitation.authority.includes("not a complete pinned-source public API"), "Sphinx scope must not claim pinned-source API completeness");
assert(sphinxLimitation.failedWorkerModules === 29, "unexpected Sphinx worker-failure gap");
assert(sphinxLimitation.importFailureOccurrences === 264, "unexpected Sphinx import-failure gap");
assert(sphinxLimitation.definitionSourceMismatches === 1072, "unexpected Sphinx pinned-source mismatch count");
assert(m1.counts.clusters.occurrences === 492685, "cluster inputs must cover the Sphinx and doctest frames");
assert(m1.counts.clusters.reviewedClusters === 5893, "unexpected reviewed capability-cluster count");
assert(m1.counts.clusters.unreviewedOccurrences === 0, "reviewed cluster frame contains unreviewed occurrences");
assert(m1.counts.clusters.orphanOccurrences === 0, "reviewed cluster frame contains orphan occurrences");
assert(m1.counts.clusters.hardDependencyEdges === 27, "unexpected reviewed hard-dependency edge count");
assert(m1.counts.clusters.cyclicSerialBlockerSccs === 0, "reviewed dependency graph contains a serial blocker cycle");
assert(m1.counts.backendAttribution.clues === 6326, "unexpected static backend clue count");
assert(m1.counts.backendAttribution.replacementWorkItems === 79, "unexpected backend replacement queue count");
assert(m1.counts.packageDecisions.packages === 437, "package decisions must cover every package manifest");
assert(m1.counts.packageAuditComposite.packages === 437, "package audit composite must join every package manifest and decision");
assert(m1.counts.packageAuditComposite.recordsWithUnresolvedFields === 437, "package composite must preserve unresolved decision fields");
assert(m1.counts.publicSymbolAccounting.normalizedPublicSurfaceFacts === 64799, "public-symbol accounting union must contain 64,799 facts");
assert(m1.counts.publicSymbolAccounting.runtimeObjectOccurrences === 43857, "unexpected public-symbol runtime occurrence count");
assert(m1.counts.publicSymbolAccounting.typedGapFacts === 15940, "unexpected typed public-symbol gap count");
assert(m1.counts.publicSymbolAccounting.semanticGapGroups === 15548, "unexpected semantic public-symbol gap group count");
assert(m1.counts.publicSymbolAccounting.repeatedSemanticGapObservations === 392, "unexpected repeated semantic-gap observation count");
assert(m1.counts.publicSymbolAccounting.namespaceExports === 5002, "unexpected namespace alias fact count");
assert(m1.counts.publicSymbolAccounting.reviewedGapAssignments === 0, "base public-symbol accounting must remain an immutable unreviewed proposal frame");
assert(m1.counts.publicSymbolAccounting.unreviewedGapAssignments === 15940, "base public-symbol accounting proposal count drift");
assert(Object.entries(publicSymbolAccounting.gates).every(([gate, value]) =>
  gate === "pinnedPublicSymbolAuthority" ? value === false : value === true
), "public-symbol accounting has a failed or dishonest authority gate");
assert(publicSymbolAccounting.semanticGapIdentity.version === "m1-semantic-gap-subject-v1", "unexpected semantic-gap identity version");
assert(publicSymbolAccounting.artifacts
  .filter(({ name }) => name.startsWith("semantic-gap-groups-"))
  .reduce((sum, { rows }) => sum + rows, 0) === 15548, "semantic-gap group artifacts do not reconcile");
assert(m1.counts.publicSymbolGapReview.reviewedGapFacts === 15940, "public-symbol gap review must cover every typed gap");
assert(m1.counts.publicSymbolGapReview.unresolvedCompatibilityGaps === 15940, "public-symbol gaps must remain unresolved evidence gaps");
assert(Object.entries(publicSymbolGapReview.gates).every(([gate, value]) =>
  gate === "pinnedPublicSymbolAuthority" ? value === false : value === true
), "public-symbol gap review has a failed or dishonest authority gate");
assert(m1.counts.reviewedCapabilityAccounting.normalizedCapabilityAssignments === 508625, "reviewed capability composite must cover every occurrence and gap");
assert(m1.counts.reviewedCapabilityAccounting.semanticGapGroups === 15548, "reviewed capability composite semantic group count drift");
assert(m1.counts.reviewedCapabilityAccounting.repeatedSemanticGapObservations === 392, "reviewed capability composite semantic multiplicity drift");
assert(m1.counts.semanticClusterUniverse.occurrences === 508625, "semantic cluster universe must include runtime symbols, doctests, and reviewed gaps");
assert(m1.counts.semanticClusterUniverse.primaryClusterAssignments === 488619, "unexpected primary-cluster assignment count");
assert(m1.counts.semanticClusterUniverse.unresolvedOccurrences === 20006, "unexpected composite unresolved occurrence count");
assert(m1.counts.semanticClusterUniverse.unreviewedOccurrences === 0, "composite semantic cluster universe contains unreviewed occurrences");
assert(m1.counts.semanticClusterUniverse.orphanOccurrences === 0, "composite semantic cluster universe contains orphan occurrences");
assert(m1.counts.semanticClusterUniverse.semanticGapGroups === 15548, "composite semantic cluster universe has the wrong gap group count");
assert(m1.counts.semanticClusterUniverse.repeatedSemanticGapObservations === 392, "composite semantic cluster universe has the wrong repeated-gap count");
assert(m1.counts.semanticClusterUniverse.namespaceAliasFactsExcluded === 5002, "namespace aliases must be explicitly excluded from semantic clustering");
assert(m1.counts.independentAuditFrames.publicSurfaceTotal === 64799, "independent public-surface frame count drift");
assert(m1.counts.independentAuditFrames.publicSurfaceSemanticGapGroups === 15548, "independent semantic-gap group count drift");
assert(m1.counts.independentAuditFrames.doctestPromptTotal === 455291, "independent doctest prompt frame count drift");
assert(m1.counts.independentAuditFrames.clusterAssignmentsTotal === 508625, "independent capability assignment frame count drift");
assert(m1.counts.independentAuditFrames.clusterAssignmentsUnreviewed === 0, "independent assignment frame has unreviewed records");
assert(m1.counts.independentAuditFrames.clusterAssignmentOrphans === 0, "independent assignment frame has orphan records");
assert(m1.counts.sagejsMapper.surface.total === 2245, "root snapshot Sage.js mapper receipt has the wrong surface count");
assert(m1.counts.packageManifests === 437, "unexpected generated package count");
assert(m1.counts.packageEvidence.treeEntries === 5771, "package evidence must cover the complete Git tree");
assert(m1.counts.packageEvidence.treeSymlinks === 38, "package evidence must retain every symlink");
assert(m1.counts.packageEvidence.assignedTreeEntries === 5761, "unexpected typed-package tree-entry count");
assert(m1.counts.packageEvidence.unassignedTreeEntries === 10, "unexpected unassigned package-tree entry count");
assert(m1.counts.packageEvidence.serializedTreeEntries === 5771, "serialized package-tree evidence must reconcile");
assert(m1.counts.packageEvidence.serializedTreeFiles === 5733, "serialized package-tree file count must reconcile");
assert(m1.counts.packageEvidence.serializedTreeSymlinks === 38, "serialized package-tree symlink count must reconcile");
assert(m1.counts.packageEvidence.dependencyFiles === 410, "unexpected package dependency declaration count");
assert(m1.counts.packageEvidence.dependencyTokensByKind.unresolved === 1, "unexpected unresolved dependency-token count");
assert(m1.counts.packageEvidence.packagesWithForbiddenDependencyPath === 24, "unexpected forbidden-provider package path count");
assert(m1Sagejs.sagejs.commit === baseline.sagejs.sourceCommit, "M1 Sage.js mapper targets the wrong commit");
assert(m1Sagejs.sage.commit === baseline.sage.sourceCommit, "M1 Sage.js mapper targets the wrong Sage commit");
assert(m1Sagejs.counts.surface.total === 2245, "unexpected Sage.js surface record count");
assert(m1Sagejs.counts.evidence.trackedTestSources.total === 247, "Sage.js mapper must classify every tracked test source");
assert(m1Sagejs.counts.providerPlatform.forbiddenRuntimeDependencyAudit.checkedIdentities === 4282, "unexpected provider dependency-audit frame");
assert(m1Sagejs.counts.providerPlatform.forbiddenRuntimeDependencyAudit.hits.length === 0, "forbidden whole-CAS dependency found in Sage.js");
assert(m1Sagejs.counts.sageLinks.semanticCompatibilityInferences === 0, "static Sage.js joins must not infer semantic compatibility");
assert(m1.authority.explicitlyPending.length > 0, "M1 must expose incomplete census work");
assert(auditPlan.planId === "sagejs-m1-audit-v1", "unexpected M1 audit plan");
assert(auditPlan.target.sageCommit === baseline.sage.sourceCommit, "audit plan and baseline Sage commits differ");
assert(auditPlan.exactFrameReconciliations.length === 7, "M1 must reconcile all seven generated populations");
assert(auditPlan.sample.populations === 8, "M1 audit Bonferroni correction must cover all eight populations");
assert(auditPlan.sample.bonferroniAlphaPerPopulation === 0.00625, "unexpected M1 per-population alpha");
assert(auditPlan.sample.maximumRecordsPerNonCensusPopulation === 505, "unexpected M1 sample size");
assert(auditPlan.sample.zeroDefectMaterialUpperBoundAt505 < 0.01, "zero-defect M1 material-error bound must be below one percent");
assert(auditPlan.sample.materialErrorAcceptance.includes("0.01"), "M1 material-error threshold must be below one percent");
assert(auditPlan.sample.criticalErrorAcceptance === "zero", "critical M1 errors must fail closure");
unique(m1.artifacts.map(({ name }) => name), "M1 artifact names");
for (const { name } of m1.artifacts) {
  assert(!name.startsWith("/") && !name.split("/").includes(".."), `${name}: artifact path must remain within the Sage snapshot`);
}
for (const artifact of m1.artifacts) {
  const content = await readFile(resolve(root, "generated/sage-10.9", artifact.name));
  assert(content.byteLength === artifact.bytes, `${artifact.name}: byte count drift`);
  assert(sha256(content) === artifact.sha256, `${artifact.name}: digest drift`);
  const uncompressed = artifact.format === "jsonl-gzip" ? gunzipSync(content) : content;
  if (artifact.uncompressedBytes !== undefined) {
    assert(uncompressed.byteLength === artifact.uncompressedBytes, `${artifact.name}: uncompressed byte count drift`);
    assert(sha256(uncompressed) === artifact.uncompressedSha256, `${artifact.name}: uncompressed digest drift`);
  }
  const rows = artifact.format === "json"
    ? 1
    : uncompressed.toString("utf8").trimEnd().split("\n").filter(Boolean).length;
  assert(rows === artifact.rows, `${artifact.name}: row count drift`);
}
for (const artifact of m1.externalArtifactSets.nativeDoctests.artifacts) {
  const content = await readFile(resolve(root, "generated/sage-10.9/native-doctests", artifact.name));
  assert(content.byteLength === artifact.compressedBytes, `${artifact.name}: compressed byte count drift`);
  assert(sha256(content) === artifact.compressedSha256, `${artifact.name}: compressed hash drift`);
  const decompressed = gunzipSync(content);
  assert(decompressed.byteLength === artifact.uncompressedBytes, `${artifact.name}: uncompressed byte count drift`);
  assert(sha256(decompressed) === artifact.uncompressedSha256, `${artifact.name}: uncompressed hash drift`);
  assert(decompressed.toString("utf8").trimEnd().split("\n").filter(Boolean).length === artifact.rows, `${artifact.name}: native doctest row count drift`);
}
keysExact(
  m1.externalArtifactSets,
  ["nativeDoctests", "sphinx", "clusters", "backendAttribution", "publicSymbolAccounting", "publicSymbolGapReview", "reviewedCapabilityAccounting", "packageAuditComposite", "independentAuditFrames", "packageDecisions", "sagejsMapper"],
  "M1 external artifact sets",
);
const externalDirectories = {
  nativeDoctests: "native-doctests",
  sphinx: "sphinx",
  clusters: "clusters",
  backendAttribution: "backend-attribution",
  publicSymbolAccounting: "public-symbol-accounting",
  publicSymbolGapReview: "public-symbol-accounting/gap-review",
  reviewedCapabilityAccounting: "public-symbol-accounting/reviewed-capability-accounting",
  packageAuditComposite: "package-audit-composite",
  independentAuditFrames: "audit-frames",
  packageDecisions: ".",
  sagejsMapper: "../sagejs-950f0134",
};
for (const name of ["nativeDoctests", "sphinx", "clusters", "backendAttribution", "publicSymbolAccounting", "publicSymbolGapReview", "reviewedCapabilityAccounting", "packageAuditComposite", "independentAuditFrames", "packageDecisions", "sagejsMapper"]) {
  assert(m1.externalArtifactSets[name].directory === externalDirectories[name], `${name}: unexpected artifact-set directory`);
  await verifyExternalArtifactSet(name, m1.externalArtifactSets[name]);
}
const rootArtifactNames = new Set(m1.artifacts.map(({ name }) => name));
for (const name of ["nativeDoctests", "sphinx", "clusters", "backendAttribution", "publicSymbolAccounting", "publicSymbolGapReview", "reviewedCapabilityAccounting", "packageAuditComposite", "independentAuditFrames"]) {
  const set = m1.externalArtifactSets[name];
  for (const artifact of set.artifacts) {
    assert(rootArtifactNames.has(`${set.directory}/${artifact.name}`), `${name}/${artifact.name}: missing root manifest binding`);
  }
  assert(rootArtifactNames.has(`${set.directory}/${set.receipt.name}`), `${name}: missing root manifest receipt binding`);
}
assert(rootArtifactNames.has("package-decisions.seed.jsonl"), "package decisions are missing from the root artifact frame");
assert(rootArtifactNames.has("package-decisions.summary.json"), "package decision receipt is missing from the root artifact frame");
assert(Object.entries(reviewedCapabilityAccounting.gates).every(([gate, value]) =>
  gate === "pinnedPublicSymbolAuthority" ? value === false : value === true
), "reviewed capability accounting has a failed or dishonest authority gate");
assert(independentAuditFrames.artifacts.length === 196, "independent audit frame shard count drift");
assert(independentAuditFrames.artifacts.reduce((sum, artifact) => sum + artifact.rows, 0) === 1571430,
  "independent audit frame serialized row count drift");
assert(Object.entries(independentAuditFrames.gates).every(([gate, value]) =>
  gate === "pinnedPublicSymbolAuthority" ? value === false : value === true
), "independent audit frames have a failed or dishonest authority gate");
const independentInputsText = JSON.stringify(independentAuditFrames.inputs);
assert(!independentInputsText.includes("generated/sage-10.9/manifest.json"),
  "independent audit frames recursively consume the sampled root manifest");
assert(!independentInputsText.includes("generated/sage-10.9/audit/"),
  "independent audit frames consume final audit output");
const independentRootArtifactNames = [
  "documented-modules.jsonl",
  "package-manifests.jsonl",
  "public-export-candidates.jsonl",
  "public-export-runtime-validation.json",
  "public-symbol-candidates.jsonl",
  "reference-areas.jsonl",
  "source-files.jsonl",
];
keysExact(independentAuditFrames.inputs.rootArtifacts, independentRootArtifactNames,
  "independent audit nonrecursive root-artifact inputs");
for (const name of independentRootArtifactNames) {
  const input = independentAuditFrames.inputs.rootArtifacts[name];
  const artifact = m1.artifacts.find((candidate) => candidate.name === name);
  assert(input.rows === artifact.rows, `${name}: independent input row count drift`);
  assert(input.bytes === artifact.bytes, `${name}: independent input byte count drift`);
  assert(input.sha256 === artifact.sha256, `${name}: independent input digest drift`);
}
for (const [inputName, setName] of [
  ["clusterManifest", "clusters"],
  ["gapReviewManifest", "publicSymbolGapReview"],
  ["nativeDoctestManifest", "nativeDoctests"],
  ["sphinxManifest", "sphinx"],
]) {
  const input = independentAuditFrames.inputs[inputName];
  const receipt = m1.externalArtifactSets[setName].receipt;
  assert(input.bytes === receipt.bytes, `${inputName}: independent nested-manifest byte count drift`);
  assert(input.sha256 === receipt.sha256, `${inputName}: independent nested-manifest digest drift`);
}
const reviewedGapArtifact = publicSymbolGapReview.artifacts.find(
  ({ name }) => name === "reviewed-gap-assignments.jsonl.gz",
);
assert(independentAuditFrames.inputs.gapReviewAssignments.rows === reviewedGapArtifact.rows,
  "independent reviewed-gap input row count drift");
assert(independentAuditFrames.inputs.gapReviewAssignments.bytes === reviewedGapArtifact.compressedBytes,
  "independent reviewed-gap input byte count drift");
assert(independentAuditFrames.inputs.gapReviewAssignments.sha256 === reviewedGapArtifact.compressedSha256,
  "independent reviewed-gap input digest drift");
const reviewedCapabilityInputs = new Map(reviewedCapabilityAccounting.inputs.map((input) => [input.path, input]));
for (const [path, setName] of [
  ["docs/sage-compatibility/generated/sage-10.9/clusters/manifest.json", "clusters"],
  ["docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting/manifest.json", "publicSymbolAccounting"],
  ["docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting/gap-review/manifest.json", "publicSymbolGapReview"],
]) {
  const input = reviewedCapabilityInputs.get(path);
  const receipt = m1.externalArtifactSets[setName].receipt;
  assert(input.bytes === receipt.bytes, `${path}: reviewed capability input byte count drift`);
  assert(input.sha256 === receipt.sha256, `${path}: reviewed capability input digest drift`);
}
const publicSymbolInput = publicSymbolGapReview.inputs.publicSymbolAccountingManifest;
assert(publicSymbolInput.bytes === m1.externalArtifactSets.publicSymbolAccounting.receipt.bytes,
  "public-symbol gap review base manifest byte count drift");
assert(publicSymbolInput.sha256 === m1.externalArtifactSets.publicSymbolAccounting.receipt.sha256,
  "public-symbol gap review base manifest digest drift");
assert(Object.values(packageAuditComposite.gates).every((value) => value === true), "package audit composite has a failed gate");
for (const [inputName, artifactName] of [
  ["packageManifests", "package-manifests.jsonl"],
  ["packageDecisions", "package-decisions.seed.jsonl"],
]) {
  const input = packageAuditComposite.inputs[inputName];
  const artifact = m1.artifacts.find(({ name }) => name === artifactName);
  assert(input.rows === artifact.rows, `${inputName}: package composite input row count drift`);
  assert(input.bytes === artifact.bytes, `${inputName}: package composite input byte count drift`);
  assert(input.sha256 === artifact.sha256, `${inputName}: package composite input digest drift`);
}
const packageDecisionSummary = await json("generated/sage-10.9/package-decisions.summary.json");
assert(packageDecisionSummary.acceptanceInvariants.exactPackageCoverage === true, "package decisions do not cover the package census");
assert(packageDecisionSummary.acceptanceInvariants.acceptedForbiddenPathsWithoutRemovalEvidence === 0, "a forbidden dependency path was accepted without removal evidence");
assert(packageDecisionSummary.counts.packagesWithAnyUnresolved === 437, "package decision review status must remain explicit");
for (const artifact of m1Sagejs.artifacts) {
  const content = await readFile(resolve(root, "generated/sagejs-950f0134", artifact.name));
  const text = content.toString("utf8");
  assert(content.byteLength === artifact.bytes, `${artifact.name}: Sage.js mapper byte count drift`);
  assert(sha256(content) === artifact.sha256, `${artifact.name}: Sage.js mapper hash drift`);
  assert(text.trimEnd().split("\n").filter(Boolean).length === artifact.rows, `${artifact.name}: Sage.js mapper row count drift`);
}
const packageRows = await jsonLines("generated/sage-10.9/package-manifests.jsonl");
const unassignedPackageTreeEntries = await jsonLines("generated/sage-10.9/package-unassigned-tree-entries.jsonl");
assert(packageRows.length === 437, "package manifest artifact must contain 437 rows");
assert(unassignedPackageTreeEntries.length === 10, "unassigned package-tree artifact must contain ten rows");
const serializedPackageTreeEntries = [
  ...packageRows.flatMap(({ treeEntries }) => treeEntries),
  ...unassignedPackageTreeEntries,
];
const serializedPackageTreePaths = serializedPackageTreeEntries.map(({ path }) => path);
unique(serializedPackageTreePaths, "serialized package-tree paths");
assert(serializedPackageTreePaths.length === 5771, "serialized package-tree paths must cover all tracked entries");
assert(serializedPackageTreeEntries.filter(({ kind }) => kind === "file").length === 5733, "serialized package-tree files must reconcile");
assert(serializedPackageTreeEntries.filter(({ kind }) => kind === "symlink").length === 38, "serialized package-tree symlinks must reconcile");

assert(ledger.schemaVersion === 1, "ledger schemaVersion must be 1");
assert(ledger.ledgerKind === "portfolio-seed", "the committed seed must say it is not an exhaustive census");
assert(ledger.edgePolicy === "advisory-portfolio-seed", "portfolio edges must not be executable scheduling blockers");
assert(ledger.target.sageCommit === baseline.sage.sourceCommit, "ledger and baseline Sage commits differ");
assert(ledger.target.sagejsCommit === baseline.sagejs.sourceCommit, "ledger and baseline Sage.js commits differ");
unique(ledger.records.map(({ id }) => id), "record IDs");
const recordIds = new Set(ledger.records.map(({ id }) => id));
const providerIds = new Set(providers.decisions.map(({ id }) => id));
unique([...providerIds], "provider IDs");
unique(providers.forbiddenRuntimeProviders, "forbidden runtime providers");
const forbiddenRuntimeProviderIds = new Set(providers.forbiddenRuntimeProviders);
keysExact(
  Object.fromEntries([...forbiddenRuntimeProviderIds].map((id) => [id, true])),
  ["pari", "singular", "gap", "maxima"],
  "forbidden runtime providers",
);
for (const id of forbiddenRuntimeProviderIds) {
  const decision = providers.decisions.find((provider) => provider.id === id);
  assert(decision !== undefined, `missing forbidden-provider record ${id}`);
  assert(decision.runtimePolicy === "forbidden", `${id}: runtimePolicy must remain forbidden`);
  assert(decision.decision === "offline-oracle-and-source-only", `${id}: decision must remain oracle/source only`);
  for (const use of ["runtime-dependency", "distribution-dependency", "fallback", "optional-provider", "required-test-dependency"]) {
    assert(decision.forbiddenUses.includes(use), `${id}: missing forbidden use ${use}`);
  }
}
for (const decision of providers.decisions) {
  if (decision.category === "historical-sage-backend-and-oracle") {
    assert(forbiddenRuntimeProviderIds.has(decision.id), `${decision.id}: historical CAS must be runtime-forbidden`);
  }
}
unique(providers.dependencyEdges.map(({ from, to }) => `${from}|${to}`), "provider dependency edges");
for (const edge of providers.dependencyEdges) {
  assert(providerIds.has(edge.from), `unknown provider dependency source ${edge.from}`);
  assert(providerIds.has(edge.to), `unknown provider dependency target ${edge.to}`);
  assert(edge.from !== edge.to, `self provider dependency ${edge.from}`);
}
assert(taxonomy.schemaVersion === 1, "taxonomy schemaVersion must be 1");
assert(taxonomy.sageCommit === baseline.sage.sourceCommit, "taxonomy and baseline Sage commits differ");
assert(taxonomy.areas.length === baseline.sage.census.referenceAreas, "taxonomy must cover every reference area");
unique(taxonomy.areas.map(({ id }) => id), "reference area IDs");
const taxonomyIds = new Set(taxonomy.areas.map(({ id }) => id));
for (const area of taxonomy.areas) assert(recordIds.has(area.portfolio), `taxonomy area ${area.id} has unknown portfolio ${area.portfolio}`);
for (const area of taxonomy.areas) {
  const owner = ledger.records.find(({ id }) => id === area.portfolio);
  assert(owner.sageReferenceAreas.includes(area.id), `taxonomy owner ${area.portfolio} does not cite primary area ${area.id}`);
}

const states = new Set(["absent", "stub", "partial", "implemented"]);
const grades = new Set(["E0", "E1", "E2", "E3", "E4"]);
const readiness = new Set(["unknown", "missing", "partial", "ready"]);
const readinessKeys = ["correctness", "oracles", "performance", "portability", "serialization", "documentation", "provenance"];
const scoreKeys = ["userValue", "fanout", "oracleQuality", "effort", "nativeRisk", "licenseRisk", "distributionCost", "parallelizability", "uncertainty"];

for (const record of ledger.records) {
  assert(/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(record.id), `invalid record ID ${record.id}`);
  assert(states.has(record.current.state), `${record.id}: invalid state`);
  assert(grades.has(record.current.bestObservedEvidenceGrade), `${record.id}: invalid evidence grade`);
  assert(record.current.evidence.length > 0, `${record.id}: missing evidence reference`);
  for (const evidence of record.current.evidence) {
    if (typeof evidence !== "string") continue;
    if (/^https:\/\//.test(evidence)) continue;
    const localPath = evidence.split("#", 1)[0];
    assert(existsSync(resolve(repositoryRoot, localPath)), `${record.id}: local evidence does not exist: ${localPath}`);
  }
  for (const area of record.sageReferenceAreas) assert(taxonomyIds.has(area), `${record.id}: unknown Sage reference area ${area}`);
  keysExact(record.readiness, readinessKeys, `${record.id} readiness`);
  for (const [key, value] of Object.entries(record.readiness)) assert(readiness.has(value), `${record.id}: invalid readiness ${key}`);
  keysExact(record.priority.score, scoreKeys, `${record.id} score`);
  for (const [key, value] of Object.entries(record.priority.score)) assert(Number.isInteger(value) && value >= 0 && value <= 5, `${record.id}: invalid score ${key}`);
  for (const provider of record.implementation.providerDecisions) {
    assert(providerIds.has(provider), `${record.id}: unknown provider ${provider}`);
    assert(!forbiddenRuntimeProviderIds.has(provider), `${record.id}: forbidden runtime provider ${provider}`);
    const decision = providers.decisions.find(({ id }) => id === provider);
    assert(decision.runtimePolicy !== "blocked", `${record.id}: blocked provider ${provider}`);
  }
  for (const oracle of record.implementation.historicalOracleDecisions ?? []) {
    assert(providerIds.has(oracle), `${record.id}: unknown historical oracle ${oracle}`);
    assert(forbiddenRuntimeProviderIds.has(oracle), `${record.id}: historical oracle ${oracle} is not runtime-forbidden`);
  }
  if (record.current.state === "absent") assert(record.current.bestObservedEvidenceGrade === "E0", `${record.id}: absent portfolios must be E0 in the seed`);
  if (record.current.bestObservedEvidenceGrade === "E0") assert(record.current.state === "absent", `${record.id}: E0 must be absent in the seed`);
}

const edgeTypes = new Set(["semantic_requires", "representation_requires", "algorithm_requires", "accelerates_with", "oracle_uses", "distribution_requires"]);
unique(ledger.edges.map(({ from, to, type }) => `${from}|${to}|${type}`), "dependency edges");
for (const edge of ledger.edges) {
  assert(recordIds.has(edge.from), `unknown edge source ${edge.from}`);
  assert(recordIds.has(edge.to), `unknown edge target ${edge.to}`);
  assert(edge.from !== edge.to, `self edge ${edge.from}`);
  assert(edgeTypes.has(edge.type), `invalid edge type ${edge.type}`);
}

for (const provider of providers.decisions) {
  for (const key of ["id", "name", "category", "decision", "priority", "route", "publicBoundary", "windows", "portable", "license", "sources"]) {
    assert(provider[key] !== undefined, `${provider.id ?? "provider"}: missing ${key}`);
  }
  assert(Array.isArray(provider.sources) && provider.sources.length > 0, `${provider.id}: missing primary sources`);
  for (const source of provider.sources) assert(/^https:\/\//.test(source), `${provider.id}: source must be HTTPS`);
}

for (const asset of ["index.html", "viewer.css", "viewer.js", "generate-m1.mjs", "extract-m1-exports.py", "extract-m1-packages.mjs", "extract-m1-sagejs.mjs"]) {
  assert(existsSync(resolve(root, asset)), `missing human viewer asset ${asset}`);
}

process.stdout.write(
  `Sage compatibility survey: ${taxonomy.areas.length} reference areas, ${ledger.records.length} seed portfolios, ` +
  `${ledger.edges.length} typed edges, ${providers.decisions.length} provider decisions; baseline checks passed.\n`,
);

#!/usr/bin/env node

import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, lstatSync, readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, extname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const expectedSageCommit = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const generatorVersion = 1;

function fail(message) {
  throw new Error(message);
}

function posix(path) {
  return path.split(sep).join("/");
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function git(cwd, args) {
  return execFileSync("git", ["-C", cwd, ...args], { encoding: "utf8" }).trim();
}

function parseArguments(argv) {
  const options = { check: false, output: resolve(here, "generated/sage-10.9") };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--check") options.check = true;
    else if (argument === "--sage-source") options.sageSource = resolve(argv[++index] ?? "");
    else if (argument === "--output") options.output = resolve(argv[++index] ?? "");
    else fail(`unknown argument: ${argument}`);
  }
  if (!options.sageSource) fail("usage: node generate-m1.mjs --sage-source /path/to/sage-10.9 [--check]");
  return options;
}

function trackedFiles(source, prefix) {
  const output = git(source, ["ls-tree", "-r", "--name-only", "HEAD", "--", prefix]);
  return output ? output.split("\n").sort() : [];
}

function jsonLine(value) {
  return `${JSON.stringify(value)}\n`;
}

function jsonLines(values) {
  return values.map(jsonLine).join("");
}

function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function classifySource(path) {
  const extension = extname(path).slice(1).toLowerCase() || "[no-extension]";
  const basename = path.slice(path.lastIndexOf("/") + 1);
  if (["gp", "gap", "g"].includes(extension)) return "vendored-provider";
  if (path.includes("/ext_data/") || ["json", "csv", "tsv", "db", "sqlite", "txt", "dat", "sobj"].includes(extension)) {
    return "data";
  }
  if (["pyi", "pxd", "h", "hpp"].includes(extension)) return "declaration";
  if (["py", "pyx", "pxi", "c", "cc", "cpp", "f", "f90", "rs"].includes(extension)) return "implementation";
  if (basename === "meson.build" || basename === "Makefile" || ["m4", "in"].includes(extension)) return "build-only";
  if (path.includes("/generated/") || basename.includes("generated")) return "generated-code";
  return "unresolved";
}

function moduleName(path) {
  const match = path.match(/^src\/(sage\/.*)\.(?:py|pyx|pyi|pxd|pxi)$/);
  if (!match) return null;
  return match[1].replaceAll("/", ".").replace(/\.__init__$/, "");
}

function sourceInventory(sageSource) {
  return trackedFiles(sageSource, "src/sage").map((path) => {
    const absolute = join(sageSource, path);
    const stat = lstatSync(absolute);
    const content = readFileSync(absolute);
    return {
      path,
      extension: extname(path).slice(1).toLowerCase() || "[no-extension]",
      classification: stat.isSymbolicLink() ? "symlink" : classifySource(path),
      module: moduleName(path),
      bytes: stat.size,
      sha256: sha256(content),
    };
  });
}

function referenceInventory(sageSource, taxonomy) {
  const referenceFiles = trackedFiles(sageSource, "src/doc/en/reference").filter((path) => path.endsWith(".rst"));
  const areaPaths = referenceFiles.filter((path) => /^src\/doc\/en\/reference\/[^/]+\/index\.rst$/.test(path));
  const areaById = new Map(taxonomy.areas.map((area) => [area.id, area.portfolio]));
  const moduleSources = new Map();

  for (const path of referenceFiles) {
    const lines = readFileSync(join(sageSource, path), "utf8").split(/\r?\n/);
    for (let index = 0; index < lines.length; index += 1) {
      const line = lines[index];
      const target = line.match(/^\s+(sage[/\.][A-Za-z0-9_/.]+)/)?.[1]
        ?? line.match(/^\.\. automodule::\s+(sage\.[A-Za-z0-9_.]+)/)?.[1];
      if (!target) continue;
      const name = target.replaceAll("/", ".");
      const locations = moduleSources.get(name) ?? [];
      locations.push({ path, line: index + 1 });
      moduleSources.set(name, locations);
    }
  }

  const modules = [...moduleSources]
    .sort(([left], [right]) => compareText(left, right))
    .map(([module, documentationLocations]) => ({ module, documentationLocations }));
  const moduleCountByArea = new Map();
  for (const { documentationLocations } of modules) {
    const areas = new Set(documentationLocations.map(({ path }) => path.split("/")[4]));
    for (const area of areas) moduleCountByArea.set(area, (moduleCountByArea.get(area) ?? 0) + 1);
  }
  const areas = areaPaths.map((indexPath) => {
    const id = indexPath.split("/")[4];
    return { id, portfolio: areaById.get(id) ?? null, indexPath, documentedModuleCount: moduleCountByArea.get(id) ?? 0 };
  });
  return { areas, modules };
}

function symbolKind(line) {
  let match = line.match(/^(?:async\s+)?def\s+([A-Za-z][A-Za-z0-9_]*)\s*\(/);
  if (match) return { name: match[1], kind: "function" };
  match = line.match(/^class\s+([A-Za-z][A-Za-z0-9_]*)\b/);
  if (match) return { name: match[1], kind: "class" };
  match = line.match(/^(?:cpdef|cdef)\s+(?:public\s+|api\s+)?(?:[^\s(]+\s+)+([A-Za-z][A-Za-z0-9_]*)\s*\(/);
  if (match) return { name: match[1], kind: "cython-function" };
  return null;
}

function symbolCandidates(sageSource, sourceFiles) {
  const candidates = [];
  for (const source of sourceFiles) {
    if (!["py", "pyx", "pyi", "pxd", "pxi"].includes(source.extension)) continue;
    const symbols = [];
    const lines = readFileSync(join(sageSource, source.path), "utf8").split(/\r?\n/);
    for (let index = 0; index < lines.length; index += 1) {
      if (/^\s/.test(lines[index])) continue;
      const symbol = symbolKind(lines[index]);
      if (symbol && !symbol.name.startsWith("_")) symbols.push({ ...symbol, line: index + 1 });
    }
    if (symbols.length) {
      candidates.push({ path: source.path, module: source.module, sourceSha256: source.sha256, parser: "top-level-lexical-v1", symbols });
    }
  }
  return candidates;
}

function packageInventory(sageSource) {
  const output = execFileSync(
    "node",
    [join(here, "extract-m1-packages.mjs"), "--sage-source", sageSource],
    { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
  );
  return JSON.parse(output);
}

function exportInventory(sageSource) {
  const output = execFileSync(
    "python3",
    [join(here, "extract-m1-exports.py"), "--sage-source", sageSource],
    { encoding: "utf8", maxBuffer: 64 * 1024 * 1024 },
  );
  return JSON.parse(output);
}

function countsBy(values, field) {
  const counts = {};
  for (const value of values) counts[value[field]] = (counts[value[field]] ?? 0) + 1;
  return Object.fromEntries(Object.entries(counts).sort(([left], [right]) => compareText(left, right)));
}

function receipt(path, name) {
  const content = readFileSync(path);
  return { name, format: "json", rows: 1, bytes: content.byteLength, sha256: sha256(content) };
}

function plainArtifact(path, name) {
  const content = readFileSync(path);
  const text = content.toString("utf8");
  const format = name.endsWith(".jsonl") ? "jsonl" : name.endsWith(".json") ? "json" : "markdown";
  return {
    name,
    format,
    rows: format === "json" ? 1 : text ? text.trimEnd().split("\n").length : 0,
    bytes: content.byteLength,
    sha256: sha256(content),
  };
}

function rootedArtifact(directory, artifact) {
  const name = posix(join(directory, artifact.name));
  if (artifact.compressedBytes !== undefined) {
    return {
      ...artifact,
      name,
      format: "jsonl-gzip",
      bytes: artifact.compressedBytes,
      sha256: artifact.compressedSha256,
    };
  }
  return {
    ...artifact,
    name,
    format: artifact.name.endsWith(".jsonl") ? "jsonl" : artifact.name.endsWith(".json") ? "json" : "markdown",
    rows: artifact.rows ?? (artifact.name.endsWith(".json") ? 1 : undefined),
  };
}

function loadManifestArtifactSet(directory, manifestName, label) {
  const manifestPath = join(directory, manifestName);
  if (!existsSync(manifestPath)) fail(`missing ${label} manifest ${manifestPath}`);
  const manifestContent = readFileSync(manifestPath);
  const manifest = JSON.parse(manifestContent);
  for (const artifact of manifest.artifacts ?? []) {
    const content = readFileSync(join(directory, artifact.name));
    const expectedBytes = artifact.compressedBytes ?? artifact.bytes;
    const expectedSha256 = artifact.compressedSha256 ?? artifact.sha256;
    if (content.byteLength !== expectedBytes || sha256(content) !== expectedSha256) {
      fail(`${label} artifact drift: ${artifact.name}`);
    }
  }
  return {
    manifest,
    receipt: { name: manifestName, format: "json", rows: 1, bytes: manifestContent.byteLength, sha256: sha256(manifestContent) },
  };
}

function toolingContract(id, path, version = 1) {
  return { id, version, sha256: sha256(readFileSync(join(here, path))) };
}

function buildArtifacts(sageSource) {
  const taxonomy = JSON.parse(readFileSync(join(here, "taxonomy.json"), "utf8"));
  const sourceFiles = sourceInventory(sageSource);
  const reference = referenceInventory(sageSource, taxonomy);
  const symbols = symbolCandidates(sageSource, sourceFiles);
  const packageSurvey = packageInventory(sageSource);
  const packages = packageSurvey.packages;
  const exports = exportInventory(sageSource);
  const exportRuntimeReceiptPath = join(here, "generated/sage-10.9/public-export-runtime-validation.json");
  if (!existsSync(exportRuntimeReceiptPath)) fail(`missing runtime export receipt ${exportRuntimeReceiptPath}`);
  const exportRuntimeReceipt = readFileSync(exportRuntimeReceiptPath, "utf8");
  const exportRuntime = JSON.parse(exportRuntimeReceipt);
  if (exportRuntime.runtime?.sageCommit !== expectedSageCommit || exportRuntime.runtime?.nameMismatches !== 0) {
    fail("runtime export receipt does not validate the pinned Sage commit exactly");
  }
  const nativeDoctestDirectory = join(here, "generated/sage-10.9/native-doctests");
  const nativeDoctestSummaryPath = join(nativeDoctestDirectory, "native-doctest-summary.json");
  if (!existsSync(nativeDoctestSummaryPath)) fail(`missing native doctest summary ${nativeDoctestSummaryPath}`);
  const nativeDoctestSummaryContent = readFileSync(nativeDoctestSummaryPath, "utf8");
  const nativeDoctestSummary = JSON.parse(nativeDoctestSummaryContent);
  if (nativeDoctestSummary.sageCommit !== expectedSageCommit || nativeDoctestSummary.counts?.failures !== 0) {
    fail("native doctest summary does not validate the pinned Sage commit without failures");
  }
  for (const artifact of nativeDoctestSummary.artifacts) {
    const content = readFileSync(join(nativeDoctestDirectory, artifact.name));
    if (content.byteLength !== artifact.compressedBytes || sha256(content) !== artifact.compressedSha256) {
      fail(`native doctest compressed artifact drift: ${artifact.name}`);
    }
  }
  const snapshotDirectory = join(here, "generated/sage-10.9");
  const sphinxSet = loadManifestArtifactSet(join(snapshotDirectory, "sphinx"), "sphinx-manifest.json", "Sphinx");
  const clusterSet = loadManifestArtifactSet(join(snapshotDirectory, "clusters"), "manifest.json", "cluster");
  const backendSet = loadManifestArtifactSet(join(snapshotDirectory, "backend-attribution"), "manifest.json", "backend attribution");
  const publicSymbolSet = loadManifestArtifactSet(
    join(snapshotDirectory, "public-symbol-accounting"),
    "manifest.json",
    "public-symbol accounting",
  );
  const publicSymbolGapReviewSet = loadManifestArtifactSet(
    join(snapshotDirectory, "public-symbol-accounting/gap-review"),
    "manifest.json",
    "public-symbol gap review",
  );
  const reviewedCapabilitySet = loadManifestArtifactSet(
    join(snapshotDirectory, "public-symbol-accounting/reviewed-capability-accounting"),
    "manifest.json",
    "reviewed capability accounting",
  );
  const packageAuditCompositeSet = loadManifestArtifactSet(
    join(snapshotDirectory, "package-audit-composite"),
    "manifest.json",
    "package audit composite",
  );
  const independentAuditFrameSet = loadManifestArtifactSet(
    join(snapshotDirectory, "audit-frames"),
    "manifest.json",
    "independent audit frames",
  );
  const packageDecisionSummaryPath = join(snapshotDirectory, "package-decisions.summary.json");
  const packageDecisionSummaryContent = readFileSync(packageDecisionSummaryPath);
  const packageDecisionSummary = JSON.parse(packageDecisionSummaryContent);
  const packageDecisionArtifacts = [
    plainArtifact(join(snapshotDirectory, "package-decisions.seed.jsonl"), "package-decisions.seed.jsonl"),
    plainArtifact(join(snapshotDirectory, "package-decisions.summary.md"), "package-decisions.summary.md"),
  ];
  const sagejsDirectory = join(here, "generated/sagejs-950f0134");
  const sagejsSet = loadManifestArtifactSet(sagejsDirectory, "manifest.json", "Sage.js mapper");

  if (sphinxSet.manifest.sageCommit !== expectedSageCommit || sphinxSet.manifest.completeModuleFrame !== true) {
    fail("Sphinx artifact set does not cover the pinned Sage module frame");
  }
  if (clusterSet.manifest.target?.sageCommit !== expectedSageCommit || clusterSet.manifest.gates?.m1ClusterGatePassed !== true) {
    fail("cluster artifact set does not pass the pinned M1 cluster gate");
  }
  if (backendSet.manifest.target?.sageCommit !== expectedSageCommit
      || !Object.values(backendSet.manifest.policyGates ?? {}).every(Boolean)) {
    fail("backend-attribution artifact set does not pass its pinned policy gates");
  }
  if (publicSymbolSet.manifest.sageCommit !== expectedSageCommit
      || publicSymbolSet.manifest.gates?.exactAccountingFrame !== true
      || publicSymbolSet.manifest.gates?.pinnedPublicSymbolAuthority !== false
      || publicSymbolSet.manifest.counts?.normalizedPublicSurfaceFacts !== 64799
      || publicSymbolSet.manifest.counts?.typedGapFacts !== 15940
      || publicSymbolSet.manifest.counts?.semanticGapGroups !== 15548
      || publicSymbolSet.manifest.counts?.repeatedSemanticGapObservations !== 392) {
    fail("public-symbol accounting does not provide the exact, honestly scoped public surface");
  }
  for (const [gate, value] of Object.entries(publicSymbolSet.manifest.gates)) {
    if (gate === "pinnedPublicSymbolAuthority" ? value !== false : value !== true) {
      fail(`public-symbol accounting gate failed: ${gate}`);
    }
  }
  if (publicSymbolGapReviewSet.manifest.sageCommit !== expectedSageCommit
      || publicSymbolGapReviewSet.manifest.inputs?.publicSymbolAccountingManifest?.sha256 !== publicSymbolSet.receipt.sha256
      || publicSymbolGapReviewSet.manifest.gates?.allGapFactsReviewedExactlyOnce !== true
      || publicSymbolGapReviewSet.manifest.gates?.allGapFactsRemainUnresolved !== true
      || publicSymbolGapReviewSet.manifest.gates?.allReasonCodesPreserved !== true
      || publicSymbolGapReviewSet.manifest.gates?.noGapHasPrimaryCluster !== true
      || publicSymbolGapReviewSet.manifest.gates?.noPublicSymbolPromotion !== true
      || publicSymbolGapReviewSet.manifest.gates?.pinnedPublicSymbolAuthority !== false) {
    fail("public-symbol gap review does not bind and review the accounting gaps exactly");
  }
  for (const [gate, value] of Object.entries(publicSymbolGapReviewSet.manifest.gates)) {
    if (gate === "pinnedPublicSymbolAuthority" ? value !== false : value !== true) {
      fail(`public-symbol gap review gate failed: ${gate}`);
    }
  }
  if (reviewedCapabilitySet.manifest.sageCommit !== expectedSageCommit
      || reviewedCapabilitySet.manifest.semanticGapIdentity?.version !== "m1-semantic-gap-subject-v1"
      || reviewedCapabilitySet.manifest.counts?.normalizedCapabilityAssignments !== 508625
      || reviewedCapabilitySet.manifest.counts?.assigned !== 488619
      || reviewedCapabilitySet.manifest.counts?.unresolved !== 20006
      || reviewedCapabilitySet.manifest.counts?.unreviewed !== 0
      || reviewedCapabilitySet.manifest.counts?.orphan !== 0
      || reviewedCapabilitySet.manifest.counts?.semanticGapGroups !== 15548
      || reviewedCapabilitySet.manifest.counts?.repeatedSemanticGapObservations !== 392) {
    fail("reviewed capability accounting does not cover the exact composite assignment universe");
  }
  for (const [gate, value] of Object.entries(reviewedCapabilitySet.manifest.gates)) {
    if (gate === "pinnedPublicSymbolAuthority" ? value !== false : value !== true) {
      fail(`reviewed capability accounting gate failed: ${gate}`);
    }
  }
  const reviewedCapabilityInputs = new Map(
    reviewedCapabilitySet.manifest.inputs.map((input) => [input.path, input]),
  );
  for (const [path, expected] of [
    ["docs/sage-compatibility/generated/sage-10.9/clusters/manifest.json", clusterSet.receipt],
    ["docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting/manifest.json", publicSymbolSet.receipt],
    ["docs/sage-compatibility/generated/sage-10.9/public-symbol-accounting/gap-review/manifest.json", publicSymbolGapReviewSet.receipt],
  ]) {
    const input = reviewedCapabilityInputs.get(path);
    if (input?.bytes !== expected.bytes || input?.sha256 !== expected.sha256) {
      fail(`reviewed capability accounting input DAG drift: ${path}`);
    }
  }
  if (reviewedCapabilitySet.manifest.generator?.sha256
      !== sha256(readFileSync(join(here, "generate-m1-reviewed-capability-accounting.py")))) {
    fail("reviewed capability accounting generator receipt drift");
  }
  if (packageAuditCompositeSet.manifest.target?.sageCommit !== expectedSageCommit
      || packageAuditCompositeSet.manifest.counts?.packages !== 437
      || !Object.values(packageAuditCompositeSet.manifest.gates ?? {}).every((value) => value === true)) {
    fail("package audit composite does not exactly join all package evidence and decisions");
  }
  if (independentAuditFrameSet.manifest.target?.sageCommit !== expectedSageCommit
      || independentAuditFrameSet.manifest.generatorVersion !== 1
      || independentAuditFrameSet.manifest.artifacts?.length !== 196
      || independentAuditFrameSet.manifest.artifacts.reduce((sum, artifact) => sum + artifact.rows, 0) !== 1571430
      || independentAuditFrameSet.manifest.counts?.publicSurfaceTotal !== 64799
      || independentAuditFrameSet.manifest.counts?.publicSurfaceSemanticGapGroups !== 15548
      || independentAuditFrameSet.manifest.counts?.doctestPromptTotal !== 455291
      || independentAuditFrameSet.manifest.counts?.clusterAssignmentsTotal !== 508625
      || independentAuditFrameSet.manifest.counts?.clusterAssignmentsPrimary !== 488619
      || independentAuditFrameSet.manifest.counts?.clusterAssignmentsUnresolved !== 20006
      || independentAuditFrameSet.manifest.counts?.clusterAssignmentsUnreviewed !== 0
      || independentAuditFrameSet.manifest.counts?.clusterAssignmentOrphans !== 0
      || independentAuditFrameSet.manifest.counts?.namespaceExportsExcludedFromSemanticClustering !== 5002
      || independentAuditFrameSet.manifest.counts?.["packages-git"] !== 437) {
    fail("independent audit frames do not reconcile the exact M1 populations");
  }
  for (const [gate, value] of Object.entries(independentAuditFrameSet.manifest.gates)) {
    if (gate === "pinnedPublicSymbolAuthority" ? value !== false : value !== true) {
      fail(`independent audit frame gate failed: ${gate}`);
    }
  }
  if (independentAuditFrameSet.manifest.generator?.sha256
      !== sha256(readFileSync(join(here, "m1-audit/independent-frames/generate.py")))) {
    fail("independent audit frame generator receipt drift");
  }
  const independentRootArtifactNames = [
    "documented-modules.jsonl",
    "package-manifests.jsonl",
    "public-export-candidates.jsonl",
    "public-export-runtime-validation.json",
    "public-symbol-candidates.jsonl",
    "reference-areas.jsonl",
    "source-files.jsonl",
  ];
  if (JSON.stringify(Object.keys(independentAuditFrameSet.manifest.inputs?.rootArtifacts ?? {}).sort())
      !== JSON.stringify(independentRootArtifactNames)) {
    fail("independent audit frames must bind exactly the seven nonrecursive root artifact inputs");
  }
  for (const name of independentRootArtifactNames) {
    const input = independentAuditFrameSet.manifest.inputs.rootArtifacts[name];
    const expected = plainArtifact(join(snapshotDirectory, name), name);
    if (input.bytes !== expected.bytes || input.sha256 !== expected.sha256 || input.rows !== expected.rows) {
      fail(`independent audit root-artifact input drift: ${name}`);
    }
  }
  for (const [inputName, expected] of [
    ["clusterManifest", clusterSet.receipt],
    ["gapReviewManifest", publicSymbolGapReviewSet.receipt],
    ["nativeDoctestManifest", receipt(nativeDoctestSummaryPath, "native-doctest-summary.json")],
    ["sphinxManifest", sphinxSet.receipt],
  ]) {
    const input = independentAuditFrameSet.manifest.inputs[inputName];
    if (input?.bytes !== expected.bytes || input?.sha256 !== expected.sha256) {
      fail(`independent audit nested-manifest input drift: ${inputName}`);
    }
  }
  const reviewedGapArtifact = publicSymbolGapReviewSet.manifest.artifacts.find(
    ({ name }) => name === "reviewed-gap-assignments.jsonl.gz",
  );
  const independentGapInput = independentAuditFrameSet.manifest.inputs.gapReviewAssignments;
  if (independentGapInput?.bytes !== reviewedGapArtifact?.compressedBytes
      || independentGapInput?.sha256 !== reviewedGapArtifact?.compressedSha256
      || independentGapInput?.rows !== reviewedGapArtifact?.rows) {
    fail("independent audit reviewed-gap input drift");
  }
  const independentTaxonomyInput = independentAuditFrameSet.manifest.inputs.taxonomy;
  const taxonomyContent = readFileSync(join(here, "taxonomy.json"));
  if (independentTaxonomyInput?.bytes !== taxonomyContent.byteLength
      || independentTaxonomyInput?.sha256 !== sha256(taxonomyContent)) {
    fail("independent audit taxonomy input drift");
  }
  const independentInputsText = JSON.stringify(independentAuditFrameSet.manifest.inputs);
  if (independentInputsText.includes("generated/sage-10.9/manifest.json")
      || independentInputsText.includes("generated/sage-10.9/audit/")) {
    fail("independent frames must not recursively consume the sampled root manifest or final audit outputs");
  }
  const packageManifestInput = packageAuditCompositeSet.manifest.inputs?.packageManifests;
  const packageManifestReceipt = plainArtifact(
    join(snapshotDirectory, "package-manifests.jsonl"),
    "package-manifests.jsonl",
  );
  const packageDecisionInput = packageAuditCompositeSet.manifest.inputs?.packageDecisions;
  if (packageManifestInput?.bytes !== packageManifestReceipt.bytes
      || packageManifestInput?.sha256 !== packageManifestReceipt.sha256
      || packageManifestInput?.rows !== packageManifestReceipt.rows
      || packageDecisionInput?.bytes !== packageDecisionArtifacts[0].bytes
      || packageDecisionInput?.sha256 !== packageDecisionArtifacts[0].sha256
      || packageDecisionInput?.rows !== packageDecisionArtifacts[0].rows
      || packageAuditCompositeSet.manifest.inputs?.generator?.sha256
        !== sha256(readFileSync(join(here, "package-audit-composite/generate.mjs")))
      || packageAuditCompositeSet.manifest.inputs?.schema?.sha256
        !== sha256(readFileSync(join(here, "package-audit-composite/package-audit-record.schema.json")))) {
    fail("package audit composite input DAG does not bind the current evidence and tooling exactly");
  }
  if (packageDecisionSummary.output?.sha256 !== packageDecisionArtifacts[0].sha256
      || packageDecisionSummary.output?.records !== packageDecisionArtifacts[0].rows
      || packageDecisionSummary.acceptanceInvariants?.exactPackageCoverage !== true) {
    fail("package-decision artifact set does not exactly cover the generated package census");
  }
  if (sagejsSet.manifest.sagejs?.commit !== "950f0134dd51ca66776dc3d6290a5807cf3fd77f"
      || sagejsSet.manifest.sage?.commit !== expectedSageCommit) {
    fail("Sage.js mapper does not bind the frozen Sage.js and Sage commits");
  }

  if (reference.areas.length !== 78) fail(`expected 78 reference areas, found ${reference.areas.length}`);
  if (reference.modules.length !== 2361) fail(`expected 2361 documented modules, found ${reference.modules.length}`);
  if (sourceFiles.filter(({ extension }) => extension === "py" || extension === "pyx").length !== 2999) fail("unexpected .py/.pyx source count");
  if (packages.length !== 437) fail(`expected 437 package manifests, found ${packages.length}`);

  const artifacts = new Map([
    ["reference-areas.jsonl", jsonLines(reference.areas)],
    ["documented-modules.jsonl", jsonLines(reference.modules)],
    ["source-files.jsonl", jsonLines(sourceFiles)],
    ["public-symbol-candidates.jsonl", jsonLines(symbols)],
    ["package-manifests.jsonl", jsonLines(packages)],
    ["package-unassigned-tree-entries.jsonl", jsonLines(packageSurvey.unassignedTreeEntries)],
    ["public-export-candidates.jsonl", jsonLines(exports.records)],
    ["public-export-runtime-validation.json", exportRuntimeReceipt],
  ]);
  const inventory = [...artifacts].map(([name, content]) => ({
    name,
    format: name.endsWith(".jsonl") ? "jsonl" : "json",
    rows: name.endsWith(".json") ? 1 : content ? content.trimEnd().split("\n").length : 0,
    bytes: Buffer.byteLength(content),
    sha256: sha256(content),
  })).concat(
    nativeDoctestSummary.artifacts.map((artifact) => rootedArtifact("native-doctests", artifact)),
    [rootedArtifact("native-doctests", receipt(nativeDoctestSummaryPath, "native-doctest-summary.json"))],
    sphinxSet.manifest.artifacts.map((artifact) => rootedArtifact("sphinx", artifact)),
    [rootedArtifact("sphinx", sphinxSet.receipt)],
    clusterSet.manifest.artifacts.map((artifact) => rootedArtifact("clusters", artifact)),
    [rootedArtifact("clusters", clusterSet.receipt)],
    backendSet.manifest.artifacts.map((artifact) => rootedArtifact("backend-attribution", artifact)),
    [rootedArtifact("backend-attribution", backendSet.receipt)],
    publicSymbolSet.manifest.artifacts.map((artifact) => rootedArtifact("public-symbol-accounting", artifact)),
    [rootedArtifact("public-symbol-accounting", publicSymbolSet.receipt)],
    publicSymbolGapReviewSet.manifest.artifacts.map((artifact) => rootedArtifact("public-symbol-accounting/gap-review", artifact)),
    [rootedArtifact("public-symbol-accounting/gap-review", publicSymbolGapReviewSet.receipt)],
    reviewedCapabilitySet.manifest.artifacts.map((artifact) => rootedArtifact("public-symbol-accounting/reviewed-capability-accounting", artifact)),
    [rootedArtifact("public-symbol-accounting/reviewed-capability-accounting", reviewedCapabilitySet.receipt)],
    packageAuditCompositeSet.manifest.artifacts.map((artifact) => rootedArtifact("package-audit-composite", artifact)),
    [rootedArtifact("package-audit-composite", packageAuditCompositeSet.receipt)],
    independentAuditFrameSet.manifest.artifacts.map((artifact) => rootedArtifact("audit-frames", artifact)),
    [rootedArtifact("audit-frames", independentAuditFrameSet.receipt)],
    [rootedArtifact(".", packageDecisionArtifacts[0])],
    [rootedArtifact(".", receipt(packageDecisionSummaryPath, "package-decisions.summary.json"))],
  );
  const manifest = {
    schemaVersion: 1,
    generatorVersion,
    sageVersion: "10.9",
    sageCommit: expectedSageCommit,
    taxonomySha256: sha256(readFileSync(join(here, "taxonomy.json"))),
    toolingContracts: [
      toolingContract("m1-audit-tool", "m1-audit/audit-m1.mjs", 2),
      toolingContract("m1-backend-attribution-extractor", "backend-attribution/extract.py"),
      toolingContract("m1-cluster-generator", "cluster-m1.mjs"),
      toolingContract("m1-export-extractor", "extract-m1-exports.py"),
      toolingContract("m1-independent-frame-generator", "m1-audit/independent-frames/generate.py"),
      toolingContract("m1-native-doctest-extractor", "extract-m1-doctests.py"),
      toolingContract("m1-package-decision-generator", "generate-m1-package-decisions.mjs"),
      toolingContract("m1-package-extractor", "extract-m1-packages.mjs"),
      toolingContract("m1-package-audit-composite-generator", "package-audit-composite/generate.mjs"),
      toolingContract("m1-package-audit-composite-schema", "package-audit-composite/package-audit-record.schema.json"),
      toolingContract("m1-public-symbol-accounting-generator", "generate-m1-public-symbol-accounting.py"),
      toolingContract("m1-public-symbol-gap-review", "public-symbol-gap-review/review.py"),
      toolingContract("m1-reviewed-capability-accounting-generator", "generate-m1-reviewed-capability-accounting.py"),
      toolingContract("m1-root-generator", "generate-m1.mjs"),
      toolingContract("m1-sagejs-mapper", "extract-m1-sagejs.mjs"),
      toolingContract("m1-sphinx-extractor", "extract-m1-sphinx.py"),
    ],
    artifacts: inventory,
    counts: {
      referenceAreas: reference.areas.length,
      documentedModules: reference.modules.length,
      trackedSourceFiles: sourceFiles.length,
      sourceExtensions: countsBy(sourceFiles, "extension"),
      sourceClassifications: countsBy(sourceFiles, "classification"),
      filesWithPublicSymbolCandidates: symbols.length,
      publicSymbolCandidates: symbols.reduce((sum, value) => sum + value.symbols.length, 0),
      packageManifests: packages.length,
      packageTypes: countsBy(packages.map(({ declared }) => ({ type: declared.type })), "type"),
      mathematicalPackagesByType: countsBy(
        packages.filter(({ declared }) => declared.markers.math).map(({ declared }) => ({ type: declared.type })),
        "type",
      ),
      packageEvidence: packageSurvey.counts,
      publicExportGraph: exports.summary,
      publicExportRuntimeValidation: exportRuntime.runtime,
      nativeDoctests: nativeDoctestSummary.counts,
      sphinx: sphinxSet.manifest.sphinx.summary,
      clusters: clusterSet.manifest.counts,
      backendAttribution: backendSet.manifest.counts,
      packageDecisions: packageDecisionSummary.counts,
      packageAuditComposite: packageAuditCompositeSet.manifest.counts,
      independentAuditFrames: independentAuditFrameSet.manifest.counts,
      publicSymbolAccounting: publicSymbolSet.manifest.counts,
      publicSymbolGapReview: publicSymbolGapReviewSet.manifest.counts,
      reviewedCapabilityAccounting: reviewedCapabilitySet.manifest.counts,
      semanticClusterUniverse: {
        occurrences: reviewedCapabilitySet.manifest.counts.normalizedCapabilityAssignments,
        primaryClusterAssignments: reviewedCapabilitySet.manifest.counts.assigned,
        unresolvedOccurrences: reviewedCapabilitySet.manifest.counts.unresolved,
        unreviewedOccurrences: reviewedCapabilitySet.manifest.counts.unreviewed,
        orphanOccurrences: reviewedCapabilitySet.manifest.counts.orphan,
        semanticGapGroups: reviewedCapabilitySet.manifest.counts.semanticGapGroups,
        repeatedSemanticGapObservations: reviewedCapabilitySet.manifest.counts.repeatedSemanticGapObservations,
        namespaceAliasFactsExcluded: reviewedCapabilitySet.manifest.counts.namespaceAliasExclusions,
      },
      sagejsMapper: sagejsSet.manifest.counts,
    },
    externalArtifactSets: {
      nativeDoctests: {
        directory: "native-doctests",
        receipt: receipt(nativeDoctestSummaryPath, "native-doctest-summary.json"),
        summary: receipt(nativeDoctestSummaryPath, "native-doctest-summary.json"),
        artifacts: nativeDoctestSummary.artifacts,
      },
      sphinx: {
        directory: "sphinx",
        receipt: sphinxSet.receipt,
        artifacts: sphinxSet.manifest.artifacts,
      },
      clusters: {
        directory: "clusters",
        receipt: clusterSet.receipt,
        artifacts: clusterSet.manifest.artifacts,
      },
      backendAttribution: {
        directory: "backend-attribution",
        receipt: backendSet.receipt,
        artifacts: backendSet.manifest.artifacts,
      },
      publicSymbolAccounting: {
        directory: "public-symbol-accounting",
        receipt: publicSymbolSet.receipt,
        artifacts: publicSymbolSet.manifest.artifacts,
      },
      publicSymbolGapReview: {
        directory: "public-symbol-accounting/gap-review",
        receipt: publicSymbolGapReviewSet.receipt,
        artifacts: publicSymbolGapReviewSet.manifest.artifacts,
      },
      reviewedCapabilityAccounting: {
        directory: "public-symbol-accounting/reviewed-capability-accounting",
        receipt: reviewedCapabilitySet.receipt,
        artifacts: reviewedCapabilitySet.manifest.artifacts,
      },
      packageAuditComposite: {
        directory: "package-audit-composite",
        receipt: packageAuditCompositeSet.receipt,
        artifacts: packageAuditCompositeSet.manifest.artifacts,
      },
      independentAuditFrames: {
        directory: "audit-frames",
        receipt: independentAuditFrameSet.receipt,
        artifacts: independentAuditFrameSet.manifest.artifacts,
      },
      packageDecisions: {
        directory: ".",
        receipt: {
          name: "package-decisions.summary.json",
          format: "json",
          rows: 1,
          bytes: packageDecisionSummaryContent.byteLength,
          sha256: sha256(packageDecisionSummaryContent),
        },
        artifacts: packageDecisionArtifacts,
      },
      sagejsMapper: {
        directory: "../sagejs-950f0134",
        receipt: sagejsSet.receipt,
        artifacts: sagejsSet.manifest.artifacts,
      },
    },
    authority: {
      authoritative: ["tracked source paths", "file hashes and sizes", "reference area paths", "documented module targets and locations", "package metadata file bytes", "exact 437-record package audit join preserving both complete raw inputs and unresolved fields", "prompt-line locations", "Linux Sage runtime public-export comparison receipt", "exact 64,799-fact normalized public surface with explicitly incomplete pinned-source authority", "reviewed capability dispositions over exactly 43,857 runtime-scoped Sphinx occurrences, 448,828 native doctest examples, and 15,940 unresolved public-symbol gaps", "independently reconstructed frames for all seven generated-population reconciliations without consuming the sampled root manifest", "reviewed hard dependency edges and SCC schedule", "static historical-backend lexical clues and replacement queue", "frozen Sage.js mapper receipt"],
      candidatesRequiringParserOrReview: ["public symbol visibility outside the recorded Sphinx runtime", "static all.py export candidates", "doctest example IDs and metadata", "source classification heuristics", "package roles licenses platforms and Sage.js routes", "dynamic backend reachability"],
      explicitlyPending: ["final independent statistical sample error estimate", "final cross-release drift descriptor"],
      deferredToM2: ["representative dynamic historical-backend traces"],
    },
    knownLimitations: [
      {
        scope: "sphinx-public-symbol-frame",
        authority: "authoritative only for the recorded Sage 10.9.post1 Sphinx runtime, not a complete pinned-source public API",
        failedWorkerModules: sphinxSet.manifest.sphinx.summary.failedWorkerModules,
        importFailureOccurrences: sphinxSet.manifest.sphinx.summary.importFailures,
        definitionSourcesCompared: sphinxSet.manifest.sphinx.summary.definitionSourcesCompared,
        definitionSourcesMatchingPinned: sphinxSet.manifest.sphinx.summary.definitionSourcesMatchingPinned,
        definitionSourceMismatches:
          sphinxSet.manifest.sphinx.summary.definitionSourcesCompared
          - sphinxSet.manifest.sphinx.summary.definitionSourcesMatchingPinned,
      },
      {
        scope: "backend-attribution",
        authority: "conservative static lexical evidence, not an executed or complete dynamic call graph",
      },
      {
        scope: "public-symbol-accounting",
        authority: "exact accounting of the recorded runtime, static-candidate gaps, and namespace aliases; not complete pinned-source public-symbol authority",
        gapOccurrences: publicSymbolSet.manifest.counts.typedGapFacts,
        semanticGapGroups: publicSymbolSet.manifest.counts.semanticGapGroups,
        repeatedSemanticGapObservations: publicSymbolSet.manifest.counts.repeatedSemanticGapObservations,
      },
      {
        scope: "package-decisions",
        authority: "complete package coverage with proposed or unresolved human-review fields preserved",
        packagesWithAnyUnresolved: packageDecisionSummary.counts.packagesWithAnyUnresolved,
      },
      {
        scope: "package-audit-composite",
        authority: "exact evidence join; source-form and platform-route classes do not establish platform support",
        recordsWithUnresolvedFields: packageAuditCompositeSet.manifest.counts.recordsWithUnresolvedFields,
      },
      {
        scope: "independent-audit-frames",
        authority: "independently reconstructed accounting frames; public symbols remain scoped to the recorded runtime plus explicit gaps",
        pinnedPublicSymbolAuthority: false,
      },
    ],
  };
  artifacts.set("manifest.json", `${JSON.stringify(manifest, null, 2)}\n`);
  return artifacts;
}

function main() {
  const options = parseArguments(process.argv.slice(2));
  if (!existsSync(join(options.sageSource, ".git"))) fail(`not a Git checkout: ${options.sageSource}`);
  const head = git(options.sageSource, ["rev-parse", "HEAD"]);
  if (head !== expectedSageCommit) fail(`Sage source must be exact ${expectedSageCommit}; found ${head}`);
  if (git(options.sageSource, ["status", "--porcelain"])) fail("Sage source checkout must be clean");
  const allowedRoot = resolve(here, "generated");
  if (options.output !== allowedRoot && !options.output.startsWith(`${allowedRoot}${sep}`)) fail("output must remain under docs/sage-compatibility/generated");

  const artifacts = buildArtifacts(options.sageSource);
  if (options.check) {
    for (const [name, content] of artifacts) {
      const path = join(options.output, name);
      if (!existsSync(path)) fail(`missing generated artifact ${path}`);
      const actual = readFileSync(path, "utf8");
      if (actual !== content) fail(`generated artifact drift: ${path}`);
    }
    process.stdout.write(`M1 inventory check passed: ${artifacts.size} deterministic artifacts at ${options.output}\n`);
    return;
  }
  mkdirSync(options.output, { recursive: true });
  for (const [name, content] of artifacts) writeFileSync(join(options.output, name), content, { encoding: "utf8", flag: "w" });
  process.stdout.write(`Wrote ${artifacts.size} deterministic M1 artifacts to ${options.output}\n`);
}

main();

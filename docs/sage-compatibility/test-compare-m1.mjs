#!/usr/bin/env node

import { createHash } from "node:crypto";
import { spawnSync } from "node:child_process";
import { gzipSync } from "node:zlib";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const comparator = join(here, "compare-m1.mjs");
const baselineCommit = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const candidateCommit = "1111111111111111111111111111111111111111";
const digestPattern = "^[0-9a-f]{64}$";

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical(value[key])]));
  return value;
}

function canonicalJson(value) {
  return JSON.stringify(canonical(value));
}

const stringSchema = { type: "string" };
const integerSchema = { type: "integer" };
const digestSchema = { type: "string", pattern: digestPattern };
const stringArraySchema = { type: "array", items: stringSchema };

function objectSchema(properties, required = Object.keys(properties)) {
  return { type: "object", properties, required, additionalProperties: false };
}

function rowContract({ name, family, schema, facts, format = "jsonl", setLikeFields = [] }) {
  return {
    name,
    family,
    format,
    toolingContractId: "synthetic-extractor",
    artifactMetadata: { rows: "/rows", bytes: "/bytes", sha256: "/sha256" },
    recordSchema: schema,
    setLikeFields,
    facts,
  };
}

function rowFact(factType, prefix, field, options = {}) {
  return {
    factType,
    source: "row",
    identity: { prefix, fields: [{ scope: "record", pointer: field }] },
    payload: "row",
    ...(options.moveFingerprint ? { moveFingerprint: options.moveFingerprint } : {}),
    ...(options.setLikeFields ? { setLikeFields: options.setLikeFields } : {}),
    ...(options.omitFields ? { omitFields: options.omitFields } : {}),
    ...(options.changeClasses ? { changeClasses: options.changeClasses } : {}),
  };
}

function artifactContracts(toolHash = "a".repeat(64), scope = "final-m1") {
  const bindingSchema = objectSchema({
    name: stringSchema,
    origin: objectSchema({ sourceModule: stringSchema, sourceName: stringSchema }),
    starImportPath: { type: "array", items: objectSchema({ sourceModule: stringSchema }) },
  });
  const artifacts = [
    rowContract({
      name: "areas.jsonl", family: "core-reference",
      schema: objectSchema({ id: stringSchema, value: integerSchema }),
      facts: [rowFact("reference-area", "area", "/id")],
    }),
    rowContract({
      name: "files.jsonl", family: "core-source",
      schema: objectSchema({ path: stringSchema, sha256: digestSchema, classification: stringSchema }),
      facts: [rowFact("source-file", "file", "/path", { moveFingerprint: [{ scope: "row", pointer: "/sha256" }] })],
    }),
    rowContract({
      name: "empty.jsonl", family: "core-source",
      schema: objectSchema({ id: stringSchema }),
      facts: [rowFact("empty-stream-record", "empty-stream", "/id")],
    }),
    rowContract({
      name: "omit.jsonl", family: "core-source",
      schema: objectSchema({ id: stringSchema, ordinal: integerSchema }),
      facts: [
        rowFact("stable-record", "stable-record", "/id", { omitFields: ["/ordinal"] }),
        rowFact("raw-record", "raw-record", "/id"),
      ],
    }),
    rowContract({
      name: "packages.jsonl", family: "package",
      schema: objectSchema({ name: stringSchema, dependencyDeclarations: stringArraySchema }),
      facts: [rowFact("package", "package", "/name")],
    }),
    rowContract({
      name: "exports.jsonl", family: "export",
      schema: objectSchema({ module: stringSchema, sha256: digestSchema, resolvedPublicBindings: { type: "array", items: bindingSchema }, resolvedStarImports: stringArraySchema }),
      facts: [
        rowFact("all-module-export", "all-module", "/module"),
        {
          factType: "sage-all-export",
          source: { arrayPointer: "/resolvedPublicBindings" },
          where: { pointer: "/module", equals: "sage.all" },
          identity: { prefix: "sage-all-export", fields: [{ scope: "record", pointer: "/name" }] },
          payload: "record",
          changeClasses: [
            { pointerPattern: "^/origin(?:/|$)", class: "provenance" },
            { pointerPattern: "^/starImportPath(?:/|$)", class: "provenance" },
          ],
        },
      ],
    }),
    rowContract({
      name: "native-doctest-001.jsonl.gz", family: "native-doctest", format: "jsonl-gzip",
      schema: objectSchema({ id: stringSchema, path: stringSchema, line: integerSchema, sourceSha256: digestSchema }),
      facts: [rowFact("native-doctest", "doctest", "/id")],
    }),
    rowContract({
      name: "native-doctest-summary.json", family: "native-doctest", format: "json",
      schema: objectSchema({ schemaVersion: { type: "integer", const: 1 }, count: integerSchema, parserContractSha256: digestSchema }),
      facts: [rowFact("native-doctest-summary", "doctest-summary", "/schemaVersion")],
    }),
    rowContract({
      name: "sphinx.jsonl", family: "sphinx",
      schema: objectSchema({ id: stringSchema, name: stringSchema }),
      facts: [rowFact("sphinx-object", "sphinx", "/id")],
    }),
    rowContract({
      name: "public-symbols.jsonl", family: "public-symbol",
      schema: objectSchema({ id: stringSchema, name: stringSchema }),
      facts: [rowFact("public-symbol", "public-symbol", "/id")],
    }),
    rowContract({
      name: "public-symbol-gaps.jsonl", family: "public-symbol",
      schema: objectSchema({ gapId: stringSchema, semanticGapId: stringSchema, reason: stringSchema }),
      facts: [rowFact("public-symbol-gap", "public-symbol-gap", "/gapId")],
    }),
    rowContract({
      name: "semantic-gap-groups.jsonl", family: "public-symbol",
      schema: objectSchema({ semanticGapId: stringSchema, multiplicity: integerSchema }),
      facts: [rowFact("semantic-gap-group", "semantic-gap-group", "/semanticGapId")],
    }),
    rowContract({
      name: "sagejs.jsonl", family: "sagejs-mapping",
      schema: objectSchema({ id: stringSchema, match: stringSchema }),
      facts: [rowFact("sagejs-mapping", "sagejs", "/id")],
    }),
    rowContract({
      name: "backend.jsonl", family: "backend-attribution",
      schema: objectSchema({ id: stringSchema, provider: stringSchema }),
      facts: [rowFact("backend-attribution", "backend", "/id")],
    }),
    rowContract({
      name: "assignments.jsonl", family: "capability-assignment",
      schema: objectSchema({ id: stringSchema, cluster: stringSchema }),
      facts: [rowFact("capability-assignment", "assignment", "/id")],
    }),
    rowContract({
      name: "edges.jsonl", family: "dependency-graph",
      schema: objectSchema({ id: stringSchema, dependencyDeclarations: stringArraySchema }),
      facts: [rowFact("dependency-edge", "edge", "/id")],
    }),
    rowContract({
      name: "scc.jsonl", family: "dependency-scc",
      schema: objectSchema({ id: stringSchema, members: stringArraySchema }),
      facts: [rowFact("dependency-scc", "scc", "/id", { setLikeFields: ["/members"] })],
    }),
    rowContract({
      name: "audit.jsonl", family: "independent-audit",
      schema: objectSchema({ id: stringSchema, status: stringSchema }),
      facts: [rowFact("audit-receipt", "audit", "/id")],
    }),
    rowContract({
      name: "future-authority.jsonl", family: "future-authority",
      schema: objectSchema({ id: stringSchema, value: stringSchema }),
      facts: [rowFact("future-authority", "future-authority", "/id")],
    }),
  ];
  artifacts.at(-1).artifactFact = {
    factType: "future-authority-artifact",
    identityPrefix: "future-authority-artifact",
  };
  const countProperties = Object.fromEntries(artifacts.map(({ name }) => [countName(name), integerSchema]));
  countProperties.sourceExtensions = { type: "object", properties: {}, required: [], additionalProperties: integerSchema };
  countProperties.semanticGapMultiplicityHistogram = { type: "object", properties: {}, required: [], additionalProperties: integerSchema };
  const manifestSchema = objectSchema({
    schemaVersion: { type: "integer", const: 1 },
    generatorVersion: { type: "integer", const: 1 },
    sageVersion: stringSchema,
    sageCommit: stringSchema,
    taxonomySha256: digestSchema,
    toolingContracts: {
      type: "array",
      items: objectSchema({ id: stringSchema, version: { type: ["string", "integer"] }, sha256: digestSchema }),
    },
    artifacts: {
      type: "array",
      items: objectSchema({ name: stringSchema, rows: integerSchema, bytes: integerSchema, sha256: digestSchema }),
    },
    counts: objectSchema(countProperties),
    authority: objectSchema({ authoritative: stringArraySchema, unresolved: stringArraySchema }),
  });
  return {
    schemaVersion: 1,
    scope,
    toolingContracts: [{ id: "synthetic-extractor", version: 1, sha256: toolHash }],
    manifestFact: { factType: "synthetic-manifest", identityPrefix: "synthetic-manifest" },
    manifestSchema,
    artifacts,
    countChecks: artifacts.map(({ name }) => ({ manifestPointer: `/counts/${countName(name)}`, artifactPattern: `^${name.replaceAll(".", "\\.")}$`, measure: "rows" })),
  };
}

function countName(name) {
  return name.replace(/\.jsonl(?:\.gz)?$/, "").replaceAll(/[^A-Za-z0-9]+/g, "_");
}

function snapshotData(candidate = false) {
  return {
    "areas.jsonl": [{ id: "algebra", value: candidate ? 2 : 1 }],
    "files.jsonl": [{ path: candidate ? "src/b.py" : "src/a.py", sha256: "b".repeat(64), classification: "implementation" }],
    "empty.jsonl": [],
    "omit.jsonl": [{ id: "omit-1", ordinal: candidate ? 2 : 1 }],
    "packages.jsonl": [{ name: "pkg", dependencyDeclarations: candidate ? ["flint", "igraph"] : ["flint"] }],
    "exports.jsonl": [{
      module: "sage.all",
      sha256: candidate ? "d".repeat(64) : "c".repeat(64),
      resolvedPublicBindings: [{ name: "A", origin: { sourceModule: candidate ? "sage.new" : "sage.old", sourceName: "A" }, starImportPath: [{ sourceModule: "sage.all" }] }],
      resolvedStarImports: candidate ? ["sage.new"] : ["sage.old"],
    }],
    "native-doctest-001.jsonl.gz": [{ id: "dt-1", path: "src/a.py", line: candidate ? 11 : 10, sourceSha256: "e".repeat(64) }],
    "native-doctest-summary.json": [{ schemaVersion: 1, count: 1, parserContractSha256: "a".repeat(64) }],
    "sphinx.jsonl": [{ id: "sp-1", name: "A" }],
    "public-symbols.jsonl": [{ id: "ps-1", name: "A" }],
    "public-symbol-gaps.jsonl": [
      { gapId: "gap-1", semanticGapId: "semantic-gap-shared", reason: "runtime-unavailable" },
      { gapId: "gap-2", semanticGapId: "semantic-gap-shared", reason: "runtime-unavailable" },
    ],
    "semantic-gap-groups.jsonl": [{ semanticGapId: "semantic-gap-shared", multiplicity: candidate ? 3 : 2 }],
    "sagejs.jsonl": [{ id: "map-1", match: "A" }],
    "backend.jsonl": [{ id: "backend-1", provider: "flint" }],
    "assignments.jsonl": [{ id: "as-1", cluster: "algebra" }],
    "edges.jsonl": [{ id: "edge-1", dependencyDeclarations: ["base"] }],
    "scc.jsonl": [{ id: "scc-1", members: candidate ? ["b", "a"] : ["a", "b"] }],
    "audit.jsonl": [{ id: "audit-1", status: "pass" }],
    "future-authority.jsonl": candidate ? [{ id: "future-1", value: "new" }, { id: "future-2", value: "added" }] : [{ id: "future-1", value: "new" }],
  };
}

function writeJson(path, value) {
  writeFileSync(path, `${JSON.stringify(value, null, 2)}\n`);
}

function writeContracts(path, descriptor) {
  writeJson(path, descriptor);
  return sha256(readFileSync(path));
}

function writeSnapshot(directory, data, contracts, options = {}) {
  mkdirSync(directory, { recursive: true });
  const artifacts = [];
  const counts = {};
  for (const contract of contracts.artifacts) {
    const name = contract.name;
    if (name.includes("/")) continue;
    const rows = data[name];
    assert(rows, `missing synthetic rows for ${name}`);
    const raw = contract.format === "json"
      ? `${JSON.stringify(rows[0])}\n`
      : rows.map((row) => `${JSON.stringify(row)}\n`).join("");
    const content = contract.format === "jsonl-gzip" ? gzipSync(Buffer.from(raw), { level: 9, mtime: 0 }) : Buffer.from(raw);
    writeFileSync(join(directory, name), content);
    artifacts.push({ name, rows: rows.length, bytes: content.byteLength, sha256: sha256(content) });
    counts[countName(name)] = rows.length;
  }
  counts.sourceExtensions = { py: 1 };
  counts.semanticGapMultiplicityHistogram = { 1: 1 };
  const manifest = {
    schemaVersion: 1,
    generatorVersion: 1,
    sageVersion: options.sageVersion ?? "10.9",
    sageCommit: options.sageCommit ?? baselineCommit,
    taxonomySha256: options.taxonomySha256 ?? "2".repeat(64),
    toolingContracts: options.toolingContracts ?? contracts.toolingContracts,
    artifacts,
    counts: options.counts ?? counts,
    authority: options.authority ?? { authoritative: ["synthetic"], unresolved: [] },
  };
  writeJson(join(directory, "manifest.json"), manifest);
  return manifest;
}

function writeBaselineDescriptor(path, baseline, contractsPath, manifest) {
  const descriptor = {
    schemaVersion: 1,
    sageVersion: manifest.sageVersion,
    sageCommit: manifest.sageCommit,
    manifestSha256: sha256(readFileSync(join(baseline, "manifest.json"))),
    contractsSha256: sha256(readFileSync(contractsPath)),
    countsSha256: sha256(canonicalJson(manifest.counts)),
    authoritySha256: sha256(canonicalJson(manifest.authority)),
  };
  writeJson(path, descriptor);
}

function writeExternalSibling(directory) {
  mkdirSync(directory, { recursive: true });
  const data = '{"id":"external-1","value":"stable"}\n';
  writeFileSync(join(directory, "data.jsonl"), data);
  const receiptContent = '{"schemaVersion":1}\n';
  writeFileSync(join(directory, "receipt.json"), receiptContent);
  return {
    directory: "../external-sibling",
    receipt: { name: "receipt.json", rows: 1, bytes: Buffer.byteLength(receiptContent), sha256: sha256(receiptContent) },
    artifacts: [{ name: "data.jsonl", rows: 1, bytes: Buffer.byteLength(data), sha256: sha256(data) }],
  };
}

function run(arguments_, expectSuccess = true) {
  const result = spawnSync(process.execPath, [comparator, ...arguments_], { encoding: "utf8" });
  if (expectSuccess && result.status !== 0) throw new Error(`comparison failed:\n${result.stdout}\n${result.stderr}`);
  if (!expectSuccess && result.status === 0) throw new Error("comparison unexpectedly succeeded");
  return result;
}

function comparisonArguments(paths, candidate = paths.candidate, contracts = paths.contracts, output = paths.output) {
  return ["--baseline", paths.baseline, "--candidate", candidate, "--output", output, "--baseline-descriptor", paths.baselineDescriptor, "--contracts", contracts];
}

function readJsonLines(path) {
  const text = readFileSync(path, "utf8");
  return text ? text.trimEnd().split("\n").map(JSON.parse) : [];
}

function setup(root) {
  const paths = {
    baseline: join(root, "baseline"), candidate: join(root, "candidate"), output: join(root, "output"),
    contracts: join(root, "contracts.json"), baselineDescriptor: join(root, "baseline-descriptor.json"),
  };
  const contracts = artifactContracts();
  writeContracts(paths.contracts, contracts);
  const baselineManifest = writeSnapshot(paths.baseline, snapshotData(false), contracts);
  writeSnapshot(paths.candidate, snapshotData(true), contracts, { sageVersion: "11.0", sageCommit: candidateCommit });
  writeBaselineDescriptor(paths.baselineDescriptor, paths.baseline, paths.contracts, baselineManifest);
  return { paths, contracts };
}

function test() {
  const root = mkdtempSync(join(tmpdir(), "sagejs-m1-drift-v2-"));
  try {
    const { paths, contracts } = setup(root);

    const selfOutput = join(root, "self-output");
    run(comparisonArguments(paths, paths.baseline, paths.contracts, selfOutput));
    run([...comparisonArguments(paths, paths.baseline, paths.contracts, selfOutput), "--check"]);
    assert(readJsonLines(join(selfOutput, "changes.jsonl")).length === 0, "self-diff must be empty");
    const selfManifest = JSON.parse(readFileSync(join(selfOutput, "manifest.json"), "utf8"));
    assert(selfManifest.comparisonKind === "selfCheck", "same-source comparisons must be labeled selfCheck");
    assert(canonicalJson(selfManifest.totals["public-symbol-gap"]) === canonicalJson({ baseline: 2, candidate: 2, unchanged: 2, added: 0, removed: 0, modified: 0 }), "self fast path must preserve exact fact totals");

    run(comparisonArguments(paths));
    const first = ["manifest.json", "changes.jsonl", "move-hints.jsonl"].map((name) => readFileSync(join(paths.output, name), "utf8"));
    run(comparisonArguments(paths));
    const second = ["manifest.json", "changes.jsonl", "move-hints.jsonl"].map((name) => readFileSync(join(paths.output, name), "utf8"));
    assert(JSON.stringify(first) === JSON.stringify(second), "output must be byte deterministic");
    run([...comparisonArguments(paths), "--check"]);

    const staleOutput = join(paths.output, "stale-report.json");
    writeFileSync(staleOutput, "{}\n");
    assert(run(comparisonArguments(paths), false).stderr.includes("unexpected artifacts"), "stale comparison artifacts must fail exact output checks");
    unlinkSync(staleOutput);

    const baselineManifestBeforeAliasTest = readFileSync(join(paths.baseline, "manifest.json"));
    const outputAlias = join(root, "output-alias");
    symlinkSync(paths.baseline, outputAlias, "dir");
    const aliasArgs = comparisonArguments(paths, paths.candidate, paths.contracts, outputAlias);
    assert(run(aliasArgs, false).stderr.includes("output must not be an input directory"), "physical output aliases must not overwrite snapshot inputs");
    assert(readFileSync(join(paths.baseline, "manifest.json")).equals(baselineManifestBeforeAliasTest), "output alias rejection must preserve the baseline");

    const changes = readJsonLines(join(paths.output, "changes.jsonl"));
    const byIdentity = new Map(changes.map((change) => [change.identity, change]));
    const binding = byIdentity.get("sage-all-export:A");
    assert(binding?.change === "modified", "resolved binding provenance change must modify the public export fact");
    assert(binding.changedFields.includes("/origin/sourceModule") && binding.changeClasses.includes("provenance"), "binding origin provenance was not retained/classified");
    assert(byIdentity.get("all-module:sage.all").changeClasses.includes("provenance"), "resolvedPublicBindings/resolvedStarImports must classify as provenance");
    assert(byIdentity.get("package:pkg").changeClasses.includes("dependency"), "dependencyDeclarations must classify as dependency");
    assert(byIdentity.get("doctest:dt-1").changeClasses[0] === "location-only", "native doctest line change must be location-only");
    assert(byIdentity.get("future-authority-artifact:future-authority.jsonl").change === "modified", "artifact receipt facts must expose whole-file content drift alongside row facts");
    assert(!byIdentity.has("public-symbol-gap:gap-1") && !byIdentity.has("public-symbol-gap:gap-2"), "gap occurrence identities must use unique gapId while allowing a repeated semanticGapId");
    assert(byIdentity.get("semantic-gap-group:semantic-gap-shared")?.change === "modified", "semantic gap multiplicity changes must modify the group fact");
    assert(!byIdentity.has("scc:scc-1"), "set-like SCC members must ignore order");
    assert(!byIdentity.has("stable-record:omit-1"), "omitted-only bookkeeping changes must not modify semantic facts");
    assert(byIdentity.get("raw-record:omit-1")?.change === "modified", "omitting one fact payload must not mutate another fact from the same row");
    const hints = readJsonLines(join(paths.output, "move-hints.jsonl"));
    assert(hints.some((hint) => hint.factType === "source-file" && hint.authoritative === false), "exact non-authoritative move hint missing");

    writeFileSync(join(paths.output, "changes.jsonl"), "drift\n");
    assert(run([...comparisonArguments(paths), "--check"], false).stderr.includes("artifact drift"), "--check must reject changed output");

    const rewritten = join(root, "rewritten-baseline");
    const rewrittenData = snapshotData(false);
    rewrittenData["areas.jsonl"][0].value = 99;
    writeSnapshot(rewritten, rewrittenData, contracts);
    run(comparisonArguments(paths, rewritten, paths.contracts, join(root, "rewritten-output")));
    const rewrittenBaselineArgs = ["--baseline", rewritten, "--candidate", rewritten, "--output", join(root, "rewritten-self"), "--baseline-descriptor", paths.baselineDescriptor, "--contracts", paths.contracts];
    assert(run(rewrittenBaselineArgs, false).stderr.includes("baseline manifest digest"), "self-consistent rewritten baseline must fail immutable descriptor pin");

    const truncated = join(root, "truncated");
    const truncatedData = snapshotData(false);
    truncatedData["areas.jsonl"] = [{ id: "algebra" }];
    writeSnapshot(truncated, truncatedData, contracts);
    assert(run(comparisonArguments(paths, truncated, paths.contracts, join(root, "truncated-output")), false).stderr.includes("missing required property value"), "internally rehashed truncated rows must fail full schema validation");

    const schemaVersionCandidate = join(root, "schema-version-candidate");
    const schemaVersionData = snapshotData(false);
    schemaVersionData["native-doctest-summary.json"][0].schemaVersion = 2;
    writeSnapshot(schemaVersionCandidate, schemaVersionData, contracts);
    assert(run(comparisonArguments(paths, schemaVersionCandidate, paths.contracts, join(root, "schema-version-output")), false).stderr.includes("value does not match const"), "artifact schema versions must fail closed under release contracts");

    const newExtensionCandidate = join(root, "new-extension-candidate");
    const newExtensionManifest = writeSnapshot(newExtensionCandidate, snapshotData(false), contracts);
    newExtensionManifest.counts.sourceExtensions.pyi = 1;
    newExtensionManifest.counts.semanticGapMultiplicityHistogram[6] = 1;
    writeJson(join(newExtensionCandidate, "manifest.json"), newExtensionManifest);
    run(comparisonArguments(paths, newExtensionCandidate, paths.contracts, join(root, "new-extension-output")));

    const badCounts = join(root, "bad-counts");
    const badCountsManifest = writeSnapshot(badCounts, snapshotData(false), contracts);
    badCountsManifest.counts.areas = 2;
    writeJson(join(badCounts, "manifest.json"), badCountsManifest);
    assert(run(comparisonArguments(paths, badCounts, paths.contracts, join(root, "counts-output")), false).stderr.includes("count check /counts/areas"), "manifest counts must reconcile to artifact rows");

    const badAuthority = join(root, "bad-authority");
    writeSnapshot(badAuthority, snapshotData(false), contracts, { authority: { authoritative: ["synthetic"] } });
    assert(run(comparisonArguments(paths, badAuthority, paths.contracts, join(root, "authority-output")), false).stderr.includes("missing required property unresolved"), "manifest authority must satisfy the full schema");

    const badTool = join(root, "bad-tool");
    writeSnapshot(badTool, snapshotData(false), contracts, { toolingContracts: [{ id: "synthetic-extractor", version: 1, sha256: "9".repeat(64) }] });
    assert(run(comparisonArguments(paths, badTool, paths.contracts, join(root, "bad-tool-output")), false).stderr.includes("tooling contracts do not match"), "extractor/parser identity mismatch must fail closed");

    const taxonomyCandidate = join(root, "taxonomy-candidate");
    writeSnapshot(taxonomyCandidate, snapshotData(false), contracts, { taxonomySha256: "7".repeat(64) });
    const taxonomyArgs = comparisonArguments(paths, taxonomyCandidate, paths.contracts, join(root, "taxonomy-output"));
    assert(run(taxonomyArgs, false).stderr.includes("taxonomy contracts differ"), "taxonomy drift must not masquerade as release drift");
    run([...taxonomyArgs, "--tooling-drift"]);
    assert(JSON.parse(readFileSync(join(root, "taxonomy-output", "manifest.json"), "utf8")).comparisonKind === "toolingDrift", "explicit taxonomy comparison must be labeled toolingDrift");

    const unsupported = join(root, "unsupported-artifact");
    const unsupportedManifest = writeSnapshot(unsupported, snapshotData(false), contracts);
    const unknownContent = "{\"id\":\"unknown\"}\n";
    writeFileSync(join(unsupported, "unknown.jsonl"), unknownContent);
    unsupportedManifest.artifacts.push({ name: "unknown.jsonl", rows: 1, bytes: Buffer.byteLength(unknownContent), sha256: sha256(unknownContent) });
    writeJson(join(unsupported, "manifest.json"), unsupportedManifest);
    assert(run(comparisonArguments(paths, unsupported, paths.contracts, join(root, "unsupported-output")), false).stderr.includes("expected exactly one artifact contract, found 0"), "manifest artifacts without a contract must fail closed");

    const contracts2 = artifactContracts("8".repeat(64));
    const contracts2Path = join(root, "contracts-v2.json");
    writeContracts(contracts2Path, contracts2);
    const toolingCandidate = join(root, "tooling-candidate");
    writeSnapshot(toolingCandidate, snapshotData(false), contracts2);
    const ordinaryMixedArgs = ["--baseline", paths.baseline, "--candidate", toolingCandidate, "--output", join(root, "mixed-output"), "--baseline-descriptor", paths.baselineDescriptor, "--baseline-contracts", paths.contracts, "--candidate-contracts", contracts2Path];
    assert(run(ordinaryMixedArgs, false).stderr.includes("use --tooling-drift"), "mixed tooling must not masquerade as release drift");
    run([...ordinaryMixedArgs, "--tooling-drift"]);
    const toolingManifest = JSON.parse(readFileSync(join(root, "mixed-output", "manifest.json"), "utf8"));
    assert(toolingManifest.comparisonKind === "toolingDrift", "explicit tooling comparison must be labeled toolingDrift");

    const incompleteContracts = artifactContracts("a".repeat(64), "final-m1");
    incompleteContracts.artifacts = incompleteContracts.artifacts.filter(({ family }) => family !== "public-symbol");
    incompleteContracts.countChecks = incompleteContracts.countChecks.filter(({ artifactPattern }) => !artifactPattern.includes("public-symbol"));
    const incompletePath = join(root, "incomplete-contracts.json");
    writeContracts(incompletePath, incompleteContracts);
    assert(run(comparisonArguments(paths, paths.candidate, incompletePath, join(root, "incomplete-output")), false).stderr.includes("missing required family public-symbol"), "final M1 family coverage must fail closed");

    const receiptOnlyJsonlContracts = artifactContracts();
    receiptOnlyJsonlContracts.artifacts.find(({ name }) => name === "future-authority.jsonl").facts = [];
    const receiptOnlyJsonlPath = join(root, "receipt-only-jsonl-contracts.json");
    writeContracts(receiptOnlyJsonlPath, receiptOnlyJsonlContracts);
    assert(run(comparisonArguments(paths, paths.candidate, receiptOnlyJsonlPath, join(root, "receipt-only-jsonl-output")), false).stderr.includes("must expose row-level semantic facts"), "final M1 JSONL contracts must not degrade to receipt-only comparison");

    const shallowExportContracts = artifactContracts();
    const exportContract = shallowExportContracts.artifacts.find(({ family }) => family === "export");
    exportContract.facts = exportContract.facts.filter(({ source }) => source === "row");
    const shallowExportPath = join(root, "shallow-export-contracts.json");
    writeContracts(shallowExportPath, shallowExportContracts);
    assert(run(comparisonArguments(paths, paths.candidate, shallowExportPath, join(root, "shallow-export-output")), false).stderr.includes("must expand resolvedPublicBindings"), "final export contracts must retain per-name provenance");

    const unsupportedSchemaContracts = artifactContracts();
    unsupportedSchemaContracts.artifacts.find(({ name }) => name === "sphinx.jsonl").recordSchema.properties.name.minLength = 1;
    const unsupportedSchemaPath = join(root, "unsupported-schema-contracts.json");
    writeContracts(unsupportedSchemaPath, unsupportedSchemaContracts);
    assert(run(comparisonArguments(paths, paths.candidate, unsupportedSchemaPath, join(root, "unsupported-schema-output")), false).stderr.includes("unsupported schema keyword minLength"), "unsupported schema constraints must fail closed");
    delete stringSchema.minLength;

    const scopedContracts = artifactContracts("a".repeat(64), "component");
    scopedContracts.externalArtifactSets = [{ id: "rootMirror", directory: ".", includeArtifacts: false, includeUnflattened: false }];
    const receiptSchema = objectSchema({ name: stringSchema, rows: integerSchema, bytes: integerSchema, sha256: digestSchema });
    scopedContracts.manifestSchema.properties.externalArtifactSets = objectSchema({
      rootMirror: objectSchema({
        directory: stringSchema,
        receipt: receiptSchema,
        artifacts: { type: "array", items: receiptSchema },
      }),
    });
    scopedContracts.manifestSchema.required.push("externalArtifactSets");
    const scopedContractsPath = join(root, "scoped-contracts.json");
    writeContracts(scopedContractsPath, scopedContracts);
    const scopedBaseline = join(root, "scoped-baseline");
    const scopedManifest = writeSnapshot(scopedBaseline, snapshotData(false), scopedContracts);
    const mirroredArtifact = scopedManifest.artifacts.find(({ name }) => name === "areas.jsonl");
    const externalSet = {
      directory: ".",
      receipt: mirroredArtifact,
      artifacts: [],
    };
    scopedManifest.externalArtifactSets = { rootMirror: externalSet };
    writeJson(join(scopedBaseline, "manifest.json"), scopedManifest);
    const scopedDescriptor = join(root, "scoped-baseline-descriptor.json");
    writeBaselineDescriptor(scopedDescriptor, scopedBaseline, scopedContractsPath, scopedManifest);
    const scopedArgs = ["--baseline", scopedBaseline, "--candidate", scopedBaseline, "--output", join(root, "scoped-output"), "--baseline-descriptor", scopedDescriptor, "--contracts", scopedContractsPath];
    run(scopedArgs);

    const escapedCandidate = join(root, "escaped-candidate");
    const escapedManifest = writeSnapshot(escapedCandidate, snapshotData(false), scopedContracts);
    escapedManifest.externalArtifactSets = { rootMirror: { ...externalSet, directory: "../../escape" } };
    writeJson(join(escapedCandidate, "manifest.json"), escapedManifest);
    const escapedArgs = ["--baseline", scopedBaseline, "--candidate", escapedCandidate, "--output", join(root, "escaped-output"), "--baseline-descriptor", scopedDescriptor, "--contracts", scopedContractsPath];
    const escapedResult = run(escapedArgs, false);
    assert(escapedResult.stderr.includes("directory does not match descriptor") || escapedResult.stderr.includes("explicitly scoped sibling"), "external artifact roots must be explicit and immutable");

    const siblingContracts = artifactContracts("a".repeat(64), "component");
    siblingContracts.externalArtifactSets = [{ id: "sibling", directory: "../external-sibling", includeArtifacts: true, includeUnflattened: false }];
    siblingContracts.artifacts.push(
      rowContract({
        name: "sibling/data.jsonl", family: "sagejs-mapping",
        schema: objectSchema({ id: stringSchema, value: stringSchema }),
        facts: [rowFact("external-sibling", "external-sibling", "/id")],
      }),
      rowContract({
        name: "sibling/receipt.json", family: "sagejs-mapping", format: "json",
        schema: objectSchema({ schemaVersion: { type: "integer", const: 1 } }),
        facts: [rowFact("external-sibling-receipt", "external-sibling-receipt", "/schemaVersion")],
      }),
    );
    const externalSetSchema = objectSchema({
      directory: stringSchema,
      receipt: objectSchema({ name: stringSchema, rows: integerSchema, bytes: integerSchema, sha256: digestSchema }),
      artifacts: { type: "array", items: objectSchema({ name: stringSchema, rows: integerSchema, bytes: integerSchema, sha256: digestSchema }) },
    });
    siblingContracts.manifestSchema.properties.externalArtifactSets = objectSchema({ sibling: externalSetSchema });
    siblingContracts.manifestSchema.required.push("externalArtifactSets");
    const siblingContractsPath = join(root, "sibling-contracts.json");
    writeContracts(siblingContractsPath, siblingContracts);
    const siblingBaseline = join(root, "sibling-baseline");
    const siblingCandidate = join(root, "sibling-candidate");
    const externalSibling = join(root, "external-sibling");
    const externalSetReceipt = writeExternalSibling(externalSibling);
    const siblingBaselineManifest = writeSnapshot(siblingBaseline, snapshotData(false), siblingContracts);
    siblingBaselineManifest.externalArtifactSets = { sibling: externalSetReceipt };
    writeJson(join(siblingBaseline, "manifest.json"), siblingBaselineManifest);
    const siblingCandidateManifest = writeSnapshot(siblingCandidate, snapshotData(false), siblingContracts);
    siblingCandidateManifest.externalArtifactSets = { sibling: externalSetReceipt };
    writeJson(join(siblingCandidate, "manifest.json"), siblingCandidateManifest);
    const siblingDescriptor = join(root, "sibling-baseline-descriptor.json");
    writeBaselineDescriptor(siblingDescriptor, siblingBaseline, siblingContractsPath, siblingBaselineManifest);
    const siblingArgs = ["--baseline", siblingBaseline, "--candidate", siblingCandidate, "--output", join(root, "sibling-output"), "--baseline-descriptor", siblingDescriptor, "--contracts", siblingContractsPath];
    run(siblingArgs);
    const missingReceiptManifest = structuredClone(siblingCandidateManifest);
    delete missingReceiptManifest.externalArtifactSets.sibling.receipt;
    writeJson(join(siblingCandidate, "manifest.json"), missingReceiptManifest);
    assert(run([...siblingArgs.slice(0, -2), "--contracts", siblingContractsPath], false).stderr.includes("missing required property receipt"), "external sibling sets must retain their receipt");
    writeJson(join(siblingCandidate, "manifest.json"), siblingCandidateManifest);
    writeFileSync(join(externalSibling, "data.jsonl"), '{"id":"external-1","value":"mutated"}\n');
    const mutatedSiblingResult = run(siblingArgs, false);
    assert(mutatedSiblingResult.stderr.includes("digest mismatch") || mutatedSiblingResult.stderr.includes("byte count mismatch"), "mutated external sibling artifacts must fail their pinned receipt");
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test();
process.stdout.write("M1 drift comparator v2 tests passed\n");

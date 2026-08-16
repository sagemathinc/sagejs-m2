#!/usr/bin/env node

import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { gunzipSync } from "node:zlib";
import { existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const pinnedSageCommit = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const digestPattern = "^[0-9a-f]{64}$";

function fail(message) { throw new Error(message); }
function sha256(value) { return createHash("sha256").update(value).digest("hex"); }
function compareText(left, right) { return left < right ? -1 : left > right ? 1 : 0; }
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") return Object.fromEntries(Object.keys(value).sort(compareText).map((key) => [key, canonical(value[key])]));
  return value;
}
function canonicalJson(value) { return JSON.stringify(canonical(value)); }
function writeJson(path, value) { mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, `${JSON.stringify(canonical(value), null, 2)}\n`); }
function isWithin(parent, child) {
  const path = relative(parent, child);
  return path === "" || (!path.startsWith(`..${sep}`) && path !== "..");
}
function safeLeaf(value, context) {
  if (typeof value !== "string" || !value || value.includes("\\") || value.includes("/") || value === "." || value === "..") fail(`${context}: unsafe artifact name`);
  return value;
}
function safeRootName(value) {
  if (typeof value !== "string" || !value || value.includes("\\") || value.startsWith("/") || value.split("/").some((part) => !part || part === "." || part === "..")) fail(`${value}: unsafe snapshot artifact path`);
  return value;
}
function formatFor(entry) {
  if (["json", "jsonl", "jsonl-gzip"].includes(entry.format)) return entry.format;
  if (entry.name.endsWith(".jsonl.gz")) return "jsonl-gzip";
  if (entry.name.endsWith(".jsonl")) return "jsonl";
  if (entry.name.endsWith(".json")) return "json";
  return "opaque";
}
function verifyArtifactFile(root, path, context) {
  if (!existsSync(path) || !lstatSync(path).isFile()) fail(`${context}: missing regular artifact file`);
  if (!isWithin(realpathSync(root), realpathSync(path))) fail(`${context}: artifact escapes declared root`);
}

function argumentsFrom(argv) {
  const options = {
    snapshot: join(here, "generated/sage-10.9"),
    contracts: join(here, "m1-artifact-contracts.json"),
    descriptor: join(here, "m1-baseline-descriptor.json"),
    selfOutput: join(here, "generated/m1-drift-selfcheck"),
    check: false,
  };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    const next = () => resolve(argv[++index] ?? "");
    if (argument === "--snapshot") options.snapshot = next();
    else if (argument === "--contracts") options.contracts = next();
    else if (argument === "--descriptor") options.descriptor = next();
    else if (argument === "--self-output") options.selfOutput = next();
    else if (argument === "--check") options.check = true;
    else fail(`unknown argument: ${argument}`);
  }
  return options;
}

function primitiveSchema(value, key) {
  if (value === null) return { type: "null" };
  if (typeof value === "string") return key && /(?:sha256|digest)$/i.test(key)
    ? { type: "string", pattern: digestPattern }
    : { type: "string" };
  if (typeof value === "number") {
    const schema = { type: Number.isInteger(value) ? "integer" : "number" };
    if (["schemaVersion", "generatorVersion"].includes(key)) schema.const = value;
    return schema;
  }
  if (typeof value === "boolean") return { type: "boolean" };
  fail(`unsupported JSON value type ${typeof value}`);
}

function inferSchema(value, key = "") {
  if (Array.isArray(value)) {
    let items = null;
    for (const item of value) items = mergeSchema(items, inferSchema(item));
    return { type: "array", items: items ?? { type: "string" } };
  }
  if (value && typeof value === "object") {
    if (/(?:By[A-Z]|Histogram$|^(?:sourceExtensions|sourceClassifications|packageTypes|mathematicalPackagesByType|states|dispositions|evidenceQualities)$)/.test(key)) {
      let additionalProperties = null;
      for (const child of Object.values(value)) additionalProperties = mergeSchema(additionalProperties, inferSchema(child));
      return { type: "object", properties: {}, required: [], additionalProperties: additionalProperties ?? { type: "integer" } };
    }
    const properties = Object.fromEntries(Object.entries(value).map(([name, child]) => [name, inferSchema(child, name)]));
    return { type: "object", properties, required: Object.keys(properties), additionalProperties: false };
  }
  return primitiveSchema(value, key);
}

function types(schema) { return new Set(Array.isArray(schema.type) ? schema.type : [schema.type]); }
function mergeSchema(left, right) {
  if (!left) return right;
  if (!right) return left;
  const mergedTypes = new Set([...types(left), ...types(right)]);
  if (mergedTypes.has("integer") && mergedTypes.has("number")) mergedTypes.delete("integer");
  const result = { type: [...mergedTypes].sort(compareText) };
  if (result.type.length === 1) result.type = result.type[0];
  if (mergedTypes.has("object")) {
    const properties = {};
    for (const key of new Set([...Object.keys(left.properties ?? {}), ...Object.keys(right.properties ?? {})])) {
      properties[key] = mergeSchema(left.properties?.[key], right.properties?.[key]);
    }
    result.properties = properties;
    result.required = [...new Set(left.required ?? [])].filter((key) => new Set(right.required ?? []).has(key)).sort(compareText);
    const leftAdditional = left.additionalProperties;
    const rightAdditional = right.additionalProperties;
    result.additionalProperties = leftAdditional && rightAdditional && leftAdditional !== false && rightAdditional !== false
      ? mergeSchema(leftAdditional, rightAdditional)
      : leftAdditional && leftAdditional !== false && rightAdditional === undefined
        ? leftAdditional
        : rightAdditional && rightAdditional !== false && leftAdditional === undefined
          ? rightAdditional
          : false;
  }
  if (mergedTypes.has("array")) result.items = mergeSchema(left.items, right.items) ?? { type: "string" };
  if (result.type === "string" && left.pattern === right.pattern && left.pattern) result.pattern = left.pattern;
  if (left.const !== undefined && canonicalJson(left.const) === canonicalJson(right.const)) result.const = left.const;
  return result;
}

function readRecords(path, format, entry) {
  const bytes = readFileSync(path);
  if (format === "opaque") return [{ name: entry.name, bytes: bytes.byteLength, sha256: sha256(bytes) }];
  const content = format === "jsonl-gzip" ? gunzipSync(bytes) : bytes;
  const text = content.toString("utf8");
  if (format === "json") return [JSON.parse(text)];
  if (format !== "jsonl" && format !== "jsonl-gzip") fail(`${path}: unsupported final M1 format ${format}`);
  if (text && !text.endsWith("\n")) fail(`${path}: JSONL must end with a newline`);
  return text ? text.slice(0, -1).split("\n").map((line) => JSON.parse(line)) : [];
}

function normalizedPattern(name) {
  if (/^clusters\/(?:hard|nonblocking)-dependency-edges-\d{3}\.jsonl\.gz$/.test(name)) {
    return "^clusters/(?:hard|nonblocking)-dependency-edges-[0-9]{3}\\.jsonl\\.gz$";
  }
  if (/-\d{3}\.jsonl\.gz$/.test(name)) {
    const tokenized = name.replace(/-\d{3}(?=\.jsonl\.gz$)/, "-SHARDNUMBER");
    return `^${tokenized.replaceAll(/[.*+?^${}()|[\]\\]/g, "\\$&").replace("SHARDNUMBER", "[0-9]{3}")}$`;
  }
  return null;
}

function familyFor(name) {
  if (/^(?:reference-areas|documented-modules)\.jsonl$/.test(name)) return "core-reference";
  if (/^(?:source-files|public-symbol-candidates)\.jsonl$/.test(name)) return "core-source";
  if (/^public-export-/.test(name)) return "export";
  if (/^package-(?:manifests|unassigned-tree-entries|decisions)/.test(name)) return "package";
  if (name.startsWith("package-audit-composite/")) return "package";
  if (name.startsWith("native-doctests/")) return "native-doctest";
  if (name.startsWith("sphinx/")) return "sphinx";
  if (/^public-symbol-accounting\/.*assignment/i.test(name)) return "capability-assignment";
  if (name.startsWith("public-symbol-accounting/")) return "public-symbol";
  if (/^clusters\/reviewed-assignments-/.test(name)) return "capability-assignment";
  if (/^clusters\/(?:hard|nonblocking)-dependency-edges-/.test(name)) return "dependency-graph";
  if (/^clusters\/(?:dependency-sccs-|schedule\.json|manifest\.json)/.test(name)) return "dependency-scc";
  if (name.startsWith("clusters/")) return "capability-assignment";
  if (name.startsWith("backend-attribution/")) return "backend-attribution";
  if (name.startsWith("packageDecisions/")) return "package";
  if (name.startsWith("sagejsMapper/")) return "sagejs-mapping";
  if (/^(?:audit-frames|audit)\//.test(name) || /audit/i.test(name)) return "independent-audit";
  fail(`${name}: no final M1 artifact family`);
}

function toolingFor(name) {
  if (name.startsWith("native-doctests/")) return "m1-native-doctest-extractor";
  if (name.startsWith("sphinx/")) return "m1-sphinx-extractor";
  if (name.startsWith("public-symbol-accounting/reviewed-capability-accounting/")) return "m1-reviewed-capability-accounting-generator";
  if (name.startsWith("public-symbol-accounting/gap-review/")) return "m1-public-symbol-gap-review";
  if (name.startsWith("public-symbol-accounting/")) return "m1-public-symbol-accounting-generator";
  if (name.startsWith("clusters/")) return "m1-cluster-generator";
  if (name.startsWith("backend-attribution/")) return "m1-backend-attribution-extractor";
  if (name.startsWith("package-decisions")) return "m1-package-decision-generator";
  if (name.startsWith("package-audit-composite/")) return "m1-package-audit-composite-generator";
  if (name.startsWith("packageDecisions/")) return "m1-package-decision-generator";
  if (name.startsWith("package-")) return "m1-package-extractor";
  if (name.startsWith("public-export-")) return "m1-export-extractor";
  if (name.startsWith("sagejsMapper/")) return "m1-sagejs-mapper";
  if (name.startsWith("audit-frames/")) return "m1-independent-frame-generator";
  if (/audit/i.test(name)) return "m1-audit-tool";
  return "m1-root-generator";
}

function rowFact(factType, prefix, pointers, options = {}) {
  return {
    factType,
    source: "row",
    identity: { prefix, fields: pointers.map((pointer) => ({ scope: "record", pointer })) },
    payload: "row",
    ...options,
  };
}

function factsFor(name) {
  if (name === "reference-areas.jsonl") return [rowFact("reference-area", "reference-area", ["/id"])];
  if (name === "documented-modules.jsonl") return [rowFact("documented-module", "documented-module", ["/module"])];
  if (name === "source-files.jsonl") return [rowFact("source-file", "source-file", ["/path"], { moveFingerprint: [{ scope: "row", pointer: "/sha256" }] })];
  if (name === "public-symbol-candidates.jsonl") return [rowFact("public-symbol-source", "public-symbol-source", ["/path"])];
  if (name === "package-manifests.jsonl") return [rowFact("package", "package", ["/name"])];
  if (name === "package-unassigned-tree-entries.jsonl") return [rowFact("unassigned-package-tree-entry", "package-tree-entry", ["/path"])];
  if (name === "package-decisions.seed.jsonl") return [rowFact("package-decision", "package-decision", ["/package"])];
  if (name === "public-export-candidates.jsonl") return [
    rowFact("all-module-export", "all-module", ["/module"]),
    {
      factType: "sage-all-export",
      source: { arrayPointer: "/resolvedPublicBindings" },
      where: { pointer: "/module", equals: "sage.all" },
      identity: { prefix: "sage-all-export", fields: [{ scope: "record", pointer: "/name" }] },
      payload: "record",
      changeClasses: [{ pointerPattern: "^/(?:origin|starImportPath)(?:/|$)", class: "provenance" }],
    },
  ];
  if (/^native-doctests\/native-doctest-examples-/.test(name)) return [rowFact("native-doctest", "native-doctest", ["/id"], { omitFields: ["/ordinal"] })];
  if (/^native-doctests\/native-doctest-directives-/.test(name)) return [rowFact("native-doctest-directive", "native-doctest-directive", ["/id"])];
  if (/^native-doctests\/doctest-prompt-coverage-/.test(name)) return [rowFact("native-doctest-coverage", "native-doctest-coverage", ["/path"])];
  if (/^sphinx\/documented-module-directives/.test(name)) return [rowFact("sphinx-documented-module", "sphinx-documented-module", ["/module"])];
  if (/^sphinx\/documented-python-domain-objects/.test(name)) return [{
    factType: "sphinx-object",
    source: "row",
    identity: {
      prefix: "sphinx-object",
      fields: [
        { scope: "record", pointer: "/name" },
        { scope: "record", pointer: "/nodeIds", canonical: true },
      ],
    },
    payload: "row",
    omitFields: ["/occurrenceIndex", "/renderedSource", "/autodocEvent/definitionSource/runtimePath"],
  }];
  if (/^sphinx\/documented-python-domain-registrations/.test(name)) return [rowFact("sphinx-domain-registration", "sphinx-domain-registration", ["/name", "/nodeId"])];
  if (/^clusters\/input-occurrences-/.test(name)) return [rowFact("cluster-input-occurrence", "cluster-input-occurrence", ["/id"])];
  if (/^clusters\/canonical-operations-/.test(name)) return [rowFact("canonical-operation", "canonical-operation", ["/id"], { setLikeFields: ["/occurrenceIds", "/portfolioCandidates"] })];
  if (/^clusters\/proposed-clusters-/.test(name)) return [rowFact("proposed-cluster", "proposed-cluster", ["/id"], { setLikeFields: ["/operationIds"] })];
  if (/^clusters\/proposed-assignments-/.test(name)) return [rowFact("proposed-cluster-assignment", "proposed-cluster-assignment", ["/occurrenceId"])];
  if (/^clusters\/reviewed-assignments-/.test(name)) return [rowFact("capability-assignment", "assignment", ["/occurrenceId"])];
  if (/^clusters\/reviewed-clusters-/.test(name)) return [rowFact("capability-cluster", "cluster", ["/id"], { setLikeFields: ["/occurrenceIds", "/operationIds"] })];
  if (/^clusters\/(?:hard|nonblocking)-dependency-edges-/.test(name)) return [rowFact("dependency-edge", "dependency-edge", ["/from", "/to", "/type"] )];
  if (/^clusters\/dependency-sccs-/.test(name)) return [rowFact("dependency-scc", "dependency-scc", ["/id"], { setLikeFields: ["/memberClusterIds", "/prerequisiteSccIds"] })];
  if (/^backend-attribution\/backend-clues/.test(name)) return [rowFact("backend-attribution", "backend-clue", ["/clueId"] )];
  if (/^backend-attribution\/backend-files/.test(name)) return [rowFact("backend-file", "backend-file", ["/path"] )];
  if (/^backend-attribution\/replacement-work-queue/.test(name)) return [rowFact("backend-replacement-work", "backend-replacement-work", ["/workItemId"] )];
  if (/^backend-attribution\/summary-by-module/.test(name)) return [rowFact("backend-module-summary", "backend-module-summary", ["/module"] )];
  if (/^backend-attribution\/summary-by-portfolio/.test(name)) return [rowFact("backend-portfolio-summary", "backend-portfolio-summary", ["/portfolioId"] )];
  if (/^backend-attribution\/summary-by-provider/.test(name)) return [rowFact("backend-provider-summary", "backend-provider-summary", ["/providerId"] )];
  if (/^package-audit-composite\/package-audit-records/.test(name)) return [rowFact("package-audit-record", "package-audit-record", ["/package"] )];
  if (/^public-symbol-accounting\/accounting-facts-/.test(name)) return [
    {
      ...rowFact("public-symbol-runtime-occurrence", "public-symbol-runtime", ["/runtimeOccurrence/name"]),
      where: { pointer: "/accountingKind", equals: "runtime-object-occurrence" },
      identity: {
        prefix: "public-symbol-runtime",
        fields: [
          { scope: "record", pointer: "/runtimeOccurrence/name" },
          { scope: "record", pointer: "/runtimeOccurrence/nodeIds", canonical: true },
        ],
      },
      omitFields: [
        "/accountingId",
        "/accountingIndex",
        "/runtimeOccurrence/occurrenceIndex",
        "/runtimeOccurrence/renderedSource",
        "/runtimeOccurrence/autodocEvent/definitionSource/runtimePath",
      ],
    },
    {
      ...rowFact("public-symbol-gap", "public-symbol-gap", ["/gapFact/gapId"]),
      where: { pointer: "/accountingKind", equals: "typed-gap-fact" },
      omitFields: [
        "/accountingId",
        "/accountingIndex",
        "/gapFact/gapIndex",
        "/gapFact/moduleIndex",
        "/gapFact/evidence/staticCandidateIndex",
        "/gapFact/subject/candidateIndex",
        "/gapFact/subject/occurrenceIndex",
      ],
    },
  ];
  if (/^public-symbol-accounting\/public-surface-facts-/.test(name)) return [rowFact("public-surface-fact", "public-surface", ["/publicFactId"], {
    omitFields: [
      "/publicFactIndex",
      "/accountingFact/accountingId",
      "/accountingFact/accountingIndex",
      "/accountingFact/runtimeOccurrence/occurrenceIndex",
      "/accountingFact/runtimeOccurrence/renderedSource",
      "/accountingFact/runtimeOccurrence/autodocEvent/definitionSource/runtimePath",
      "/accountingFact/gapFact/gapIndex",
      "/accountingFact/gapFact/moduleIndex",
      "/accountingFact/gapFact/evidence/staticCandidateIndex",
      "/accountingFact/gapFact/subject/candidateIndex",
      "/accountingFact/gapFact/subject/occurrenceIndex",
    ],
  })];
  if (/^public-symbol-accounting\/namespace-export-source-records-/.test(name)) return [rowFact("namespace-export-source", "namespace-export-source", ["/sourceRecord/module"], { omitFields: ["/sourceRecordIndex"] })];
  if (/^public-symbol-accounting\/semantic-gap-groups-/.test(name)) return [rowFact("semantic-gap-group", "semantic-gap-group", ["/semanticGapId"])];
  if (/^public-symbol-accounting\/proposed-gap-assignments-/.test(name)) return [rowFact("public-symbol-gap-assignment", "public-symbol-gap-assignment", ["/gapId"], { omitFields: ["/gapIndex"] })];
  if (/^public-symbol-accounting\/static-candidate-reconciliation-/.test(name)) return [rowFact("public-symbol-reconciliation", "public-symbol-reconciliation", ["/path", "/qualifiedName", "/line"], { omitFields: ["/candidateIndex", "/runtimeOccurrenceIndices"] })];
  if (/^public-symbol-accounting\/gap-review\/reviewed-gap-assignments/.test(name)) return [rowFact("reviewed-public-symbol-gap", "reviewed-public-symbol-gap", ["/gapId"], { omitFields: ["/gapIndex"] })];
  if (/^public-symbol-accounting\/reviewed-capability-accounting\/reviewed-capability-assignments-/.test(name)) return [rowFact("reviewed-capability-assignment", "reviewed-capability-assignment", ["/factId"])];
  if (/^public-symbol-accounting\/reviewed-capability-accounting\/namespace-alias-exclusions-/.test(name)) return [rowFact("namespace-alias-exclusion", "namespace-alias-exclusion", ["/publicFactId"])];
  if (/^audit-frames\/reference-areas-git-/.test(name)) return [rowFact("independent-reference-area", "independent-reference-area", ["/id"] )];
  if (/^audit-frames\/documented-module-links-sphinx-/.test(name)) return [rowFact("independent-documented-module", "independent-documented-module", ["/module", "/documentationPath", "/documentationLine"] )];
  if (/^audit-frames\/source-files-git-/.test(name)) return [rowFact("independent-source-file", "independent-source-file", ["/path"] )];
  if (/^audit-frames\/public-symbol-facts-sphinx-runtime-/.test(name)) return [rowFact("independent-public-symbol", "independent-public-symbol", ["/occurrenceId"], { omitFields: ["/sourceRecordOrdinal"] })];
  if (/^audit-frames\/public-symbol-gap-facts-/.test(name)) return [rowFact("independent-public-symbol-gap", "independent-public-symbol-gap", ["/gapId"], { omitFields: ["/gapIndex", "/moduleIndex", "/evidence/staticCandidateIndex", "/subject/candidateIndex", "/subject/occurrenceIndex"] })];
  if (/^audit-frames\/semantic-gap-groups-/.test(name)) return [rowFact("independent-semantic-gap-group", "independent-semantic-gap-group", ["/semanticGapId"])];
  if (/^audit-frames\/namespace-export-facts-pinned-source-/.test(name)) return [rowFact("independent-namespace-export", "independent-namespace-export", ["/publicFactId"] )];
  if (/^audit-frames\/public-surface-union-/.test(name)) return [
    { ...rowFact("independent-public-runtime", "independent-public-runtime", ["/occurrenceId"], { omitFields: ["/sourceRecordOrdinal"] }), where: { pointer: "/factKind", equals: "runtime-object-occurrence" } },
    { ...rowFact("independent-public-gap", "independent-public-gap", ["/publicFactId"], { omitFields: ["/gapIndex", "/moduleIndex", "/evidence/staticCandidateIndex", "/subject/candidateIndex", "/subject/occurrenceIndex"] }), where: { pointer: "/factKind", equals: "public-symbol-gap" } },
    { ...rowFact("independent-public-namespace", "independent-public-namespace", ["/publicFactId"]), where: { pointer: "/factKind", equals: "namespace-export" } },
  ];
  if (/^audit-frames\/doctest-prompt-examples-/.test(name)) return [rowFact("independent-doctest-prompt", "independent-doctest-example", ["/id"] )];
  if (/^audit-frames\/doctest-prompt-union-/.test(name)) return [rowFact("independent-doctest-prompt-union", "independent-doctest-union", ["/path", "/line", "/language"] )];
  if (/^audit-frames\/doctest-prompt-discrepancies-/.test(name)) return [rowFact("independent-doctest-discrepancy", "independent-doctest-discrepancy", ["/path", "/line", "/language"] )];
  if (/^audit-frames\/packages-git-/.test(name)) return [rowFact("independent-package", "independent-package", ["/name"] )];
  if (/^audit-frames\/cluster-assignment-reconciliation-/.test(name)) return [rowFact("independent-cluster-assignment", "independent-cluster-assignment", ["/id"] )];
  if (/^sagejsMapper\/.*\.jsonl$/.test(name)) return [rowFact("sagejs-mapping", "sagejs", ["/id"] )];
  if (/^audit\/audit-sample\.jsonl$/i.test(name)) return [rowFact("audit-sample", "audit-sample", ["/sampleId"] )];
  if (/^audit\/audit-judgments\.jsonl$/i.test(name)) return [rowFact("audit-judgment", "audit-judgment", ["/sampleId"] )];
  return [];
}

function artifactFact(family) {
  return {
    factType: `${family}-artifact-receipt`,
    identityPrefix: `${family}-artifact`,
    changeClasses: [
      { pointerPattern: "^/(?:sha256|compressedSha256|uncompressedSha256)$", class: "content" },
      { pointerPattern: "^/(?:bytes|compressedBytes|uncompressedBytes|rows)$", class: "content" },
    ],
  };
}

function flattenArtifacts(snapshot, manifest) {
  const values = manifest.artifacts.map((original) => {
    const name = safeRootName(original.name);
    const entry = { ...original, format: formatFor(original) };
    const path = resolve(snapshot, name);
    verifyArtifactFile(snapshot, path, name);
    return { entry, name, path };
  });
  const scopes = [];
  for (const [id, set] of Object.entries(manifest.externalArtifactSets ?? {})) {
    const includeArtifacts = set.directory.startsWith("../");
    scopes.push({ id, directory: set.directory, includeArtifacts, includeUnflattened: !includeArtifacts });
    const base = resolve(snapshot, set.directory);
    if (!isWithin(resolve(snapshot, ".."), base)) fail(`${id}: external directory escapes snapshot parent`);
    if (!existsSync(base) || !lstatSync(base).isDirectory() || !isWithin(realpathSync(resolve(snapshot, "..")), realpathSync(base))) {
      fail(`${id}: external directory real path escapes snapshot parent`);
    }
    if (!includeArtifacts) {
      const flattenedNames = new Set(manifest.artifacts.map(({ name }) => name));
      for (const original of [set.receipt, ...set.artifacts]) {
        const rootName = set.directory === "." ? original.name : `${set.directory}/${original.name}`;
        if (flattenedNames.has(rootName)) continue;
        safeLeaf(original.name, `${id} unflattened artifact`);
        const entry = { ...original, format: formatFor(original) };
        verifyArtifactFile(base, resolve(base, entry.name), `${id}/${entry.name}`);
        values.push({ entry, name: `${id}/${entry.name}`, path: resolve(base, entry.name) });
      }
      continue;
    }
    const receipt = { ...set.receipt, format: formatFor(set.receipt) };
    safeLeaf(receipt.name, `${id} receipt`);
    verifyArtifactFile(base, resolve(base, receipt.name), `${id}/${receipt.name}`);
    values.push({ entry: receipt, name: `${id}/${receipt.name}`, path: resolve(base, receipt.name) });
    for (const original of set.artifacts) {
      safeLeaf(original.name, `${id} artifact`);
      const entry = { ...original, format: formatFor(original) };
      verifyArtifactFile(base, resolve(base, entry.name), `${id}/${entry.name}`);
      values.push({ entry, name: `${id}/${entry.name}`, path: resolve(base, entry.name) });
    }
  }
  return { values, scopes };
}

function artifactGroups(values) {
  const groups = new Map();
  for (const located of values) {
    if (!existsSync(located.path)) fail(`missing artifact ${located.path}`);
    const pattern = normalizedPattern(located.name);
    const key = pattern ?? located.name;
    const valuesForKey = groups.get(key) ?? { pattern, exactName: pattern ? null : located.name, located: [] };
    valuesForKey.located.push(located);
    groups.set(key, valuesForKey);
  }
  return [...groups.values()].sort((left, right) => compareText(left.pattern ?? left.exactName, right.pattern ?? right.exactName));
}

function buildContract(snapshot, manifest) {
  const { values, scopes } = flattenArtifacts(snapshot, manifest);
  const artifacts = [];
  for (const group of artifactGroups(values)) {
    let schema = null;
    for (const located of group.located) {
      for (const record of readRecords(located.path, located.entry.format, located.entry)) schema = mergeSchema(schema, inferSchema(record));
    }
    const exemplar = group.located[0];
    const name = exemplar.name;
    const family = familyFor(name);
    const format = exemplar.entry.format;
    if (group.located.some(({ entry }) => entry.format !== format)) fail(`${group.pattern}: mixed artifact formats`);
    const facts = factsFor(name);
    if (["jsonl", "jsonl-gzip"].includes(format) && facts.length === 0) fail(`${name}: final M1 JSONL artifact lacks a row-level fact contract`);
    artifacts.push({
      ...(group.pattern ? { namePattern: group.pattern } : { name: group.exactName }),
      family,
      format,
      toolingContractId: toolingFor(name),
      artifactMetadata: {
        rows: "/rows",
        bytes: "/bytes",
        sha256: "/sha256",
        ...(format === "jsonl-gzip" ? { uncompressedBytes: "/uncompressedBytes", uncompressedSha256: "/uncompressedSha256" } : {}),
      },
      recordSchema: schema ?? { type: "object", properties: {}, required: [], additionalProperties: false },
      facts,
      artifactFact: artifactFact(family),
    });
  }
  return {
    schemaVersion: 1,
    scope: "final-m1",
    toolingContracts: manifest.toolingContracts,
    externalArtifactSets: scopes,
    manifestFact: {
      factType: "m1-snapshot-manifest",
      identityPrefix: "m1-snapshot",
      changeClasses: [
        { pointerPattern: "^/(?:counts|authority)(?:/|$)", class: "authority" },
        { pointerPattern: "^/(?:artifacts|externalArtifactSets)(?:/|$)", class: "content" },
        { pointerPattern: "^/toolingContracts(?:/|$)", class: "tooling" },
      ],
    },
    manifestSchema: inferSchema(manifest),
    artifacts,
    countChecks: [
      { manifestPointer: "/counts/referenceAreas", artifactPattern: "^reference-areas\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/documentedModules", artifactPattern: "^documented-modules\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/trackedSourceFiles", artifactPattern: "^source-files\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/packageManifests", artifactPattern: "^package-manifests\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/nativeDoctests/examples", artifactPattern: "^native-doctests/native-doctest-examples-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/nativeDoctests/directives", artifactPattern: "^native-doctests/native-doctest-directives-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/nativeDoctests/eligibleTrackedFiles", artifactPattern: "^native-doctests/doctest-prompt-coverage-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/sphinx/documentedModules", artifactPattern: "^sphinx/documented-module-directives\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/sphinx/pythonDomainOccurrences", artifactPattern: "^sphinx/documented-python-domain-objects\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/sphinx/pythonDomainRegistrations", artifactPattern: "^sphinx/documented-python-domain-registrations\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/occurrences", artifactPattern: "^clusters/input-occurrences-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/canonicalOperations", artifactPattern: "^clusters/canonical-operations-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/generatedProposals", artifactPattern: "^clusters/proposed-clusters-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/occurrences", artifactPattern: "^clusters/proposed-assignments-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/reviewedClusters", artifactPattern: "^clusters/reviewed-clusters-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/occurrences", artifactPattern: "^clusters/reviewed-assignments-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/hardDependencyEdges", artifactPattern: "^clusters/hard-dependency-edges-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/nonblockingDependencyEdges", artifactPattern: "^clusters/nonblocking-dependency-edges-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/clusters/dependencySccs", artifactPattern: "^clusters/dependency-sccs-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/backendAttribution/clues", artifactPattern: "^backend-attribution/backend-clues\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/backendAttribution/fileRecords", artifactPattern: "^backend-attribution/backend-files\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/backendAttribution/replacementWorkItems", artifactPattern: "^backend-attribution/replacement-work-queue\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/backendAttribution/providerSummaries", artifactPattern: "^backend-attribution/summary-by-provider\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/backendAttribution/moduleSummaries", artifactPattern: "^backend-attribution/summary-by-module\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/backendAttribution/portfolioSummaries", artifactPattern: "^backend-attribution/summary-by-portfolio\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/packageDecisions/packages", artifactPattern: "^package-decisions\\.seed\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/packageAuditComposite/packages", artifactPattern: "^package-audit-composite/package-audit-records\\.jsonl\\.gz$", measure: "rows" },
      { manifestPointer: "/counts/sagejsMapper/surface/total", artifactPattern: "^sagejsMapper/sagejs-surface\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/sagejsMapper/evidence/total", artifactPattern: "^sagejsMapper/sagejs-evidence\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/sagejsMapper/providerPlatform/total", artifactPattern: "^sagejsMapper/sagejs-provider-platform\\.jsonl$", measure: "rows" },
      { manifestPointer: "/counts/sagejsMapper/sageLinks/total", artifactPattern: "^sagejsMapper/sagejs-sage-links\\.jsonl$", measure: "rows" },
      ...(manifest.counts.publicSymbolAccounting ? [
        { manifestPointer: "/counts/publicSymbolAccounting/accountingFacts", artifactPattern: "^public-symbol-accounting/accounting-facts-[0-9]{3}\\.jsonl\\.gz$", measure: "rowFacts" },
        { manifestPointer: "/counts/publicSymbolAccounting/normalizedPublicSurfaceFacts", artifactPattern: "^public-symbol-accounting/public-surface-facts-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
        { manifestPointer: "/counts/publicSymbolAccounting/namespaceExportSourceRecords", artifactPattern: "^public-symbol-accounting/namespace-export-source-records-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
        { manifestPointer: "/counts/publicSymbolAccounting/semanticGapGroups", artifactPattern: "^public-symbol-accounting/semantic-gap-groups-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
        { manifestPointer: "/counts/publicSymbolAccounting/proposedGapAssignments", artifactPattern: "^public-symbol-accounting/proposed-gap-assignments-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
        { manifestPointer: "/counts/publicSymbolAccounting/staticCandidateReconciliations", artifactPattern: "^public-symbol-accounting/static-candidate-reconciliation-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      ] : []),
      ...(manifest.counts.reviewedCapabilityAccounting ? [
        { manifestPointer: "/counts/reviewedCapabilityAccounting/normalizedCapabilityAssignments", artifactPattern: "^public-symbol-accounting/reviewed-capability-accounting/reviewed-capability-assignments-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
        { manifestPointer: "/counts/reviewedCapabilityAccounting/namespaceAliasExclusions", artifactPattern: "^public-symbol-accounting/reviewed-capability-accounting/namespace-alias-exclusions-[0-9]{3}\\.jsonl\\.gz$", measure: "rows" },
      ] : []),
      ...(manifest.counts.independentFrames ? Object.entries(manifest.counts.independentFrames.artifacts ?? {}).map(([stem]) => ({
        manifestPointer: `/counts/independentFrames/artifacts/${stem}`,
        artifactPattern: `^audit-frames/${stem.replaceAll(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&")}-[0-9]{3}\\.jsonl\\.gz$`,
        measure: "rowFacts",
      })) : []),
    ],
  };
}

function descriptorFor(manifestBytes, manifest, contractBytes) {
  return {
    schemaVersion: 1,
    sageVersion: manifest.sageVersion,
    sageCommit: manifest.sageCommit,
    manifestSha256: sha256(manifestBytes),
    contractsSha256: sha256(contractBytes),
    countsSha256: sha256(canonicalJson(manifest.counts)),
    authoritySha256: sha256(canonicalJson(manifest.authority)),
  };
}

function runComparator(options) {
  execFileSync(process.execPath, [
    join(here, "compare-m1.mjs"),
    "--baseline", options.snapshot,
    "--candidate", options.snapshot,
    "--output", options.selfOutput,
    "--baseline-descriptor", options.descriptor,
    "--contracts", options.contracts,
    ...(options.check ? ["--check"] : []),
  ], { stdio: "inherit", maxBuffer: 64 * 1024 * 1024 });
}

function publishSelfCheck(staged, output) {
  const names = ["changes.jsonl", "manifest.json", "move-hints.jsonl"];
  if (existsSync(output)) {
    if (!lstatSync(output).isDirectory() || lstatSync(output).isSymbolicLink()) fail(`self-check output must be a real directory: ${output}`);
    const extras = readdirSync(output).filter((name) => !names.includes(name));
    if (extras.length) fail(`self-check output contains unexpected artifacts: ${extras.sort(compareText).join(", ")}`);
    for (const name of readdirSync(output)) if (!lstatSync(join(output, name)).isFile() || lstatSync(join(output, name)).isSymbolicLink()) fail(`invalid self-check output artifact: ${join(output, name)}`);
  } else mkdirSync(output, { recursive: true });
  for (const name of names) writeFileSync(join(output, name), readFileSync(join(staged, name)));
}

function main() {
  const options = argumentsFrom(process.argv.slice(2));
  const manifestPath = join(options.snapshot, "manifest.json");
  verifyArtifactFile(options.snapshot, manifestPath, "snapshot manifest");
  const manifestBytes = readFileSync(manifestPath);
  const manifest = JSON.parse(manifestBytes);
  if (manifest.sageVersion !== "10.9" || manifest.sageCommit !== pinnedSageCommit) fail("refusing to finalize a non-pinned M1 baseline");
  const contract = buildContract(options.snapshot, manifest);
  const contractText = `${JSON.stringify(canonical(contract), null, 2)}\n`;
  const descriptor = descriptorFor(manifestBytes, manifest, contractText);
  if (options.check) {
    if (readFileSync(options.contracts, "utf8") !== contractText) fail(`artifact contract drift: ${options.contracts}`);
    const descriptorText = `${JSON.stringify(canonical(descriptor), null, 2)}\n`;
    if (readFileSync(options.descriptor, "utf8") !== descriptorText) fail(`baseline descriptor drift: ${options.descriptor}`);
    runComparator(options);
    return;
  }
  const staging = mkdtempSync(join(tmpdir(), "sagejs-m1-drift-finalize-"));
  try {
    const staged = {
      ...options,
      contracts: join(staging, "contracts.json"),
      descriptor: join(staging, "descriptor.json"),
      selfOutput: join(staging, "self-check"),
    };
    writeFileSync(staged.contracts, contractText);
    writeJson(staged.descriptor, descriptor);
    runComparator(staged);
    publishSelfCheck(staged.selfOutput, options.selfOutput);
    writeFileSync(options.contracts, contractText);
    writeJson(options.descriptor, descriptor);
  } finally {
    rmSync(staging, { recursive: true, force: true });
  }
}

main();

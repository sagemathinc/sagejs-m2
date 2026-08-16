#!/usr/bin/env node

import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { basename, join, relative, resolve, sep } from "node:path";

const comparatorVersion = 2;
const baselineDescriptorVersion = 1;
const artifactContractVersion = 1;
const finalM1Families = [
  "capability-assignment",
  "core-reference",
  "core-source",
  "dependency-graph",
  "dependency-scc",
  "export",
  "independent-audit",
  "native-doctest",
  "package",
  "sagejs-mapping",
  "sphinx",
];

function fail(message) {
  throw new Error(message);
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function canonicalize(value, setLikePointers = new Set(), pointer = "") {
  if (Array.isArray(value)) {
    const result = value.map((item, index) => canonicalize(item, setLikePointers, `${pointer}/${index}`));
    return setLikePointers.has(pointer) ? result.sort((left, right) => compareText(JSON.stringify(left), JSON.stringify(right))) : result;
  }
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort(compareText).map((key) => [key, canonicalize(value[key], setLikePointers, `${pointer}/${escapePointer(key)}`)]));
  }
  return value;
}

function canonicalJson(value, setLikePointers = new Set()) {
  return JSON.stringify(canonicalize(value, setLikePointers));
}

function parseArguments(argv) {
  const options = { check: false, toolingDrift: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    const nextPath = () => resolve(argv[++index] ?? "");
    if (argument === "--baseline") options.baseline = nextPath();
    else if (argument === "--candidate") options.candidate = nextPath();
    else if (argument === "--output") options.output = nextPath();
    else if (argument === "--baseline-descriptor") options.baselineDescriptor = nextPath();
    else if (argument === "--contracts") options.baselineContracts = options.candidateContracts = nextPath();
    else if (argument === "--baseline-contracts") options.baselineContracts = nextPath();
    else if (argument === "--candidate-contracts") options.candidateContracts = nextPath();
    else if (argument === "--tooling-drift") options.toolingDrift = true;
    else if (argument === "--check") options.check = true;
    else fail(`unknown argument: ${argument}`);
  }
  options.candidateContracts ??= options.baselineContracts;
  for (const name of ["baseline", "candidate", "output", "baselineDescriptor", "baselineContracts", "candidateContracts"]) {
    if (!options[name]) fail(`missing --${name.replaceAll(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}`);
  }
  if (isWithin(options.baseline, options.output) || isWithin(options.candidate, options.output)) fail("output must not be an input directory or a descendant of one");
  return options;
}

function isWithin(parent, child) {
  const path = relative(parent, child);
  return path === "" || (!path.startsWith(`..${sep}`) && path !== "..");
}

function readJsonFile(path, context) {
  try {
    return { value: JSON.parse(readFileSync(path, "utf8")), bytes: readFileSync(path) };
  } catch (error) {
    fail(`${context}: ${error.message}`);
  }
}

function requireString(value, context) {
  if (typeof value !== "string" || !value) fail(`${context} must be a nonempty string`);
  return value;
}

function requireArray(value, context) {
  if (!Array.isArray(value)) fail(`${context} must be an array`);
  return value;
}

function requireDigest(value, context) {
  if (typeof value !== "string" || !/^[0-9a-f]{64}$/.test(value)) fail(`${context} must be a lowercase SHA-256 digest`);
  return value;
}

function pointerValue(value, pointer, context) {
  if (pointer === "") return value;
  if (typeof pointer !== "string" || !pointer.startsWith("/")) fail(`${context}: invalid JSON pointer ${pointer}`);
  let current = value;
  for (const token of pointer.slice(1).split("/").map((part) => part.replaceAll("~1", "/").replaceAll("~0", "~"))) {
    if (current === null || typeof current !== "object" || !(token in current)) fail(`${context}: missing JSON pointer ${pointer}`);
    current = current[token];
  }
  return current;
}

function optionalPointer(value, pointer) {
  try {
    return pointerValue(value, pointer, "value");
  } catch {
    return undefined;
  }
}

function validateSchema(value, schema, context) {
  if (!schema || typeof schema !== "object" || Array.isArray(schema)) fail(`${context}: invalid schema contract`);
  if (schema.const !== undefined && canonicalJson(value) !== canonicalJson(schema.const)) fail(`${context}: value does not match const`);
  if (schema.enum && !schema.enum.some((candidate) => canonicalJson(candidate) === canonicalJson(value))) fail(`${context}: value is not in enum`);
  const types = Array.isArray(schema.type) ? schema.type : [schema.type];
  const actualType = jsonType(value);
  if (!types.includes(actualType) && !(actualType === "integer" && types.includes("number"))) fail(`${context}: expected ${types.join("|")}, found ${actualType}`);
  if (jsonType(value) === "object") {
    if (!schema.properties || typeof schema.properties !== "object" || Array.isArray(schema.properties)) fail(`${context}: object schema must enumerate properties`);
    if (!Array.isArray(schema.required)) fail(`${context}: object schema must enumerate required properties`);
    if (!("additionalProperties" in schema)) fail(`${context}: object schema must declare additionalProperties`);
    for (const key of schema.required) if (!(key in value)) fail(`${context}: missing required property ${key}`);
    for (const [key, child] of Object.entries(value)) {
      if (schema.properties[key]) validateSchema(child, schema.properties[key], `${context}/${escapePointer(key)}`);
      else if (schema.additionalProperties === false) fail(`${context}: unexpected property ${key}`);
      else if (typeof schema.additionalProperties === "object") validateSchema(child, schema.additionalProperties, `${context}/${escapePointer(key)}`);
    }
  } else if (jsonType(value) === "array") {
    if (!schema.items) fail(`${context}: array schema must declare items`);
    if (schema.minItems !== undefined && value.length < schema.minItems) fail(`${context}: too few items`);
    for (let index = 0; index < value.length; index += 1) validateSchema(value[index], schema.items, `${context}/${index}`);
  } else if (jsonType(value) === "string" && schema.pattern && !(new RegExp(schema.pattern).test(value))) {
    fail(`${context}: string does not match ${schema.pattern}`);
  }
}

function jsonType(value) {
  if (value === null) return "null";
  if (Array.isArray(value)) return "array";
  if (Number.isInteger(value)) return "integer";
  if (typeof value === "number") return "number";
  return typeof value;
}

function validateContractDescriptor(path) {
  const { value: descriptor, bytes } = readJsonFile(path, "artifact contract descriptor");
  if (descriptor.schemaVersion !== artifactContractVersion) fail(`unsupported artifact contract schemaVersion ${descriptor.schemaVersion}`);
  if (!['final-m1', 'component'].includes(descriptor.scope)) fail("contract scope must be final-m1 or component");
  const toolingContracts = requireArray(descriptor.toolingContracts, "toolingContracts");
  const toolingIds = new Set();
  for (const tool of toolingContracts) {
    requireString(tool.id, "tooling contract id");
    if (toolingIds.has(tool.id)) fail(`duplicate tooling contract ${tool.id}`);
    toolingIds.add(tool.id);
    if (!(typeof tool.version === "string" || Number.isSafeInteger(tool.version))) fail(`${tool.id}: invalid tooling version`);
    requireDigest(tool.sha256, `${tool.id} contract digest`);
  }
  validateFullRootSchema(descriptor.manifestSchema, "manifestSchema");
  const artifacts = requireArray(descriptor.artifacts, "artifact contracts");
  const families = new Set();
  for (const [index, contract] of artifacts.entries()) {
    const context = `artifact contract ${index}`;
    if ((typeof contract.name === "string") === (typeof contract.namePattern === "string")) fail(`${context}: specify exactly one of name or namePattern`);
    if (contract.name && basename(contract.name) !== contract.name) fail(`${context}: artifact name must be a basename`);
    if (contract.namePattern) new RegExp(contract.namePattern);
    requireString(contract.family, `${context} family`);
    families.add(contract.family);
    if (!["json", "jsonl", "jsonl-gzip"].includes(contract.format)) fail(`${context}: unsupported format ${contract.format}`);
    if (!toolingIds.has(contract.toolingContractId)) fail(`${context}: unknown toolingContractId ${contract.toolingContractId}`);
    validateFullRootSchema(contract.recordSchema, `${context} recordSchema`);
    if (!contract.artifactMetadata || typeof contract.artifactMetadata !== "object") fail(`${context}: missing artifactMetadata pointers`);
    for (const field of ["rows", "bytes", "sha256"]) requireString(contract.artifactMetadata[field], `${context} artifactMetadata.${field}`);
    for (const [factIndex, factContract] of requireArray(contract.facts, `${context} facts`).entries()) validateFactContract(factContract, `${context} fact ${factIndex}`);
  }
  if (descriptor.scope === "final-m1") {
    for (const family of finalM1Families) if (!families.has(family)) fail(`final-m1 contract is missing required family ${family}`);
    const exportBindingFact = artifacts
      .filter(({ family }) => family === "export")
      .flatMap(({ facts }) => facts)
      .some(({ source }) => source && source.arrayPointer === "/resolvedPublicBindings");
    if (!exportBindingFact) fail("final-m1 export contracts must expand resolvedPublicBindings into provenance-bearing facts");
    const nativeFormats = new Set(artifacts.filter(({ family }) => family === "native-doctest").map(({ format }) => format));
    if (!nativeFormats.has("jsonl-gzip") || !nativeFormats.has("json")) fail("final-m1 native-doctest contracts must cover compressed shards and a JSON summary");
  }
  for (const [index, check] of requireArray(descriptor.countChecks, "countChecks").entries()) {
    requireString(check.manifestPointer, `count check ${index} manifestPointer`);
    requireString(check.artifactPattern, `count check ${index} artifactPattern`);
    new RegExp(check.artifactPattern);
    if (!["rows", "bytes", "facts"].includes(check.measure)) fail(`count check ${index}: unsupported measure ${check.measure}`);
  }
  return { descriptor, bytes, sha256: sha256(bytes), path };
}

function validateFullRootSchema(schema, context) {
  if (!schema || schema.type !== "object" || !schema.properties || !Array.isArray(schema.required) || !("additionalProperties" in schema)) {
    fail(`${context} must be a full object schema with properties, required, and additionalProperties`);
  }
  validateSchemaDefinition(schema, context);
}

function validateSchemaDefinition(schema, context) {
  if (!schema || typeof schema !== "object" || Array.isArray(schema)) fail(`${context}: schema must be an object`);
  const supportedKeywords = new Set(["type", "const", "enum", "properties", "required", "additionalProperties", "items", "minItems", "pattern"]);
  for (const keyword of Object.keys(schema)) if (!supportedKeywords.has(keyword)) fail(`${context}: unsupported schema keyword ${keyword}`);
  const types = Array.isArray(schema.type) ? schema.type : [schema.type];
  if (!types.length || types.some((type) => !["array", "boolean", "integer", "null", "number", "object", "string"].includes(type))) {
    fail(`${context}: schema has invalid type`);
  }
  if (schema.enum !== undefined && (!Array.isArray(schema.enum) || schema.enum.length === 0)) fail(`${context}: enum must be a nonempty array`);
  for (const keyword of ["properties", "required", "additionalProperties"]) {
    if (keyword in schema && !types.includes("object")) fail(`${context}: ${keyword} requires object type`);
  }
  for (const keyword of ["items", "minItems"]) {
    if (keyword in schema && !types.includes("array")) fail(`${context}: ${keyword} requires array type`);
  }
  if ("pattern" in schema) {
    if (!types.includes("string") || typeof schema.pattern !== "string") fail(`${context}: pattern requires string type and value`);
    new RegExp(schema.pattern);
  }
  if ("minItems" in schema && (!Number.isSafeInteger(schema.minItems) || schema.minItems < 0)) fail(`${context}: minItems must be a nonnegative integer`);
  if (types.includes("object")) {
    if (!schema.properties || typeof schema.properties !== "object" || Array.isArray(schema.properties)) fail(`${context}: object schema must enumerate properties`);
    if (!Array.isArray(schema.required) || schema.required.some((key) => typeof key !== "string") || new Set(schema.required).size !== schema.required.length) fail(`${context}: object schema must enumerate unique required property names`);
    if (!(schema.additionalProperties === false || (schema.additionalProperties && typeof schema.additionalProperties === "object" && !Array.isArray(schema.additionalProperties)))) {
      fail(`${context}: additionalProperties must be false or a schema`);
    }
    for (const key of schema.required) if (!(key in schema.properties)) fail(`${context}: required property ${key} has no schema`);
    for (const [key, child] of Object.entries(schema.properties)) validateSchemaDefinition(child, `${context}/properties/${escapePointer(key)}`);
    if (schema.additionalProperties !== false) validateSchemaDefinition(schema.additionalProperties, `${context}/additionalProperties`);
  }
  if (types.includes("array")) {
    if (!schema.items) fail(`${context}: array schema must declare items`);
    validateSchemaDefinition(schema.items, `${context}/items`);
  }
}

function validateFactContract(contract, context) {
  requireString(contract.factType, `${context} factType`);
  if (contract.source !== "row" && !(contract.source && typeof contract.source.arrayPointer === "string")) fail(`${context}: invalid source`);
  if (!contract.identity || typeof contract.identity !== "object") fail(`${context}: missing identity`);
  requireString(contract.identity.prefix, `${context} identity prefix`);
  if (!requireArray(contract.identity.fields, `${context} identity fields`).length) fail(`${context}: identity fields must not be empty`);
  for (const field of contract.identity.fields) {
    if (!['row', 'record'].includes(field.scope)) fail(`${context}: identity scope must be row or record`);
    requireString(field.pointer, `${context} identity pointer`);
  }
  if (contract.payload !== "row" && contract.payload !== "record") fail(`${context}: payload must be row or record`);
  if (contract.where) {
    requireString(contract.where.pointer, `${context} where pointer`);
    if (!("equals" in contract.where)) fail(`${context}: where must declare equals`);
  }
  for (const pointer of contract.setLikeFields ?? []) requireString(pointer, `${context} set-like pointer`);
  for (const field of contract.moveFingerprint ?? []) {
    if (!["row", "record"].includes(field.scope)) fail(`${context}: move-fingerprint scope must be row or record`);
    requireString(field.pointer, `${context} move-fingerprint pointer`);
  }
  for (const mapping of contract.changeClasses ?? []) {
    requireString(mapping.pointerPattern, `${context} change-class pattern`);
    requireString(mapping.class, `${context} change class`);
    new RegExp(mapping.pointerPattern);
  }
}

function validateBaselineDescriptor(path, contracts) {
  const { value: descriptor } = readJsonFile(path, "baseline descriptor");
  if (descriptor.schemaVersion !== baselineDescriptorVersion) fail(`unsupported baseline descriptor schemaVersion ${descriptor.schemaVersion}`);
  requireString(descriptor.sageVersion, "baseline descriptor sageVersion");
  requireString(descriptor.sageCommit, "baseline descriptor sageCommit");
  requireDigest(descriptor.manifestSha256, "baseline descriptor manifestSha256");
  requireDigest(descriptor.contractsSha256, "baseline descriptor contractsSha256");
  requireDigest(descriptor.countsSha256, "baseline descriptor countsSha256");
  requireDigest(descriptor.authoritySha256, "baseline descriptor authoritySha256");
  if (descriptor.contractsSha256 !== contracts.sha256) fail("baseline descriptor does not pin the supplied artifact contracts");
  return descriptor;
}

function matchArtifactContract(name, contracts) {
  const matches = contracts.filter((contract) => contract.name === name || (contract.namePattern && new RegExp(contract.namePattern).test(name)));
  if (matches.length !== 1) fail(`${name}: expected exactly one artifact contract, found ${matches.length}`);
  return matches[0];
}

function artifactMetric(entry, pointer, context) {
  const value = pointerValue(entry, pointer, context);
  if (!Number.isSafeInteger(value) || value < 0) fail(`${context}: expected nonnegative integer at ${pointer}`);
  return value;
}

function loadRecords(path, contract, expectedRows, entry) {
  const compressed = readFileSync(path);
  const uncompressed = contract.format === "jsonl-gzip" ? gunzipSync(compressed) : compressed;
  if (contract.artifactMetadata.uncompressedBytes) {
    const expected = artifactMetric(entry, contract.artifactMetadata.uncompressedBytes, path);
    if (uncompressed.byteLength !== expected) fail(`${path}: uncompressed byte count mismatch`);
  }
  if (contract.artifactMetadata.uncompressedSha256) {
    const expected = requireDigest(pointerValue(entry, contract.artifactMetadata.uncompressedSha256, path), `${path} uncompressed digest`);
    if (sha256(uncompressed) !== expected) fail(`${path}: uncompressed digest mismatch`);
  }
  const text = uncompressed.toString("utf8");
  let records;
  if (contract.format === "json") {
    try { records = [JSON.parse(text)]; } catch (error) { fail(`${path}: ${error.message}`); }
  } else {
    if (text && !text.endsWith("\n")) fail(`${path}: JSONL must end with a newline`);
    const lines = text ? text.slice(0, -1).split("\n") : [];
    records = lines.map((line, index) => {
      try { return JSON.parse(line); } catch (error) { fail(`${path}:${index + 1}: ${error.message}`); }
    });
  }
  if (records.length !== expectedRows) fail(`${path}: expected ${expectedRows} records, found ${records.length}`);
  records.forEach((record, index) => validateSchema(record, contract.recordSchema, `${path} record ${index}`));
  return records;
}

function loadSnapshot(directory, label, contractBundle) {
  const manifestPath = join(directory, "manifest.json");
  if (!existsSync(manifestPath)) fail(`${label}: missing manifest.json`);
  const { value: manifest, bytes: manifestBytes } = readJsonFile(manifestPath, `${label} manifest`);
  validateSchema(manifest, contractBundle.descriptor.manifestSchema, `${label} manifest`);
  const expectedTools = canonicalJson(contractBundle.descriptor.toolingContracts);
  if (canonicalJson(manifest.toolingContracts) !== expectedTools) fail(`${label}: extractor/parser tooling contracts do not match descriptor`);
  const entries = requireArray(manifest.artifacts, `${label} manifest artifacts`);
  const names = new Set();
  const facts = new Map();
  const metrics = new Map();
  const matchedContracts = new Set();
  for (const entry of entries) {
    const name = requireString(entry.name, `${label} artifact name`);
    if (basename(name) !== name) fail(`${label}: artifact name must be a basename`);
    if (names.has(name)) fail(`${label}: duplicate artifact ${name}`);
    names.add(name);
    const contract = matchArtifactContract(name, contractBundle.descriptor.artifacts);
    matchedContracts.add(contract);
    const rows = artifactMetric(entry, contract.artifactMetadata.rows, `${label} ${name}`);
    const bytesExpected = artifactMetric(entry, contract.artifactMetadata.bytes, `${label} ${name}`);
    const digestExpected = requireDigest(pointerValue(entry, contract.artifactMetadata.sha256, `${label} ${name}`), `${label} ${name} digest`);
    const path = join(directory, name);
    if (!existsSync(path)) fail(`${label}: missing ${name}`);
    const artifactBytes = readFileSync(path);
    if (artifactBytes.byteLength !== bytesExpected) fail(`${label}: ${name} byte count mismatch`);
    if (sha256(artifactBytes) !== digestExpected) fail(`${label}: ${name} digest mismatch`);
    const records = loadRecords(path, contract, rows, entry);
    let artifactFacts = 0;
    for (const row of records) {
      for (const factContract of contract.facts) {
        for (const expanded of expandFacts(row, factContract, contract)) {
          const key = `${expanded.factType}\0${expanded.identity}`;
          if (facts.has(key)) fail(`${label}: duplicate identity ${expanded.factType} ${expanded.identity}`);
          facts.set(key, expanded);
          artifactFacts += 1;
        }
      }
    }
    metrics.set(name, { rows, bytes: bytesExpected, facts: artifactFacts });
  }
  for (const contract of contractBundle.descriptor.artifacts) if (!matchedContracts.has(contract)) fail(`${label}: artifact contract matches no manifest artifact`);
  validateCountChecks(manifest, metrics, contractBundle.descriptor.countChecks, label);
  return { manifest, manifestSha256: sha256(manifestBytes), facts, contractSha256: contractBundle.sha256 };
}

function expandFacts(row, contract, artifactContract) {
  if (contract.where && canonicalJson(optionalPointer(row, contract.where.pointer)) !== canonicalJson(contract.where.equals)) return [];
  const records = contract.source === "row" ? [row] : requireArray(pointerValue(row, contract.source.arrayPointer, contract.factType), `${contract.factType} nested records`);
  const baseCounts = new Map();
  return records.map((record) => {
    const fields = contract.identity.fields.map((field) => pointerValue(field.scope === "row" ? row : record, field.pointer, `${contract.factType} identity`));
    if (fields.some((field) => field !== null && !["string", "number", "boolean"].includes(typeof field))) fail(`${contract.factType}: identity fields must be scalar`);
    let identity = `${contract.identity.prefix}:${fields.map((field) => encodeURIComponent(String(field))).join(":")}`;
    if (contract.identity.occurrence) {
      const occurrence = baseCounts.get(identity) ?? 0;
      baseCounts.set(identity, occurrence + 1);
      identity = `${identity}:${occurrence}`;
    }
    const payload = contract.payload === "row" ? row : record;
    const setLikePointers = new Set(contract.setLikeFields ?? artifactContract.setLikeFields ?? []);
    const canonicalPayload = canonicalize(payload, setLikePointers);
    const fingerprintValues = (contract.moveFingerprint ?? []).map((field) => optionalPointer(field.scope === "row" ? row : record, field.pointer));
    const moveFingerprint = fingerprintValues.length && fingerprintValues.every((value) => value !== undefined)
      ? canonicalJson(fingerprintValues)
      : null;
    return {
      factType: contract.factType,
      identity,
      payload: canonicalPayload,
      moveFingerprint,
      changeClassMappings: contract.changeClasses ?? [],
    };
  });
}

function validateCountChecks(manifest, metrics, checks, label) {
  for (const [index, check] of checks.entries()) {
    const regex = new RegExp(check.artifactPattern);
    const matching = [...metrics].filter(([name]) => regex.test(name));
    if (!matching.length) fail(`${label}: count check ${index} matches no artifacts`);
    const actual = matching.reduce((sum, [, value]) => sum + value[check.measure], 0);
    const expected = pointerValue(manifest, check.manifestPointer, `${label} count check ${index}`);
    if (actual !== expected) fail(`${label}: count check ${check.manifestPointer} expected ${expected}, found ${actual}`);
  }
}

function validatePinnedBaseline(snapshot, descriptor) {
  if (snapshot.manifest.sageVersion !== descriptor.sageVersion || snapshot.manifest.sageCommit !== descriptor.sageCommit) fail("baseline source identity does not match descriptor");
  if (snapshot.manifestSha256 !== descriptor.manifestSha256) fail("baseline manifest digest does not match immutable descriptor");
  if (sha256(canonicalJson(snapshot.manifest.counts)) !== descriptor.countsSha256) fail("baseline counts digest does not match immutable descriptor");
  if (sha256(canonicalJson(snapshot.manifest.authority)) !== descriptor.authoritySha256) fail("baseline authority digest does not match immutable descriptor");
}

function escapePointer(value) {
  return value.replaceAll("~", "~0").replaceAll("/", "~1");
}

function changedPointers(before, after, pointer = "") {
  if (canonicalJson(before) === canonicalJson(after)) return [];
  if (Array.isArray(before) && Array.isArray(after)) {
    const result = [];
    for (let index = 0; index < Math.max(before.length, after.length); index += 1) {
      if (index >= before.length || index >= after.length) result.push(`${pointer}/${index}`);
      else result.push(...changedPointers(before[index], after[index], `${pointer}/${index}`));
    }
    return result;
  }
  if (before !== null && after !== null && typeof before === "object" && typeof after === "object" && !Array.isArray(before) && !Array.isArray(after)) {
    const result = [];
    for (const key of [...new Set([...Object.keys(before), ...Object.keys(after)])].sort(compareText)) {
      const child = `${pointer}/${escapePointer(key)}`;
      if (!(key in before) || !(key in after)) result.push(child);
      else result.push(...changedPointers(before[key], after[key], child));
    }
    return result;
  }
  return [pointer];
}

function classifyChanges(pointers, mappings) {
  const defaults = [
    { pointerPattern: String.raw`/(?:line|endLine|groupStartLine|firstPromptLine|lastPromptLine)$`, class: "location-only" },
    { pointerPattern: String.raw`/(?:classification|extension|kind)$`, class: "classification" },
    { pointerPattern: String.raw`/(?:dependencyDeclarations|dependencyNames|dependenciesText)(?:/|$)`, class: "dependency" },
    { pointerPattern: String.raw`/(?:resolvedPublicBindings|resolvedStarImports|origin|starImportPath|sourceModule|sourceName)(?:/|$)`, class: "provenance" },
    { pointerPattern: String.raw`/(?:sha256|sourceSha256|bytes|promptCount|continuationCount)(?:/|$)`, class: "content" },
  ];
  const classes = new Set();
  for (const pointer of pointers) {
    const mapping = [...mappings, ...defaults].find(({ pointerPattern }) => new RegExp(pointerPattern).test(pointer));
    classes.add(mapping?.class ?? "metadata");
  }
  if (classes.size > 1) classes.delete("location-only");
  return [...classes].sort(compareText);
}

function compareSnapshots(baseline, candidate) {
  const keys = [...new Set([...baseline.facts.keys(), ...candidate.facts.keys()])].sort(compareText);
  const changes = [];
  const totals = new Map();
  const removed = new Map();
  const added = new Map();
  const total = (type) => {
    if (!totals.has(type)) totals.set(type, { baseline: 0, candidate: 0, unchanged: 0, added: 0, removed: 0, modified: 0 });
    return totals.get(type);
  };
  for (const value of baseline.facts.values()) total(value.factType).baseline += 1;
  for (const value of candidate.facts.values()) total(value.factType).candidate += 1;
  for (const key of keys) {
    const before = baseline.facts.get(key);
    const after = candidate.facts.get(key);
    const current = before ?? after;
    const counts = total(current.factType);
    if (!before) {
      counts.added += 1;
      changes.push(changeRecord(current, "added", null, after.payload, []));
      collectFingerprint(added, after);
    } else if (!after) {
      counts.removed += 1;
      changes.push(changeRecord(current, "removed", before.payload, null, []));
      collectFingerprint(removed, before);
    } else if (canonicalJson(before.payload) === canonicalJson(after.payload)) counts.unchanged += 1;
    else {
      counts.modified += 1;
      const pointers = changedPointers(before.payload, after.payload).sort(compareText);
      changes.push(changeRecord(after, "modified", before.payload, after.payload, pointers));
    }
  }
  changes.sort((left, right) => compareText(`${left.factType}\0${left.identity}\0${left.change}`, `${right.factType}\0${right.identity}\0${right.change}`));
  return { changes, moveHints: makeMoveHints(removed, added), totals: Object.fromEntries([...totals].sort(([left], [right]) => compareText(left, right))) };
}

function changeRecord(fact, change, before, after, pointers) {
  return { factType: fact.factType, identity: fact.identity, change, changeClasses: change === "modified" ? classifyChanges(pointers, fact.changeClassMappings) : [], changedFields: pointers, before, after };
}

function collectFingerprint(index, fact) {
  if (!fact.moveFingerprint) return;
  const key = `${fact.factType}\0${fact.moveFingerprint}`;
  const values = index.get(key) ?? [];
  values.push(fact.identity);
  index.set(key, values);
}

function makeMoveHints(removed, added) {
  return [...removed.keys()].filter((key) => added.has(key)).sort(compareText).map((key) => {
    const [factType, fingerprint] = key.split("\0");
    const removedIdentities = removed.get(key).sort(compareText);
    const addedIdentities = added.get(key).sort(compareText);
    return { factType, authoritative: false, rule: "exact-contract-fingerprint-v1", ambiguous: removedIdentities.length !== 1 || addedIdentities.length !== 1, fingerprint: sha256(fingerprint), removedIdentities, addedIdentities };
  });
}

function jsonLines(values) {
  return values.map((value) => `${canonicalJson(value)}\n`).join("");
}

function buildOutputs(baseline, candidate, comparison, comparisonKind) {
  const changes = jsonLines(comparison.changes);
  const moveHints = jsonLines(comparison.moveHints);
  const artifacts = [
    { name: "changes.jsonl", rows: comparison.changes.length, bytes: Buffer.byteLength(changes), sha256: sha256(changes) },
    { name: "move-hints.jsonl", rows: comparison.moveHints.length, bytes: Buffer.byteLength(moveHints), sha256: sha256(moveHints) },
  ];
  const manifest = {
    schemaVersion: 2,
    comparatorVersion,
    comparisonKind,
    baseline: snapshotDescription(baseline),
    candidate: snapshotDescription(candidate),
    totals: comparison.totals,
    artifacts,
  };
  return new Map([["changes.jsonl", changes], ["move-hints.jsonl", moveHints], ["manifest.json", `${JSON.stringify(manifest, null, 2)}\n`]]);
}

function snapshotDescription(snapshot) {
  return { sageVersion: snapshot.manifest.sageVersion, sageCommit: snapshot.manifest.sageCommit, manifestSha256: snapshot.manifestSha256, taxonomySha256: snapshot.manifest.taxonomySha256, artifactContractsSha256: snapshot.contractSha256, toolingContracts: snapshot.manifest.toolingContracts };
}

function writeOrCheck(outputs, output, check) {
  if (check) {
    for (const [name, expected] of outputs) {
      const path = join(output, name);
      if (!existsSync(path)) fail(`missing comparison artifact ${path}`);
      if (readFileSync(path, "utf8") !== expected) fail(`comparison artifact drift: ${path}`);
    }
    process.stdout.write(`M1 drift check passed: ${outputs.size} deterministic artifacts at ${output}\n`);
    return;
  }
  mkdirSync(output, { recursive: true });
  for (const [name, content] of outputs) writeFileSync(join(output, name), content, { encoding: "utf8", flag: "w" });
  process.stdout.write(`Wrote ${outputs.size} deterministic M1 drift artifacts to ${output}\n`);
}

function main() {
  const options = parseArguments(process.argv.slice(2));
  const baselineContracts = validateContractDescriptor(options.baselineContracts);
  const candidateContracts = validateContractDescriptor(options.candidateContracts);
  const baselineDescriptor = validateBaselineDescriptor(options.baselineDescriptor, baselineContracts);
  if (!options.toolingDrift && baselineContracts.sha256 !== candidateContracts.sha256) fail("artifact/tooling contracts differ; use --tooling-drift for an explicit tooling comparison");
  const baseline = loadSnapshot(options.baseline, "baseline", baselineContracts);
  const candidate = loadSnapshot(options.candidate, "candidate", candidateContracts);
  validatePinnedBaseline(baseline, baselineDescriptor);
  if (!options.toolingDrift && baseline.manifest.taxonomySha256 !== candidate.manifest.taxonomySha256) {
    fail("taxonomy contracts differ; use --tooling-drift for an explicit tooling comparison");
  }
  if (options.toolingDrift) {
    if (baselineContracts.sha256 === candidateContracts.sha256
        && baseline.manifest.taxonomySha256 === candidate.manifest.taxonomySha256) {
      fail("--tooling-drift requires distinct artifact, extractor/parser, or taxonomy contracts");
    }
    if (baseline.manifest.sageVersion !== candidate.manifest.sageVersion || baseline.manifest.sageCommit !== candidate.manifest.sageCommit) fail("tooling drift must compare the same upstream source identity");
  }
  const comparison = compareSnapshots(baseline, candidate);
  const sameSource = baseline.manifest.sageVersion === candidate.manifest.sageVersion && baseline.manifest.sageCommit === candidate.manifest.sageCommit;
  const comparisonKind = options.toolingDrift ? "toolingDrift" : sameSource ? "selfCheck" : "releaseDrift";
  writeOrCheck(buildOutputs(baseline, candidate, comparison, comparisonKind), options.output, options.check);
}

main();

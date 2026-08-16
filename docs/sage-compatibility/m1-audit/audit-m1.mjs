#!/usr/bin/env node

import { createHash } from "node:crypto";
import {
  existsSync,
  mkdirSync,
  readFileSync,
  readdirSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { basename, dirname, join, relative, resolve, sep } from "node:path";
import { gunzipSync } from "node:zlib";

const toolVersion = 2;
const outputNames = [
  "audit-sample.jsonl",
  "audit-judgments.jsonl",
  "audit-summary.json",
  "audit-receipt.json",
  "audit-failures.jsonl",
];

function fail(message) {
  throw new Error(message);
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(Object.keys(value).sort(compareText).map((key) => [key, canonical(value[key])]));
  }
  return value;
}

function canonicalJson(value) {
  return JSON.stringify(canonical(value));
}

function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function compareUtf8Bytes(left, right) {
  return Buffer.compare(Buffer.from(left, "utf8"), Buffer.from(right, "utf8"));
}

function readJson(path, context = path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch (error) {
    fail(`${context}: ${error.message}`);
  }
}

function jsonLines(rows) {
  return rows.map((row) => `${canonicalJson(row)}\n`).join("");
}

function writeJson(path, value) {
  writeFileSync(path, `${JSON.stringify(canonical(value), null, 2)}\n`);
}

function parseJsonLines(bytes, context) {
  const text = bytes.toString("utf8");
  const lines = text.split(/\r?\n/);
  const rows = [];
  for (let index = 0; index < lines.length; index += 1) {
    if (!lines[index].trim()) continue;
    try {
      rows.push(JSON.parse(lines[index]));
    } catch (error) {
      fail(`${context}:${index + 1}: ${error.message}`);
    }
  }
  return rows;
}

function pointer(value, path, context) {
  if (path === "") return value;
  if (typeof path !== "string" || !path.startsWith("/")) fail(`${context}: invalid JSON pointer ${path}`);
  let current = value;
  for (const encoded of path.slice(1).split("/")) {
    const key = encoded.replaceAll("~1", "/").replaceAll("~0", "~");
    if (current === null || typeof current !== "object" || !(key in current)) {
      fail(`${context}: missing JSON pointer ${path}`);
    }
    current = current[key];
  }
  return current;
}

function optionalPointer(value, path) {
  if (path === "") return { found: true, value };
  let current = value;
  for (const encoded of path.slice(1).split("/")) {
    const key = encoded.replaceAll("~1", "/").replaceAll("~0", "~");
    if (current === null || typeof current !== "object" || !(key in current)) return { found: false };
    current = current[key];
  }
  return { found: true, value: current };
}

function parseArguments(argv) {
  const options = {};
  const command = argv.shift();
  if (!["plan", "finalize"].includes(command)) {
    fail("usage: audit-m1.mjs plan|finalize --plan FILE --adapters FILE --snapshot DIR --output DIR --round-id ID [--judgments FILE]");
  }
  options.command = command;
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    const next = () => resolve(argv[++index] ?? "");
    if (argument === "--plan") options.plan = next();
    else if (argument === "--adapters") options.adapters = next();
    else if (argument === "--snapshot") options.snapshot = next();
    else if (argument === "--output") options.output = next();
    else if (argument === "--round-id") options.roundId = argv[++index];
    else if (argument === "--judgments") options.judgments = next();
    else if (argument === "--created-at") options.createdAt = argv[++index];
    else fail(`unknown argument: ${argument}`);
  }
  for (const field of ["plan", "adapters", "snapshot", "output", "roundId", "createdAt"]) {
    if (!options[field]) fail(`missing --${field.replaceAll(/[A-Z]/g, (x) => `-${x.toLowerCase()}`)}`);
  }
  if (command === "finalize" && !options.judgments) fail("finalize requires --judgments");
  if (Number.isNaN(Date.parse(options.createdAt)) || new Date(options.createdAt).toISOString() !== options.createdAt) {
    fail("--created-at must be a canonical ISO-8601 UTC timestamp so receipts are reproducible");
  }
  if (isWithin(options.snapshot, options.output)) fail("output must not be the snapshot or its descendant");
  return options;
}

function isWithin(parent, child) {
  const path = relative(parent, child);
  return path === "" || (path !== ".." && !path.startsWith(`..${sep}`));
}

function requireObject(value, context) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) fail(`${context} must be an object`);
  return value;
}

function requireArray(value, context) {
  if (!Array.isArray(value)) fail(`${context} must be an array`);
  return value;
}

function requireString(value, context) {
  if (typeof value !== "string" || value.length === 0) fail(`${context} must be a nonempty string`);
  return value;
}

function requireDigest(value, context) {
  if (typeof value !== "string" || !/^[0-9a-f]{64}$/.test(value)) fail(`${context} must be a lowercase SHA-256 digest`);
  return value;
}

function requireCommit(value, context) {
  if (typeof value !== "string" || !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(value)) fail(`${context} must be a full lowercase Git object ID`);
  return value;
}

function validatePlan(plan) {
  requireObject(plan, "audit plan");
  if (plan.schemaVersion !== 1) fail(`unsupported audit plan schemaVersion ${plan.schemaVersion}`);
  requireString(plan.planId, "audit plan planId");
  requireCommit(plan.target?.sageCommit, "audit plan target.sageCommit");
  const sample = requireObject(plan.sample, "audit plan sample");
  if (!(sample.familywiseConfidence > 0 && sample.familywiseConfidence < 1)) fail("invalid familywise confidence");
  if (!Number.isSafeInteger(sample.populations) || sample.populations < 1) fail("invalid Bonferroni population count");
  if (!(sample.bonferroniAlphaPerPopulation > 0 && sample.bonferroniAlphaPerPopulation < 1)) fail("invalid per-population alpha");
  const derivedAlpha = (1 - sample.familywiseConfidence) / sample.populations;
  if (Math.abs(derivedAlpha - sample.bonferroniAlphaPerPopulation) > 1e-15) fail("Bonferroni alpha is inconsistent with confidence and population count");
  if (!Number.isSafeInteger(sample.maximumRecordsPerNonCensusPopulation) || sample.maximumRecordsPerNonCensusPopulation < 1) {
    fail("invalid maximum sample count");
  }
  const censusPopulations = requireArray(sample.censusPopulations, "audit plan censusPopulations");
  const samplePopulations = requireArray(sample.samplePopulations, "audit plan samplePopulations");
  const populationIds = [...censusPopulations, ...samplePopulations];
  for (const id of populationIds) requireString(id, "audit plan population id");
  if (new Set(populationIds).size !== populationIds.length) fail("audit plan population IDs must be unique across census and sample lists");
  if (sample.populations !== populationIds.length) fail("Bonferroni population count does not match the planned population IDs");
  sample.materialErrorThreshold = acceptanceThreshold(sample.materialErrorAcceptance, "materialErrorAcceptance");
  sample.minorFieldErrorThreshold = acceptanceThreshold(sample.minorFieldErrorAcceptance, "minorFieldErrorAcceptance");
  if (!(sample.materialErrorThreshold < sample.minorFieldErrorThreshold)) fail("material threshold must be stricter than minor threshold");
  const expectedZeroBound = clopperPearsonUpper(0, sample.maximumRecordsPerNonCensusPopulation, sample.bonferroniAlphaPerPopulation);
  if (Math.abs(expectedZeroBound - sample.zeroDefectMaterialUpperBoundAt505) > 1e-7) fail("recorded zero-defect bound is inconsistent with the exact plan parameters");
  return plan;
}

function acceptanceThreshold(value, context) {
  requireString(value, context);
  const match = value.match(/\bbelow\s+(0(?:\.\d+)?)\b/);
  if (!match) fail(`${context} must encode a numeric strict upper threshold`);
  const threshold = Number(match[1]);
  if (!(threshold > 0 && threshold < 1)) fail(`${context}: invalid threshold`);
  return threshold;
}

function validateAdapters(adapters, plan) {
  requireObject(adapters, "adapter descriptor");
  if (adapters.schemaVersion !== 1) fail(`unsupported adapter schemaVersion ${adapters.schemaVersion}`);
  if (adapters.planId !== plan.planId) fail("adapter planId does not match the audit plan");
  const populations = requireArray(adapters.populations, "adapter populations");
  const ids = new Set();
  const censusIds = new Set(plan.sample.censusPopulations);
  const sampleIds = new Set(plan.sample.samplePopulations);
  const plannedIds = new Set([...censusIds, ...sampleIds]);
  for (const population of populations) {
    requireString(population.id, "population id");
    if (ids.has(population.id)) fail(`duplicate population adapter ${population.id}`);
    ids.add(population.id);
    if (!plannedIds.has(population.id)) fail(`unplanned population adapter ${population.id}`);
    if (!["census", "sample"].includes(population.selection)) fail(`${population.id}: selection must be census or sample`);
    if (censusIds.has(population.id) !== (population.selection === "census")) fail(`${population.id}: selection disagrees with the audit plan`);
    validateSource(population.source, `${population.id} source`);
    if (!["authoritative", "preliminary", "pending"].includes(population.authority)) fail(`${population.id}: invalid authority`);
    requireString(population.authorityScope, `${population.id}: authorityScope`);
    if (population.authority === "authoritative" && population.source.expectedRecords === undefined) {
      fail(`${population.id}: authoritative source requires expectedRecords`);
    }
    if (population.authority === "authoritative" && population.source.expectedRecords < 1) {
      fail(`${population.id}: authoritative population must be nonempty`);
    }
  }
  for (const id of [...plan.sample.censusPopulations, ...plan.sample.samplePopulations]) {
    if (!ids.has(id)) fail(`missing adapter for planned population ${id}`);
  }
  if (adapters.manifest?.verifyAllArtifacts !== true) fail("adapter must verify every manifest artifact");
  const requiredFrames = new Map(requireArray(plan.exactFrameReconciliations, "audit plan exactFrameReconciliations").map((frame) => [frame.id, frame]));
  const frameIds = new Set();
  for (const reconciliation of requireArray(adapters.frameReconciliations, "frameReconciliations")) {
    requireString(reconciliation.id, "reconciliation id");
    if (frameIds.has(reconciliation.id)) fail(`duplicate frame reconciliation ${reconciliation.id}`);
    frameIds.add(reconciliation.id);
    if (!requiredFrames.has(reconciliation.id)) fail(`unplanned frame reconciliation ${reconciliation.id}`);
    if (reconciliation.status === "pending") {
      requireString(reconciliation.reason, `${reconciliation.id} pending reason`);
      continue;
    }
    if (reconciliation.status !== undefined && reconciliation.status !== "ready") fail(`${reconciliation.id}: invalid reconciliation status`);
    if (reconciliation.contractAcceptance !== requiredFrames.get(reconciliation.id).acceptance) {
      fail(`${reconciliation.id}: adapter acceptance contract does not exactly match the audit plan`);
    }
    validateSource(reconciliation.generated, `${reconciliation.id} generated frame`);
    validateSource(reconciliation.independent, `${reconciliation.id} independent frame`);
    if (reconciliation.generated.expectedRecords === undefined || reconciliation.independent.expectedRecords === undefined) {
      fail(`${reconciliation.id}: ready frame sources require expectedRecords`);
    }
    if (reconciliation.generated.expectedRecords < 1 || reconciliation.independent.expectedRecords < 1) {
      fail(`${reconciliation.id}: ready frame sources must be nonempty`);
    }
    const generatedArtifacts = new Set(sourceArtifacts(reconciliation.generated));
    if (sourceArtifacts(reconciliation.independent).some((name) => generatedArtifacts.has(name))) {
      fail(`${reconciliation.id}: generated and independent frame artifacts must be disjoint`);
    }
    const comparison = requireObject(reconciliation.comparison, `${reconciliation.id} comparison`);
    if (comparison.mode !== "identity-and-selected-payload") fail(`${reconciliation.id}: unsupported comparison mode`);
    const payloadFields = requireArray(comparison.payloadFields, `${reconciliation.id} payloadFields`);
    if (!payloadFields.length) fail(`${reconciliation.id}: payloadFields must not be empty`);
    for (const field of payloadFields) {
      if (!["row", "record"].includes(field.scope)) fail(`${reconciliation.id}: invalid payload field scope`);
      requireString(field.pointer, `${reconciliation.id} payload pointer`);
    }
    const allowed = requireArray(reconciliation.allowedReasonCodes, `${reconciliation.id} allowedReasonCodes`);
    if (new Set(allowed).size !== allowed.length) fail(`${reconciliation.id}: duplicate allowed reason code`);
    for (const code of allowed) requireString(code, `${reconciliation.id} allowed reason code`);
    const reasonsByKind = requireObject(reconciliation.allowedReasonCodesByDifferenceKind, `${reconciliation.id} allowedReasonCodesByDifferenceKind`);
    for (const kind of Object.keys(reasonsByKind)) {
      if (!["addition", "omission", "payload-mismatch"].includes(kind)) fail(`${reconciliation.id}: unsupported explainable difference kind ${kind}`);
      const codes = requireArray(reasonsByKind[kind], `${reconciliation.id} ${kind} reason codes`);
      if (new Set(codes).size !== codes.length) fail(`${reconciliation.id}: duplicate ${kind} reason code`);
      for (const code of codes) if (!allowed.includes(code)) fail(`${reconciliation.id}: ${kind} reason code is not in allowedReasonCodes: ${code}`);
    }
    if (reconciliation.predeclaredTypedDifferences !== undefined) {
      const typed = requireObject(reconciliation.predeclaredTypedDifferences, `${reconciliation.id} predeclaredTypedDifferences`);
      if (!Number.isSafeInteger(typed.expectedRecords) || typed.expectedRecords < 1) {
        fail(`${reconciliation.id}: predeclared typed differences require a positive expectedRecords`);
      }
      if (typed.differenceKind !== "omission") {
        fail(`${reconciliation.id}: predeclared typed differences currently require omission differences from the independent frame`);
      }
      requireString(typed.independentRecordPointer, `${reconciliation.id} predeclared typed difference pointer`);
      requireString(typed.authorityScope, `${reconciliation.id} predeclared typed difference authorityScope`);
      const reasonCodeCounts = requireObject(typed.reasonCodeCounts, `${reconciliation.id} predeclared typed difference reasonCodeCounts`);
      const acceptanceClasses = requireObject(typed.acceptanceClasses, `${reconciliation.id} predeclared typed difference acceptanceClasses`);
      const declaredCodes = Object.keys(reasonCodeCounts);
      if (!declaredCodes.length) fail(`${reconciliation.id}: predeclared typed differences require reason-code counts`);
      let declaredTotal = 0;
      for (const code of declaredCodes) {
        if (!reasonsByKind[typed.differenceKind]?.includes(code)) {
          fail(`${reconciliation.id}: typed difference reason code is not allowed for ${typed.differenceKind}: ${code}`);
        }
        const count = reasonCodeCounts[code];
        if (!Number.isSafeInteger(count) || count < 1) fail(`${reconciliation.id}: invalid typed difference count for ${code}`);
        declaredTotal += count;
        requireString(acceptanceClasses[code], `${reconciliation.id} typed difference acceptance class for ${code}`);
      }
      if (Object.keys(acceptanceClasses).some((code) => !Object.hasOwn(reasonCodeCounts, code))) {
        fail(`${reconciliation.id}: typed difference acceptance class has no reason-code count`);
      }
      if (declaredTotal !== typed.expectedRecords) {
        fail(`${reconciliation.id}: typed difference reason-code counts do not sum to expectedRecords`);
      }
    }
  }
  for (const id of requiredFrames.keys()) if (!frameIds.has(id)) fail(`missing required frame reconciliation ${id}`);
  const reviewableIds = new Set([...plannedIds, ...requiredFrames.keys()]);
  const reviewerIds = new Set();
  adapters.reviewerById = new Map();
  for (const reviewer of requireArray(adapters.reviewers, "reviewers")) {
    const id = requireString(reviewer.id, "reviewer id");
    if (reviewerIds.has(id)) fail(`duplicate reviewer ${id}`);
    reviewerIds.add(id);
    const excluded = requireArray(reviewer.excludedPopulationIds, `${id} excludedPopulationIds`);
    if (new Set(excluded).size !== excluded.length) fail(`${id}: duplicate excluded population`);
    for (const populationId of excluded) {
      requireString(populationId, `${id} excluded population`);
      if (!reviewableIds.has(populationId)) fail(`${id}: exclusion references unknown population ${populationId}`);
    }
    adapters.reviewerById.set(id, new Set(excluded));
  }
  if (!reviewerIds.size) fail("at least one predeclared reviewer is required");
  const supplementIds = new Set();
  const actualStrata = new Set();
  for (const supplement of requireArray(adapters.riskSupplements ?? [], "riskSupplements")) {
    if (!ids.has(supplement.populationId)) fail(`risk supplement references unknown population ${supplement.populationId}`);
    if (supplementIds.has(supplement.populationId)) fail(`duplicate risk supplement ${supplement.populationId}`);
    supplementIds.add(supplement.populationId);
    for (const stratum of requireArray(supplement.strata, `${supplement.populationId} strata`)) {
      requireString(stratum.id, "stratum id");
      const locator = `${supplement.populationId}/${stratum.id}`;
      if (actualStrata.has(locator)) fail(`duplicate risk stratum ${locator}`);
      actualStrata.add(locator);
      if (stratum.scope !== undefined && !["row", "record"].includes(stratum.scope)) fail(`${stratum.id}: invalid scope`);
      requireString(stratum.pointer, `${stratum.id} pointer`);
    }
  }
  const promisedStrata = requireArray(plan.riskSupplements?.strata, "audit plan risk supplement strata");
  const promisedSet = new Set(promisedStrata);
  if (promisedSet.size !== promisedStrata.length) fail("audit plan risk supplement strata must be unique");
  const coveredPromises = new Set();
  const mappedActual = new Set();
  adapters.pendingRiskCoverage = [];
  for (const coverage of requireArray(adapters.riskStrataCoverage, "riskStrataCoverage")) {
    const promise = requireString(coverage.planStratum, "risk coverage planStratum");
    if (!promisedSet.has(promise)) fail(`risk coverage references unknown plan stratum: ${promise}`);
    if (coveredPromises.has(promise)) fail(`duplicate risk coverage for plan stratum: ${promise}`);
    coveredPromises.add(promise);
    const mappings = requireArray(coverage.mappings ?? [], `${promise} mappings`);
    for (const mapping of mappings) {
      const populationId = requireString(mapping.populationId, `${promise} mapping populationId`);
      const stratumId = requireString(mapping.stratumId, `${promise} mapping stratumId`);
      const locator = `${populationId}/${stratumId}`;
      if (!actualStrata.has(locator)) fail(`${promise}: mapping references unknown risk stratum ${locator}`);
      mappedActual.add(locator);
    }
    if (coverage.status === "pending") {
      requireString(coverage.reason, `${promise} pending reason`);
      adapters.pendingRiskCoverage.push({ planStratum: promise, reason: coverage.reason });
      continue;
    }
    if (coverage.status !== "ready") fail(`${promise}: invalid risk coverage status`);
    if (!mappings.length) fail(`${promise}: ready risk coverage requires mappings`);
  }
  for (const promise of promisedStrata) if (!coveredPromises.has(promise)) fail(`missing risk coverage for plan stratum: ${promise}`);
  for (const locator of actualStrata) if (!mappedActual.has(locator)) fail(`risk stratum is not mapped to the audit plan: ${locator}`);
  return adapters;
}

function validateSource(source, context) {
  requireObject(source, context);
  const hasArtifact = Object.hasOwn(source, "artifact");
  const hasArtifacts = Object.hasOwn(source, "artifacts");
  if (hasArtifact === hasArtifacts) fail(`${context} must declare exactly one of artifact or artifacts`);
  if (hasArtifact) {
    validateArtifactName(source.artifact, `${context}.artifact`);
  } else {
    const artifacts = requireArray(source.artifacts, `${context}.artifacts`);
    if (!artifacts.length) fail(`${context}.artifacts must not be empty`);
    const seen = new Set();
    for (let index = 0; index < artifacts.length; index += 1) {
      const name = validateArtifactName(artifacts[index], `${context}.artifacts[${index}]`);
      if (seen.has(name)) fail(`${context}.artifacts contains duplicate artifact ${name}`);
      seen.add(name);
      if (index > 0 && compareUtf8Bytes(artifacts[index - 1], name) >= 0) {
        fail(`${context}.artifacts must be in strictly increasing canonical order`);
      }
    }
  }
  if (source.arrayPointer !== undefined) requireString(source.arrayPointer, `${context}.arrayPointer`);
  if (source.expectedRecords !== undefined && (!Number.isSafeInteger(source.expectedRecords) || source.expectedRecords < 0)) {
    fail(`${context}.expectedRecords must be a nonnegative safe integer`);
  }
  const identity = requireObject(source.identity, `${context}.identity`);
  requireString(identity.prefix, `${context}.identity.prefix`);
  const fields = requireArray(identity.fields, `${context}.identity.fields`);
  if (!fields.length) fail(`${context}.identity.fields must not be empty`);
  for (const field of fields) {
    if (!["row", "record"].includes(field.scope)) fail(`${context}: identity scope must be row or record`);
    requireString(field.pointer, `${context}: identity pointer`);
  }
}

function validateArtifactName(value, context) {
  const name = requireString(value, context);
  const parts = name.split("/");
  if (name.includes("\\") || parts.some((part) => !part || part === "." || part === "..") || !isWithin("/snapshot", resolve("/snapshot", name))) {
    fail(`${context}: unsafe artifact path`);
  }
  return name;
}

function sourceArtifacts(source) {
  return source.artifacts ?? [source.artifact];
}

function loadSnapshot(snapshot, adapters, plan) {
  const manifestPath = join(snapshot, adapters.manifest.file ?? "manifest.json");
  const manifestBytes = readFileSync(manifestPath);
  const manifest = JSON.parse(manifestBytes.toString("utf8"));
  if (manifest.schemaVersion !== adapters.manifest.schemaVersion) fail("manifest schemaVersion violates adapter contract");
  if (manifest.generatorVersion !== adapters.manifest.generatorVersion) fail("manifest generatorVersion violates adapter contract");
  if (manifest.sageCommit !== plan.target.sageCommit) fail("manifest Sage commit does not match audit target");
  const entries = new Map();
  for (const entry of requireArray(manifest.artifacts, "manifest artifacts")) {
    validateArtifactName(entry.name, "manifest artifact name");
    if (entries.has(entry.name)) fail(`duplicate manifest artifact ${entry.name}`);
    requireDigest(entry.sha256, `${entry.name} digest`);
    if (!Number.isSafeInteger(entry.bytes) || entry.bytes < 0) fail(`${entry.name}: invalid byte count`);
    if (!Number.isSafeInteger(entry.rows) || entry.rows < 0) fail(`${entry.name}: invalid row count`);
    entries.set(entry.name, entry);
  }
  const contracts = new Map();
  for (const contract of requireArray(adapters.artifactContracts, "artifactContracts")) {
    validateArtifactName(contract.name, "artifact contract name");
    if (contracts.has(contract.name)) fail(`duplicate artifact contract ${contract.name}`);
    if (!["json", "jsonl", "jsonl-gzip"].includes(contract.format)) fail(`${contract.name}: unsupported format`);
    contracts.set(contract.name, contract);
    if (!entries.has(contract.name) && contract.required !== false) fail(`manifest is missing contracted artifact ${contract.name}`);
  }
  const cache = new Map();
  const namesToVerify = adapters.manifest.verifyAllArtifacts ? [...entries.keys()] : [...contracts.keys()].filter((name) => entries.has(name));
  for (const name of namesToVerify) {
    const entry = entries.get(name);
    const path = resolve(snapshot, name);
    if (!isWithin(snapshot, path)) fail(`unsafe artifact path ${name}`);
    const bytes = readFileSync(path);
    if (bytes.byteLength !== entry.bytes) fail(`${name}: byte count does not match manifest`);
    if (sha256(bytes) !== entry.sha256) fail(`${name}: SHA-256 does not match manifest`);
    const contract = contracts.get(name);
    if (contract && contract.format.startsWith("jsonl")) {
      const decoded = contract.format === "jsonl-gzip" ? decodeGzipArtifact(bytes, entry, name) : bytes;
      const rows = parseJsonLines(decoded, name);
      if (rows.length !== entry.rows) fail(`${name}: row count does not match manifest`);
      cache.set(name, rows);
    } else if (contract) {
      cache.set(name, JSON.parse(bytes.toString("utf8")));
    }
  }
  return { manifest, manifestBytes, manifestSha256: sha256(manifestBytes), entries, contracts, cache, snapshot };
}

function artifactValue(loaded, name) {
  if (loaded.cache.has(name)) return loaded.cache.get(name);
  const entry = loaded.entries.get(name);
  const contract = loaded.contracts.get(name);
  if (!entry) fail(`artifact not present in manifest: ${name}`);
  if (!contract) fail(`artifact has no versioned adapter contract: ${name}`);
  const bytes = readFileSync(join(loaded.snapshot, name));
  const value = contract.format === "jsonl" ? parseJsonLines(bytes, name)
    : contract.format === "jsonl-gzip" ? parseJsonLines(decodeGzipArtifact(bytes, entry, name), name)
      : JSON.parse(bytes.toString("utf8"));
  loaded.cache.set(name, value);
  return value;
}

function decodeGzipArtifact(bytes, entry, name) {
  requireDigest(entry.uncompressedSha256, `${name} uncompressed digest`);
  if (!Number.isSafeInteger(entry.uncompressedBytes) || entry.uncompressedBytes < 0) {
    fail(`${name}: invalid uncompressed byte count`);
  }
  let decoded;
  try {
    decoded = gunzipSync(bytes);
  } catch (error) {
    fail(`${name}: invalid gzip payload: ${error.message}`);
  }
  if (decoded.byteLength !== entry.uncompressedBytes) fail(`${name}: uncompressed byte count does not match manifest`);
  if (sha256(decoded) !== entry.uncompressedSha256) fail(`${name}: uncompressed SHA-256 does not match manifest`);
  return decoded;
}

function extractItems(source, loaded, populationId) {
  const items = [];
  for (const artifact of sourceArtifacts(source)) {
    const value = artifactValue(loaded, artifact);
    const rows = Array.isArray(value) ? value : [value];
    for (let rowIndex = 0; rowIndex < rows.length; rowIndex += 1) {
      const row = rows[rowIndex];
      const records = source.arrayPointer === undefined ? [row] : pointer(row, source.arrayPointer, `${artifact}:${rowIndex + 1}`);
      if (!Array.isArray(records)) fail(`${artifact}:${rowIndex + 1}: arrayPointer did not select an array`);
      for (let recordIndex = 0; recordIndex < records.length; recordIndex += 1) {
        const record = records[recordIndex];
        const values = source.identity.fields.map((field) => pointer(
          field.scope === "row" ? row : record,
          field.pointer,
          `${populationId}:${artifact}:${rowIndex + 1}:${recordIndex}`,
        ));
        const canonicalItemId = `${source.identity.prefix}:${values.map((item) => canonicalJson(item)).join(":")}`;
        const item = source.payload === "row" ? row : record;
        items.push({
          canonicalItemId,
          item,
          itemSha256: sha256(canonicalJson(item)),
          locator: { artifact, row: rowIndex + 1, record: recordIndex },
          row,
          record,
        });
      }
    }
  }
  const seen = new Map();
  const duplicates = [];
  for (const item of items) {
    const previous = seen.get(item.canonicalItemId);
    if (previous) duplicates.push({ canonicalItemId: item.canonicalItemId, locators: [previous.locator, item.locator] });
    else seen.set(item.canonicalItemId, item);
  }
  return { items, duplicates };
}

function seedFor(plan, manifestSha256, populationId) {
  return sha256(`${plan.planId}\0${plan.target.sageCommit}\0${manifestSha256}\0${populationId}`);
}

function sampleId(roundId, selectionKind, populationId, item, reviewContractSha256) {
  return sha256(canonicalJson({ roundId, selectionKind, populationId, canonicalItemId: item.canonicalItemId, itemSha256: item.itemSha256, reviewContractSha256 }));
}

function ranked(items, seed) {
  return items.map((item) => ({ ...item, rankSha256: sha256(`${seed}\0${item.canonicalItemId}`) }))
    .sort((left, right) => compareText(left.rankSha256, right.rankSha256) || compareText(left.canonicalItemId, right.canonicalItemId));
}

function selectPopulation(population, extracted, plan, loaded, roundId) {
  const uniqueItems = [...new Map(extracted.items.map((item) => [item.canonicalItemId, item])).values()];
  const seed = seedFor(plan, loaded.manifestSha256, population.id);
  const census = population.selection === "census" || uniqueItems.length <= plan.sample.maximumRecordsPerNonCensusPopulation;
  const selected = census ? [...uniqueItems].sort((a, b) => compareText(a.canonicalItemId, b.canonicalItemId))
    : ranked(uniqueItems, seed).slice(0, plan.sample.maximumRecordsPerNonCensusPopulation);
  const kind = population.selection === "census" ? "census" : "statistical";
  return selected.map((item) => ({
    schemaVersion: 1,
    roundId,
    sampleId: sampleId(roundId, kind, population.id, item, loaded.reviewContractSha256),
    selectionKind: kind,
    excludedFromStatisticalEstimate: kind !== "statistical" || census,
    populationId: population.id,
    populationSize: uniqueItems.length,
    selectionSeedSha256: seed,
    rankSha256: kind === "statistical" ? sha256(`${seed}\0${item.canonicalItemId}`) : null,
    authority: population.authority,
    authorityScope: population.authorityScope,
    acceptableForFinalAudit: population.authority === "authoritative",
    reviewContractSha256: loaded.reviewContractSha256,
    canonicalItemId: item.canonicalItemId,
    itemSha256: item.itemSha256,
    locator: item.locator,
    item: item.item,
  }));
}

function selectRiskSupplements(adapters, extractedByPopulation, plan, loaded, roundId) {
  const rows = [];
  for (const supplement of adapters.riskSupplements ?? []) {
    const extracted = extractedByPopulation.get(supplement.populationId);
    if (!extracted) continue;
    for (const stratum of supplement.strata) {
      const groups = new Map();
      for (const item of extracted.items) {
        const selected = optionalPointer(stratum.scope === "record" ? item.record : item.row, stratum.pointer);
        if (!selected.found && stratum.missingValue === undefined) fail(`${supplement.populationId}:${stratum.id}: missing ${stratum.pointer}`);
        const value = selected.found ? selected.value : stratum.missingValue;
        const key = canonicalJson(value);
        const members = groups.get(key) ?? [];
        members.push(item);
        groups.set(key, members);
      }
      for (const [stratumValue, members] of [...groups].sort(([a], [b]) => compareText(a, b))) {
        const riskId = `${supplement.populationId}/risk/${stratum.id}/${stratumValue}`;
        const seed = seedFor(plan, loaded.manifestSha256, riskId);
        const item = ranked(members, seed)[0];
        rows.push({
          schemaVersion: 1,
          roundId,
          sampleId: sampleId(roundId, "risk-supplement", riskId, item, loaded.reviewContractSha256),
          selectionKind: "risk-supplement",
          excludedFromStatisticalEstimate: true,
          populationId: supplement.populationId,
          populationSize: extracted.items.length,
          selectionSeedSha256: seed,
          rankSha256: sha256(`${seed}\0${item.canonicalItemId}`),
          authority: "risk-supplement",
          acceptableForFinalAudit: true,
          reviewContractSha256: loaded.reviewContractSha256,
          riskStratum: { id: stratum.id, value: JSON.parse(stratumValue) },
          canonicalItemId: item.canonicalItemId,
          itemSha256: item.itemSha256,
          locator: item.locator,
          item: item.item,
        });
      }
    }
  }
  const unique = new Map(rows.map((row) => [row.sampleId, row]));
  return [...unique.values()].sort((a, b) => compareText(a.sampleId, b.sampleId));
}

function reconcileFrames(adapters, loaded, roundId) {
  const results = [];
  const samples = [];
  for (const reconciliation of adapters.frameReconciliations) {
    if (reconciliation.status === "pending") {
      results.push({ id: reconciliation.id, status: "pending", reason: reconciliation.reason, additions: null, omissions: null, duplicates: null });
      continue;
    }
    const generated = extractItems(reconciliation.generated, loaded, `${reconciliation.id}/generated`);
    const independent = extractItems(reconciliation.independent, loaded, `${reconciliation.id}/independent`);
    const generatedById = new Map(generated.items.map((item) => [item.canonicalItemId, item]));
    const independentById = new Map(independent.items.map((item) => [item.canonicalItemId, item]));
    const differences = [];
    for (const [side, extracted, source] of [
      ["generated", generated, reconciliation.generated],
      ["independent", independent, reconciliation.independent],
    ]) {
      if (extracted.items.length !== source.expectedRecords) {
        differences.push({
          kind: `${side}-count-mismatch`,
          id: "expected-records",
          item: { expectedRecords: source.expectedRecords, extractedRecords: extracted.items.length },
        });
      }
    }
    for (const [id, item] of generatedById) if (!independentById.has(id)) differences.push({ kind: "addition", id, item });
    for (const [id, item] of independentById) if (!generatedById.has(id)) differences.push({ kind: "omission", id, item });
    for (const [id, generatedItem] of generatedById) {
      const independentItem = independentById.get(id);
      if (!independentItem) continue;
      const generatedPayload = comparisonPayload(generatedItem, reconciliation.comparison.payloadFields, `${reconciliation.id}/generated/${id}`);
      const independentPayload = comparisonPayload(independentItem, reconciliation.comparison.payloadFields, `${reconciliation.id}/independent/${id}`);
      if (canonicalJson(generatedPayload) !== canonicalJson(independentPayload)) {
        differences.push({ kind: "payload-mismatch", id, item: { generated: generatedPayload, independent: independentPayload, locator: generatedItem.locator } });
      }
    }
    for (const duplicate of generated.duplicates) differences.push({ kind: "generated-duplicate", id: duplicate.canonicalItemId, item: { duplicate } });
    for (const duplicate of independent.duplicates) differences.push({ kind: "independent-duplicate", id: duplicate.canonicalItemId, item: { duplicate } });
    differences.sort((a, b) => compareText(a.kind, b.kind) || compareText(a.id, b.id));
    const typed = reconciliation.predeclaredTypedDifferences;
    const typedCounts = {};
    let reviewRequiredDifferences = 0;
    let unexplainableDifferences = 0;
    for (const difference of differences) {
      let allowedReasonCodes = [];
      let coveredByTypedContract = false;
      if (typed && difference.kind === typed.differenceKind) {
        const reasonCode = pointer(difference.item.record, typed.independentRecordPointer, `${reconciliation.id}/${difference.kind}/${difference.id}`);
        requireString(reasonCode, `${reconciliation.id} typed difference reason code`);
        if (!Object.hasOwn(typed.reasonCodeCounts, reasonCode)) {
          fail(`${reconciliation.id}: observed typed difference has undeclared reason code: ${reasonCode}`);
        }
        typedCounts[reasonCode] = (typedCounts[reasonCode] ?? 0) + 1;
        allowedReasonCodes = [reasonCode];
        coveredByTypedContract = true;
      }
      if (["addition", "omission", "payload-mismatch"].includes(difference.kind)) {
        if (coveredByTypedContract) reviewRequiredDifferences += 1;
        else unexplainableDifferences += 1;
      }
      const item = {
        canonicalItemId: `${reconciliation.id}:${difference.kind}:${difference.id}`,
        item: difference.item.item ?? difference.item,
      };
      item.itemSha256 = sha256(canonicalJson(item.item));
      samples.push({
        schemaVersion: 1,
        roundId,
        sampleId: sampleId(roundId, "frame-difference", reconciliation.id, item, loaded.reviewContractSha256),
        selectionKind: "frame-difference",
        excludedFromStatisticalEstimate: true,
        populationId: reconciliation.id,
        populationSize: differences.length,
        selectionSeedSha256: null,
        rankSha256: null,
        authority: "exact-frame-reconciliation",
        acceptableForFinalAudit: true,
        reviewContractSha256: loaded.reviewContractSha256,
        differenceKind: difference.kind,
        defaultSeverity: reconciliation.differenceSeverity ?? "critical",
        allowedReasonCodes,
        canonicalItemId: item.canonicalItemId,
        itemSha256: item.itemSha256,
        locator: difference.item.locator ?? null,
        item: item.item,
      });
    }
    if (typed) {
      const observedTypedDifferences = differences.filter(({ kind }) => kind === typed.differenceKind).length;
      if (observedTypedDifferences !== typed.expectedRecords) {
        fail(`${reconciliation.id}: expected ${typed.expectedRecords} predeclared typed differences, observed ${observedTypedDifferences}`);
      }
      for (const [reasonCode, expected] of Object.entries(typed.reasonCodeCounts)) {
        if ((typedCounts[reasonCode] ?? 0) !== expected) {
          fail(`${reconciliation.id}: expected ${expected} typed differences for ${reasonCode}, observed ${typedCounts[reasonCode] ?? 0}`);
        }
      }
    }
    results.push({
      id: reconciliation.id,
      status: differences.length ? "differences" : "exact",
      generatedRecords: generated.items.length,
      independentRecords: independent.items.length,
      additions: differences.filter(({ kind }) => kind === "addition").length,
      omissions: differences.filter(({ kind }) => kind === "omission").length,
      duplicates: generated.duplicates.length + independent.duplicates.length,
      countMismatches: differences.filter(({ kind }) => kind.endsWith("-count-mismatch")).length,
      reviewRequiredDifferences,
      unexplainableDifferences,
    });
  }
  return { results, samples };
}

function comparisonPayload(item, fields, context) {
  return fields.map((field) => ({
    scope: field.scope,
    pointer: field.pointer,
    value: pointer(field.scope === "row" ? item.row : item.record, field.pointer, context),
  }));
}

function buildPlan(options, plan, adapters, loaded) {
  const populationResults = [];
  const extractedByPopulation = new Map();
  const samples = [];
  const blockers = [];
  for (const coverage of adapters.pendingRiskCoverage) {
    blockers.push(failure("preaudit-risk-stratum-pending", "material", null, `${coverage.planStratum}: ${coverage.reason}`));
  }
  for (const population of adapters.populations) {
    if (population.authority === "pending") {
      populationResults.push({ id: population.id, authority: population.authority, authorityScope: population.authorityScope, status: "pending", reason: population.reason, populationSize: null, selected: 0 });
      blockers.push(failure("preaudit-population-pending", "material", population.id, population.reason));
      continue;
    }
    const extracted = extractItems(population.source, loaded, population.id);
    extractedByPopulation.set(population.id, extracted);
    if (population.source.expectedRecords !== undefined && extracted.items.length !== population.source.expectedRecords) {
      blockers.push(failure("population-size-mismatch", "critical", population.id, `expected ${population.source.expectedRecords}, extracted ${extracted.items.length}`));
    }
    for (const duplicate of extracted.duplicates) blockers.push(failure("duplicate-population-identity", "critical", population.id, canonicalJson(duplicate)));
    const selected = selectPopulation(population, extracted, plan, loaded, options.roundId);
    samples.push(...selected);
    populationResults.push({
      id: population.id,
      authority: population.authority,
      authorityScope: population.authorityScope,
      status: population.authority === "authoritative" ? "ready-for-review" : "preliminary-not-acceptable",
      populationSize: extracted.items.length,
      selected: selected.length,
      fullPopulationSelected: selected.length === extracted.items.length,
    });
    if (population.authority !== "authoritative") {
      blockers.push(failure("preaudit-population-preliminary", "material", population.id, population.reason ?? "not authoritative"));
    }
  }
  samples.push(...selectRiskSupplements(adapters, extractedByPopulation, plan, loaded, options.roundId));
  const frames = reconcileFrames(adapters, loaded, options.roundId);
  samples.push(...frames.samples);
  for (const frame of frames.results) {
    if (frame.status === "pending") blockers.push(failure("preaudit-frame-pending", "material", frame.id, frame.reason));
    if (frame.unexplainableDifferences > 0) blockers.push(failure("unexplained-frame-differences", "critical", frame.id, canonicalJson(frame)));
    if (frame.countMismatches > 0) blockers.push(failure("frame-count-mismatch", "critical", frame.id, canonicalJson(frame)));
    if (frame.duplicates > 0) blockers.push(failure("frame-duplicate-identity", "critical", frame.id, canonicalJson(frame)));
  }
  samples.sort((a, b) => compareText(a.selectionKind, b.selectionKind) || compareText(a.populationId, b.populationId) || compareText(a.sampleId, b.sampleId));
  blockers.sort(compareFailures);
  return { samples, populationResults, frames: frames.results, blockers };
}

function failure(code, severity, populationId, detail, sampleId = null) {
  return { schemaVersion: 1, code, severity, populationId, sampleId, detail };
}

function compareFailures(a, b) {
  return compareText(a.severity, b.severity) || compareText(a.code, b.code) || compareText(a.populationId ?? "", b.populationId ?? "") || compareText(a.sampleId ?? "", b.sampleId ?? "");
}

function parseJudgments(path, roundId, sampleById, adapters) {
  const judgments = parseJsonLines(readFileSync(path), path);
  const byId = new Map();
  for (const judgment of judgments) {
    if (judgment.schemaVersion !== 1) fail("unsupported judgment schemaVersion");
    if (judgment.roundId !== roundId) fail(`judgment ${judgment.sampleId}: wrong roundId`);
    requireString(judgment.sampleId, "judgment sampleId");
    if (!sampleById.has(judgment.sampleId)) fail(`judgment references unknown sample ${judgment.sampleId}`);
    if (byId.has(judgment.sampleId)) fail(`duplicate judgment for sample ${judgment.sampleId}`);
    if (!["correct", "defect", "explained"].includes(judgment.outcome)) fail(`${judgment.sampleId}: invalid outcome`);
    if (judgment.outcome === "defect" && !["minor", "material", "critical"].includes(judgment.severity)) fail(`${judgment.sampleId}: defect requires severity`);
    if (judgment.outcome !== "defect" && judgment.severity !== null) fail(`${judgment.sampleId}: non-defect severity must be null`);
    if (judgment.outcome === "explained") requireString(judgment.reasonCode, `${judgment.sampleId} reasonCode`);
    if (judgment.outcome === "explained" && !sampleById.get(judgment.sampleId).allowedReasonCodes?.includes(judgment.reasonCode)) {
      fail(`${judgment.sampleId}: reasonCode was not predeclared before sampling`);
    }
    requireString(judgment.reviewer, `${judgment.sampleId} reviewer`);
    requireString(judgment.reviewedAt, `${judgment.sampleId} reviewedAt`);
    const reviewerExclusions = adapters.reviewerById.get(judgment.reviewer);
    if (!reviewerExclusions) fail(`${judgment.sampleId}: reviewer was not predeclared`);
    if (reviewerExclusions.has(sampleById.get(judgment.sampleId).populationId)) {
      fail(`${judgment.sampleId}: reviewer is excluded from this population`);
    }
    if (Number.isNaN(Date.parse(judgment.reviewedAt)) || new Date(judgment.reviewedAt).toISOString() !== judgment.reviewedAt) {
      fail(`${judgment.sampleId}: reviewedAt must be a canonical ISO-8601 UTC timestamp`);
    }
    byId.set(judgment.sampleId, judgment);
  }
  return { judgments: [...byId.values()].sort((a, b) => compareText(a.sampleId, b.sampleId)), byId };
}

function binomialCdf(k, n, p) {
  if (k >= n) return 1;
  if (p <= 0) return 1;
  if (p >= 1) return 0;
  const logs = [];
  let logChoose = 0;
  for (let x = 0; x <= k; x += 1) {
    if (x > 0) logChoose += Math.log(n - x + 1) - Math.log(x);
    logs.push(logChoose + x * Math.log(p) + (n - x) * Math.log1p(-p));
  }
  const maximum = Math.max(...logs);
  if (!Number.isFinite(maximum)) return 0;
  return Math.exp(maximum) * logs.reduce((sum, value) => sum + Math.exp(value - maximum), 0);
}

export function clopperPearsonUpper(defects, reviewed, alpha) {
  if (!Number.isSafeInteger(defects) || !Number.isSafeInteger(reviewed) || defects < 0 || defects > reviewed || reviewed < 1) fail("invalid binomial observation");
  if (!(alpha > 0 && alpha < 1)) fail("invalid alpha");
  if (defects === reviewed) return 1;
  let low = defects / reviewed;
  let high = 1;
  for (let iteration = 0; iteration < 100; iteration += 1) {
    const middle = (low + high) / 2;
    if (binomialCdf(defects, reviewed, middle) > alpha) low = middle;
    else high = middle;
  }
  return high;
}

function evaluate(planBuild, parsedJudgments, plan) {
  const failures = [];
  const populations = [];
  const sampleById = new Map(planBuild.samples.map((sample) => [sample.sampleId, sample]));
  failures.push(...planBuild.blockers);
  for (const sample of planBuild.samples) {
    const judgment = parsedJudgments.byId.get(sample.sampleId);
    if (!judgment) {
      failures.push(failure("missing-judgment", sample.selectionKind === "frame-difference" ? sample.defaultSeverity : "material", sample.populationId, "sample has no judgment", sample.sampleId));
      continue;
    }
    if (sample.selectionKind === "frame-difference") {
      if (judgment.outcome === "correct") failures.push(failure("invalid-frame-judgment", "critical", sample.populationId, "frame differences must be explained or defects", sample.sampleId));
      else if (judgment.outcome === "defect") failures.push(failure("frame-defect", judgment.severity, sample.populationId, judgment.reasonCode ?? "frame defect", sample.sampleId));
      continue;
    }
    if (judgment.outcome === "explained") failures.push(failure("invalid-sample-judgment", "critical", sample.populationId, "ordinary samples cannot be explained away", sample.sampleId));
    if (judgment.outcome === "defect") failures.push(failure("observed-defect-requires-repair", judgment.severity, sample.populationId, judgment.reasonCode ?? "observed defect", sample.sampleId));
  }
  for (const population of planBuild.populationResults) {
    const selected = planBuild.samples.filter((sample) => sample.populationId === population.id && ["census", "statistical"].includes(sample.selectionKind));
    const judged = selected.map((sample) => parsedJudgments.byId.get(sample.sampleId)).filter(Boolean);
    const defects = judged.filter((judgment) => judgment.outcome === "defect");
    const minor = defects.filter(({ severity }) => severity === "minor").length;
    const material = defects.filter(({ severity }) => severity === "material" || severity === "critical").length;
    const fullPopulation = selected.length === population.populationSize;
    const materialUpperBound = judged.length && !fullPopulation ? clopperPearsonUpper(material, judged.length, plan.sample.bonferroniAlphaPerPopulation) : null;
    const minorUpperBound = judged.length && !fullPopulation ? clopperPearsonUpper(minor + material, judged.length, plan.sample.bonferroniAlphaPerPopulation) : null;
    if (materialUpperBound !== null && materialUpperBound >= plan.sample.materialErrorThreshold) failures.push(failure("material-upper-bound-too-high", "material", population.id, String(materialUpperBound)));
    if (minorUpperBound !== null && minorUpperBound >= plan.sample.minorFieldErrorThreshold) failures.push(failure("minor-upper-bound-too-high", "minor", population.id, String(minorUpperBound)));
    populations.push({
      ...population,
      reviewed: judged.length,
      defects: { critical: defects.filter(({ severity }) => severity === "critical").length, material, minor },
      estimate: fullPopulation ? { kind: "census", exactDefectRate: defects.length / Math.max(population.populationSize, 1) } : {
        kind: "one-sided-clopper-pearson",
        alpha: plan.sample.bonferroniAlphaPerPopulation,
        materialUpperBound,
        minorUpperBound,
      },
    });
  }
  failures.sort(compareFailures);
  const critical = failures.some(({ severity }) => severity === "critical");
  const missing = failures.some(({ code }) => code === "missing-judgment");
  const status = critical || failures.some(({ code }) => code !== "missing-judgment") ? "failed" : missing ? "incomplete" : "passed";
  return { failures, populations, status, criticalFailure: critical, sampleById };
}

function prepareOutput(path) {
  if (existsSync(path)) {
    if (!statSync(path).isDirectory()) fail(`output exists and is not a directory: ${path}`);
    if (readdirSync(path).length) fail(`refusing to modify existing audit round: ${path}`);
  } else mkdirSync(path, { recursive: true });
}

function digestFile(path) {
  const bytes = readFileSync(path);
  return { bytes: bytes.byteLength, sha256: sha256(bytes) };
}

function writeOutputs(options, plan, adapters, loaded, build, judgments, phase, evaluation = null) {
  prepareOutput(options.output);
  const samplePath = join(options.output, outputNames[0]);
  const judgmentsPath = join(options.output, outputNames[1]);
  const failuresPath = join(options.output, outputNames[4]);
  writeFileSync(samplePath, jsonLines(build.samples));
  writeFileSync(judgmentsPath, jsonLines(judgments));
  const failures = evaluation?.failures ?? build.blockers;
  writeFileSync(failuresPath, jsonLines(failures));
  const judgmentById = new Map(judgments.map((judgment) => [judgment.sampleId, judgment]));
  const frameReconciliations = build.frames.map((frame) => {
    const frameSamples = build.samples.filter(({ selectionKind, populationId }) => selectionKind === "frame-difference" && populationId === frame.id);
    const frameJudgments = frameSamples.map((sample) => judgmentById.get(sample.sampleId)).filter(Boolean);
    const explanationsByReason = {};
    for (const judgment of frameJudgments.filter(({ outcome }) => outcome === "explained")) {
      explanationsByReason[judgment.reasonCode] = (explanationsByReason[judgment.reasonCode] ?? 0) + 1;
    }
    return {
      ...frame,
      reviewedDifferences: frameJudgments.length,
      explainedDifferences: frameJudgments.filter(({ outcome }) => outcome === "explained").length,
      defectDifferences: frameJudgments.filter(({ outcome }) => outcome === "defect").length,
      missingJudgments: frameSamples.length - frameJudgments.length,
      explanationsByReason: canonical(explanationsByReason),
    };
  });
  const summary = {
    schemaVersion: 1,
    toolVersion,
    phase,
    status: evaluation?.status ?? "not-reviewed",
    acceptanceClaim: evaluation?.status === "passed",
    planId: plan.planId,
    roundId: options.roundId,
    target: plan.target,
    populations: evaluation?.populations ?? build.populationResults,
    frameReconciliations,
    sampleCounts: Object.fromEntries(["census", "statistical", "risk-supplement", "frame-difference"].map((kind) => [kind, build.samples.filter(({ selectionKind }) => selectionKind === kind).length])),
    riskSupplements: {
      affectConfidenceCalculation: false,
      selected: build.samples.filter(({ selectionKind }) => selectionKind === "risk-supplement").length,
      reviewed: judgments.filter((judgment) => build.samples.find((sample) => sample.sampleId === judgment.sampleId)?.selectionKind === "risk-supplement").length,
    },
    failures: {
      total: failures.length,
      critical: failures.filter(({ severity }) => severity === "critical").length,
      material: failures.filter(({ severity }) => severity === "material").length,
      minor: failures.filter(({ severity }) => severity === "minor").length,
    },
  };
  const summaryPath = join(options.output, outputNames[2]);
  writeJson(summaryPath, summary);
  const receipt = {
    schemaVersion: 1,
    toolVersion,
    phase,
    status: summary.status,
    acceptanceClaim: summary.acceptanceClaim,
    planId: plan.planId,
    roundId: options.roundId,
    target: plan.target,
    createdAt: options.createdAt,
    inputs: {
      plan: { path: basename(options.plan), ...digestFile(options.plan) },
      adapters: { path: basename(options.adapters), ...digestFile(options.adapters) },
      tool: { path: basename(new URL(import.meta.url).pathname), ...loaded.toolReceipt },
      manifest: { path: adapters.manifest.file ?? "manifest.json", bytes: loaded.manifestBytes.byteLength, sha256: loaded.manifestSha256 },
      ...(options.judgments ? { suppliedJudgments: { path: basename(options.judgments), ...digestFile(options.judgments) } } : {}),
    },
    outputs: {
      sample: digestFile(samplePath),
      judgments: digestFile(judgmentsPath),
      summary: digestFile(summaryPath),
      failures: digestFile(failuresPath),
    },
    immutability: "This directory is a distinct audit round. The tool refuses to overwrite a nonempty round directory.",
  };
  writeJson(join(options.output, outputNames[3]), receipt);
  return summary;
}

function main() {
  const options = parseArguments(process.argv.slice(2));
  const plan = validatePlan(readJson(options.plan));
  const adapters = validateAdapters(readJson(options.adapters), plan);
  const loaded = loadSnapshot(options.snapshot, adapters, plan);
  const toolBytes = readFileSync(new URL(import.meta.url));
  loaded.toolReceipt = { bytes: toolBytes.byteLength, sha256: sha256(toolBytes) };
  loaded.reviewContractSha256 = sha256(canonicalJson({
    toolSha256: loaded.toolReceipt.sha256,
    planSha256: sha256(readFileSync(options.plan)),
    adapterSha256: sha256(readFileSync(options.adapters)),
    manifestSha256: loaded.manifestSha256,
  }));
  const build = buildPlan(options, plan, adapters, loaded);
  if (options.command === "plan") {
    const summary = writeOutputs(options, plan, adapters, loaded, build, [], "pre-audit/sample-plan");
    console.log(canonicalJson({ output: options.output, ...summary }));
    return;
  }
  const sampleById = new Map(build.samples.map((sample) => [sample.sampleId, sample]));
  const parsed = parseJudgments(options.judgments, options.roundId, sampleById, adapters);
  const evaluation = evaluate(build, parsed, plan);
  const summary = writeOutputs(options, plan, adapters, loaded, build, parsed.judgments, "acceptance-audit", evaluation);
  console.log(canonicalJson({ output: options.output, ...summary }));
  process.exitCode = summary.status === "passed" ? 0 : summary.status === "incomplete" ? 2 : 1;
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(new URL(import.meta.url).pathname)) main();

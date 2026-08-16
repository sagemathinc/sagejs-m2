#!/usr/bin/env node

/** Deterministic M1 capability clustering and reviewed dependency analysis.
 *
 * This tool deliberately keeps four layers separate:
 *
 *   input occurrences -> canonical operations -> generated proposals -> review
 *
 * A proposal is never evidence of review.  Only an explicit review overlay can
 * create a stable cluster, a reviewed assignment, or a dependency edge.
 */

import { createHash } from "node:crypto";
import { createGunzip, gzipSync } from "node:zlib";
import { createReadStream, existsSync } from "node:fs";
import { mkdir, mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { basename, dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

export const SCHEMA_VERSION = 1;
export const HARD_EDGE_TYPES = new Set([
  "semantic_requires",
  "representation_requires",
  "algorithm_requires",
]);
export const NONBLOCKING_EDGE_TYPES = new Set([
  "accelerates_with",
  "oracle_uses",
  "distribution_requires",
]);
export const EDGE_TYPES = new Set([...HARD_EDGE_TYPES, ...NONBLOCKING_EDGE_TYPES]);
export const UNRESOLVED_REASONS = new Set([
  "ambiguous-capability-boundary",
  "insufficient-source-provenance",
  "missing-documentation-context",
  "missing-native-doctest-input",
]);
const FORBIDDEN_WHOLE_SYSTEMS = /(^|[-_. ])(?:pari|libpari|cypari|singular|libsingular|pysingular|gap|libgap|maxima)(?:[-_. 0-9]|$)/i;
const PROVIDER_ALIASES = new Map(Object.entries({
  "pari-gp": "pari",
  libpari: "pari",
  cypari: "pari",
  cypari2: "pari",
  libsingular: "singular",
  pysingular: "singular",
  libgap: "gap",
  ecl: "maxima",
}));
const OUTPUT_SHARD_MAX_UNCOMPRESSED_BYTES = 8 * 1024 * 1024;
const INTERNED_STRINGS = new Map();

function intern(value) {
  if (typeof value !== "string") return value;
  const existing = INTERNED_STRINGS.get(value);
  if (existing !== undefined) return existing;
  INTERNED_STRINGS.set(value, value);
  return value;
}

function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

function digest(value) {
  return createHash("sha256").update(typeof value === "string" || Buffer.isBuffer(value) ? value : canonical(value)).digest("hex");
}

function opaque(prefix, value, length = 24) {
  return `${prefix}-${digest(value).slice(0, length)}`;
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

async function json(path) {
  return JSON.parse(await readFile(path, "utf8"));
}

async function *jsonLines(path) {
  const compressed = path.endsWith(".gz");
  const input = compressed ? createReadStream(path).pipe(createGunzip()) : createReadStream(path);
  const lines = createInterface({ input, crlfDelay: Infinity });
  let lineNumber = 0;
  for await (const line of lines) {
    lineNumber += 1;
    if (!line.trim()) continue;
    try {
      yield JSON.parse(line);
    } catch (error) {
      throw new Error(`${path}:${lineNumber}: invalid JSON: ${error.message}`);
    }
  }
}

async function fileReceipt(path) {
  const data = await readFile(path);
  return { bytes: data.length, sha256: digest(data) };
}

async function verifyPlainArtifact(root, artifact) {
  const path = join(root, artifact.name);
  const data = await readFile(path);
  assert(data.length === artifact.bytes, `${path}: byte count differs from input manifest`);
  assert(digest(data) === artifact.sha256, `${path}: digest differs from input manifest`);
  const rows = data.length === 0 ? 0 : data.toString("utf8").trimEnd().split("\n").length;
  assert(rows === artifact.rows, `${path}: row count differs from input manifest`);
  return path;
}

export async function readSphinxInput(manifestPath) {
  const manifest = await json(manifestPath);
  assert(manifest.schemaVersion === 1, "unsupported Sphinx manifest schemaVersion");
  const artifact = manifest.artifacts.find((item) => /^documented-python-domain-objects\.jsonl(?:\.gz)?$/.test(item.name));
  assert(artifact, "Sphinx manifest lacks a documented-python-domain-objects JSONL artifact");
  const path = artifact.name.endsWith(".gz")
    ? await verifyCompressedArtifact(dirname(manifestPath), artifact)
    : await verifyPlainArtifact(dirname(manifestPath), artifact);
  const records = [];
  let ordinal = 0;
  for await (const record of jsonLines(path)) {
    assert(typeof record.name === "string" && record.name, `Sphinx row ${ordinal} lacks name`);
    assert(typeof record.objectType === "string" && record.objectType, `Sphinx row ${ordinal} lacks objectType`);
    const identity = {
      kind: "documented-public-symbol",
      name: record.name,
      objectType: record.objectType,
      documentedByModule: record.documentedByModule ?? null,
      signature: record.signature ?? null,
      nodeIds: record.nodeIds ?? [],
      definitionLine: record.autodocEvent?.definitionLine ?? null,
      renderedSource: record.renderedSource ?? null,
      renderedSourceLine: record.renderedSourceLine ?? null,
      ordinal,
    };
    records.push({
      schemaVersion: SCHEMA_VERSION,
      id: opaque("occ-symbol", identity),
      kind: identity.kind,
      sourceRecordOrdinal: ordinal,
      name: record.name,
      objectType: record.objectType,
      documentedByModule: record.documentedByModule ?? null,
      signature: record.signature ?? null,
      definitionLine: record.autodocEvent?.definitionLine ?? null,
      provenance: {
        nodeIds: record.nodeIds ?? [],
        documentedByModule: record.documentedByModule ?? null,
        generatedDocument: record.directiveProvenance?.generatedDocument ?? null,
        directiveKind: record.directiveProvenance?.kind ?? null,
        renderedSource: record.renderedSource ?? null,
        renderedSourceLine: record.renderedSourceLine ?? null,
        definitionPath: record.autodocEvent?.definitionSource?.pinnedPathCandidate ?? null,
        definitionSha256: record.autodocEvent?.definitionSource?.pinnedSha256 ?? null,
        definitionMatchesPinned: record.autodocEvent?.definitionSource?.matchesPinnedSource ?? null,
      },
    });
    ordinal += 1;
  }
  assert(ordinal === artifact.rows, "Sphinx adapter did not consume the declared frame");
  return { manifest, records, receipt: { path: manifestPath, ...(await fileReceipt(manifestPath)), rows: ordinal } };
}

async function verifyCompressedArtifact(root, artifact) {
  const path = join(root, artifact.name);
  const compressed = await readFile(path);
  assert(compressed.length === artifact.compressedBytes, `${path}: compressed byte count differs`);
  assert(digest(compressed) === artifact.compressedSha256, `${path}: compressed digest differs`);
  let rows = 0;
  const hash = createHash("sha256");
  let bytes = 0;
  const stream = createReadStream(path).pipe(createGunzip());
  for await (const chunk of stream) {
    hash.update(chunk);
    bytes += chunk.length;
    for (const value of chunk) if (value === 10) rows += 1;
  }
  assert(bytes === artifact.uncompressedBytes, `${path}: uncompressed byte count differs`);
  assert(hash.digest("hex") === artifact.uncompressedSha256, `${path}: uncompressed digest differs`);
  assert(rows === artifact.rows, `${path}: doctest row count differs`);
  return path;
}

export async function readDoctestInput(summaryPath) {
  const summary = await json(summaryPath);
  assert(summary.schemaVersion === 1, "unsupported native doctest summary schemaVersion");
  const artifacts = summary.artifacts.filter((item) => item.name.startsWith("native-doctest-examples-") && item.name.endsWith(".jsonl.gz"));
  assert(artifacts.length > 0, "native doctest summary has no example shards");
  const records = [];
  for (const artifact of [...artifacts].sort((a, b) => a.name.localeCompare(b.name))) {
    const path = await verifyCompressedArtifact(dirname(summaryPath), artifact);
    for await (const record of jsonLines(path)) {
      assert(record.schemaVersion === 1, `${path}: unsupported example schemaVersion`);
      assert(typeof record.id === "string" && record.id, `${path}: example lacks id`);
      assert(typeof record.path === "string" && Number.isInteger(record.line), `${path}: example lacks source location`);
      assert(typeof record.doctestName === "string" && record.doctestName, `${path}: example lacks doctestName`);
      assert(Number.isInteger(record.groupStartLine), `${path}: example lacks integer groupStartLine`);
      records.push({
        schemaVersion: SCHEMA_VERSION,
        id: record.id,
        kind: "native-doctest",
        path: intern(record.path),
        line: record.line,
        endLine: record.endLine,
        groupStartLine: record.groupStartLine,
        doctestName: intern(record.doctestName),
        language: intern(record.language),
        nativeDisposition: intern(record.nativeDisposition),
        sourceSha256: record.logicalSourceSha256,
        provenance: { sourceFileSha256: intern(record.sourceSha256), ordinal: record.ordinal },
      });
    }
  }
  assert(records.length === summary.counts.examples, "doctest adapter did not consume the declared example frame");
  return { summary, records, receipt: { path: summaryPath, ...(await fileReceipt(summaryPath)), rows: records.length } };
}

function moduleFromPath(path) {
  if (!path?.startsWith("src/sage/")) return null;
  return path.replace(/^src\//, "").replace(/\.(?:pyx?|px[di]|sage|spyx|rst(?:\.txt)?|tex)$/, "").replaceAll("/", ".");
}

function referenceAreaFromPath(path) {
  return path?.match(/^src\/doc\/en\/reference\/([^/]+)\//)?.[1] ?? null;
}

function words(value) {
  return new Set((value ?? "").toLowerCase().match(/[a-z][a-z0-9]+/g) ?? []);
}

function overlap(left, right) {
  let score = 0;
  for (const item of left) if (right.has(item)) score += 1;
  return score;
}

function portfolioCandidates(module, portfolios, semanticEvidence, referenceArea = null) {
  const matches = [];
  for (const portfolio of portfolios) {
    const matchingRoots = module
      ? portfolio.sageSourceRoots.filter((root) => module === root || module.startsWith(`${root}.`))
      : [];
    const referenceMatch = referenceArea && (portfolio.sageReferenceAreas ?? []).includes(referenceArea);
    if (!matchingRoots.length && !referenceMatch) continue;
    const vocabulary = words([
      portfolio.title,
      ...(portfolio.semantics ?? []),
      ...(portfolio.decomposition ?? []),
      ...(portfolio.sageReferenceAreas ?? []),
    ].join(" "));
    matches.push({
      id: portfolio.id,
      root: matchingRoots.sort((a, b) => b.length - a.length || a.localeCompare(b))[0] ?? null,
      referenceArea: referenceMatch ? referenceArea : null,
      semanticAffinity: overlap(semanticEvidence, vocabulary),
    });
  }
  matches.sort((a, b) => (b.root?.length ?? 0) - (a.root?.length ?? 0) || Number(Boolean(b.referenceArea)) - Number(Boolean(a.referenceArea)) || b.semanticAffinity - a.semanticAffinity || a.id.localeCompare(b.id));
  return matches;
}

function decompositionFor(operation, portfolio) {
  const evidence = words([operation.module, operation.publicName, operation.owner, operation.kind].join(" "));
  const scored = portfolio.decomposition.map((title, index) => ({ title, index, score: overlap(evidence, words(title)) }));
  scored.sort((a, b) => b.score - a.score || a.index - b.index);
  return scored[0]?.title ?? "unclassified portfolio work";
}

function ownerOf(name, module) {
  if (!name) return null;
  const suffix = module && name.startsWith(`${module}.`) ? name.slice(module.length + 1) : name;
  const parts = suffix.split(".");
  return parts.length > 1 ? parts.slice(0, -1).join(".") : parts[0];
}

export function canonicalizeOperations(occurrences, portfolioLedger) {
  const portfolios = portfolioLedger.records;
  const groups = new Map();
  for (const occurrence of occurrences) {
    let identity;
    let module;
    let referenceArea = null;
    if (occurrence.kind === "documented-public-symbol") {
      module = occurrence.documentedByModule;
      identity = [occurrence.kind, occurrence.name, occurrence.objectType];
    } else {
      module = moduleFromPath(occurrence.path);
      referenceArea = referenceAreaFromPath(occurrence.path);
      if (!module && referenceArea) module = `reference.${referenceArea}`;
      if (!module && occurrence.path?.startsWith("src/doc/en/tutorial/")) module = "sage.repl.tutorial";
      identity = ["doctest-block", occurrence.path, occurrence.doctestName, occurrence.groupStartLine];
    }
    const key = canonical(identity);
    if (!groups.has(key)) groups.set(key, { identity, module, referenceArea, occurrences: [] });
    groups.get(key).occurrences.push(occurrence.id);
  }
  const operations = [];
  for (const group of groups.values()) {
    const isSymbol = group.identity[0] === "documented-public-symbol";
    const candidates = portfolioCandidates(group.module, portfolios, words(group.identity.join(" ")), group.referenceArea);
    const selected = candidates[0]?.id ?? null;
    const operation = {
      schemaVersion: SCHEMA_VERSION,
      id: opaque("op", group.identity),
      kind: isSymbol ? "public-symbol" : "doctest-block",
      publicName: isSymbol ? group.identity[1] : null,
      objectType: isSymbol ? group.identity[2] : null,
      doctestName: isSymbol ? null : group.identity[2],
      module: group.module,
      owner: isSymbol ? ownerOf(group.identity[1], group.module) : group.identity[2],
      occurrenceIds: [...group.occurrences].sort(),
      portfolioCandidates: candidates,
      proposedPortfolioId: selected,
    };
    const portfolio = portfolios.find((item) => item.id === selected);
    operation.proposedDecomposition = portfolio ? decompositionFor(operation, portfolio) : null;
    operations.push(operation);
  }
  operations.sort((a, b) => a.id.localeCompare(b.id));
  return operations;
}

function sourceNeighborhood(operation) {
  if (!operation.module) return "unknown";
  const parts = operation.module.split(".");
  // Three segments normally mean a Sage domain subpackage (for example
  // `sage.rings.number_field` or `sage.combinat.crystals`), which is narrow
  // enough for semantic affinity but broad enough to avoid one tiny cluster
  // per implementation module.
  return parts.slice(0, Math.min(parts.length, 3)).join(".");
}

function proposalBaseKey(operation) {
  return canonical([
    operation.proposedPortfolioId ?? "unmapped",
    operation.proposedDecomposition ?? "unclassified",
    sourceNeighborhood(operation),
    operation.kind,
  ]);
}

function packOperations(operations) {
  const primary = new Map();
  for (const operation of operations) {
    const key = proposalBaseKey(operation);
    if (!primary.has(key)) primary.set(key, []);
    primary.get(key).push(operation);
  }
  const buckets = [];
  for (const [key, values] of [...primary].sort(([a], [b]) => a.localeCompare(b))) {
    values.sort((a, b) => canonical([a.owner ?? "", a.module ?? "", a.id]).localeCompare(canonical([b.owner ?? "", b.module ?? "", b.id])));
    const count = Math.ceil(values.length / 30);
    const base = Math.floor(values.length / count);
    let remainder = values.length % count;
    let offset = 0;
    for (let index = 0; index < count; index += 1) {
      const size = base + (remainder-- > 0 ? 1 : 0);
      buckets.push({ key, operations: values.slice(offset, offset + size) });
      offset += size;
    }
  }
  // Merge undersized neighboring buckets only when the portfolio,
  // decomposition and source neighborhood still agree.  Otherwise retain a
  // visible size exception instead of manufacturing a semantically mixed cell.
  const merged = [];
  for (const bucket of buckets) {
    const previous = merged.at(-1);
    if (bucket.operations.length < 5 && previous && previous.key === bucket.key && previous.operations.length + bucket.operations.length <= 30) {
      previous.operations.push(...bucket.operations);
    } else {
      merged.push(bucket);
    }
  }
  return merged;
}

export function proposeClusters(operations) {
  return packOperations(operations).map(({ key, operations }) => {
    const operationIds = operations.map((item) => item.id).sort();
    const exemplar = operations[0];
    const ownerFamilies = [...new Set(operations.map((item) => item.owner).filter(Boolean))].sort();
    const objectTypes = [...new Set(operations.map((item) => item.objectType ?? item.kind))].sort();
    return {
      schemaVersion: SCHEMA_VERSION,
      id: opaque("proposal", [key, operationIds]),
      status: "generated-proposal-not-reviewed",
      portfolioId: exemplar.proposedPortfolioId,
      decomposition: exemplar.proposedDecomposition,
      operationIds,
      operationCount: operations.length,
      sizePolicy: operations.length >= 5 && operations.length <= 30 ? "within-5-to-30" : "exception-needs-review",
      affinitySignals: {
        portfolioSourceRoot: exemplar.portfolioCandidates[0]?.root ?? null,
        sourceNeighborhood: sourceNeighborhood(exemplar),
        sharedOwnerFamilies: ownerFamilies,
        objectOrEvidenceTypes: objectTypes,
        semanticDecomposition: exemplar.proposedDecomposition,
      },
    };
  }).sort((a, b) => a.id.localeCompare(b.id));
}

function validateStableCluster(cluster) {
  assert(/^clu-[0-9]{6}$/.test(cluster.id), `reviewed cluster ID must be stable opaque clu-NNNNNN: ${cluster.id}`);
  assert(typeof cluster.title === "string" && cluster.title, `${cluster.id}: title is required`);
  assert(Array.isArray(cluster.supersedes) && Array.isArray(cluster.splitFrom), `${cluster.id}: supersedes and splitFrom are required`);
  assert(cluster.supersedes.every((id) => /^clu-[0-9]{6}$/.test(id)), `${cluster.id}: invalid supersedes ID`);
  assert(cluster.splitFrom.every((id) => /^clu-[0-9]{6}$/.test(id)), `${cluster.id}: invalid splitFrom ID`);
  assert(cluster.review?.reviewedBy && cluster.review?.revision, `${cluster.id}: explicit review provenance is required`);
}

export function applyReview(occurrences, operations, proposals, overlay) {
  assert(overlay.schemaVersion === SCHEMA_VERSION && overlay.reviewKind === "m1-cluster-review", "unsupported cluster review overlay");
  const proposalById = new Map(proposals.map((item) => [item.id, item]));
  const occurrenceIds = new Set(occurrences.map((item) => item.id));
  const assignments = new Map();
  const clusters = [...overlay.clusters].sort((a, b) => a.id.localeCompare(b.id));
  assert(new Set(clusters.map((item) => item.id)).size === clusters.length, "duplicate reviewed cluster ID");
  for (const cluster of clusters) {
    validateStableCluster(cluster);
    const selected = new Set(cluster.operationIds ?? []);
    for (const proposalId of cluster.acceptProposalIds ?? []) {
      const proposal = proposalById.get(proposalId);
      assert(proposal, `${cluster.id}: unknown proposal ${proposalId}`);
      for (const operationId of proposal.operationIds) selected.add(operationId);
    }
    const selectedOperations = operations.filter((item) => selected.has(item.id));
    assert(selectedOperations.length === selected.size, `${cluster.id}: unknown operation ID`);
    assert(selectedOperations.length > 0, `${cluster.id}: empty reviewed cluster`);
    assert(selectedOperations.length <= 30 || cluster.sizeException?.reason, `${cluster.id}: >30 operations needs sizeException`);
    assert(selectedOperations.length >= 5 || cluster.sizeException?.reason, `${cluster.id}: <5 operations needs sizeException`);
    cluster.operationIds = selectedOperations.map((item) => item.id).sort();
    cluster.occurrenceIds = selectedOperations.flatMap((item) => item.occurrenceIds).sort();
    for (const occurrenceId of cluster.occurrenceIds) {
      assert(!assignments.has(occurrenceId), `${occurrenceId}: assigned to multiple reviewed clusters`);
      assignments.set(occurrenceId, { schemaVersion: SCHEMA_VERSION, occurrenceId, disposition: "assigned", primaryClusterId: cluster.id, reviewRevision: cluster.review.revision });
    }
  }
  for (const unresolved of overlay.unresolved ?? []) {
    assert(occurrenceIds.has(unresolved.occurrenceId), `unknown unresolved occurrence ${unresolved.occurrenceId}`);
    assert(UNRESOLVED_REASONS.has(unresolved.reasonCode), `${unresolved.occurrenceId}: invalid unresolved reason`);
    assert(unresolved.review?.reviewedBy && unresolved.review?.revision, `${unresolved.occurrenceId}: unresolved decision lacks review provenance`);
    assert(!assignments.has(unresolved.occurrenceId), `${unresolved.occurrenceId}: both assigned and unresolved`);
    assignments.set(unresolved.occurrenceId, { schemaVersion: SCHEMA_VERSION, occurrenceId: unresolved.occurrenceId, disposition: "unresolved", reasonCode: unresolved.reasonCode, detail: unresolved.detail ?? null, reviewRevision: unresolved.review.revision });
  }
  return { clusters, assignmentByOccurrence: assignments };
}

function *reviewAssignmentRecords(occurrences, assignmentByOccurrence) {
  for (const occurrence of occurrences) yield assignmentByOccurrence.get(occurrence.id) ?? {
    schemaVersion: SCHEMA_VERSION,
    occurrenceId: occurrence.id,
    disposition: "unreviewed",
    reasonCode: "review-pending",
  };
}

function *proposalAssignmentRecords(proposals, operationById) {
  for (const proposal of proposals) {
    for (const operationId of proposal.operationIds) {
      for (const occurrenceId of operationById.get(operationId).occurrenceIds) yield {
        schemaVersion: SCHEMA_VERSION,
        occurrenceId,
        proposalId: proposal.id,
        status: "generated-proposal-not-reviewed",
      };
    }
  }
}

function providerCatalog(providers) {
  assert(providers?.schemaVersion === 1 && Array.isArray(providers.decisions), "canonical provider decisions are required");
  const decisions = new Map();
  for (const decision of providers.decisions) {
    assert(typeof decision.id === "string" && decision.id, "provider decision lacks id");
    assert(!decisions.has(decision.id), `duplicate canonical provider decision ${decision.id}`);
    decisions.set(decision.id, decision);
  }
  for (const [alias, target] of PROVIDER_ALIASES) assert(decisions.has(target), `provider alias ${alias} has unknown canonical target ${target}`);
  for (const id of providers.forbiddenRuntimeProviders ?? []) {
    assert(decisions.get(id)?.runtimePolicy === "forbidden", `forbiddenRuntimeProviders entry ${id} lacks a forbidden canonical decision`);
  }
  return { decisions, resolve(id) {
    const normalized = id.toLowerCase();
    const canonicalId = PROVIDER_ALIASES.get(normalized) ?? normalized;
    const decision = decisions.get(canonicalId);
    assert(decision, `unknown providerId ${id}; provider edges fail closed against providers.json`);
    return decision;
  } };
}

function validateEdges(edges, clusterIds, providers) {
  const catalog = providerCatalog(providers);
  const seen = new Set();
  for (const edge of edges) {
    assert(EDGE_TYPES.has(edge.type), `invalid dependency edge type ${edge.type}`);
    assert(clusterIds.has(edge.from) && clusterIds.has(edge.to), `dependency edge refers to unknown cluster: ${edge.from} -> ${edge.to}`);
    assert(edge.from !== edge.to, `self dependency is not useful: ${edge.from}`);
    assert(edge.review?.reviewedBy && edge.review?.revision, `dependency edge lacks review provenance: ${edge.from} -> ${edge.to}`);
    assert(edge.rationale && edge.contract, `dependency edge needs rationale and contract: ${edge.from} -> ${edge.to}`);
    if (NONBLOCKING_EDGE_TYPES.has(edge.type)) {
      assert(typeof edge.providerId === "string" && edge.providerId, `${edge.type} edge requires an explicit providerId: ${edge.from} -> ${edge.to}`);
    }
    const providerDecision = edge.providerId ? catalog.resolve(edge.providerId) : null;
    const key = canonical([edge.from, edge.to, edge.type]);
    assert(!seen.has(key), `duplicate dependency edge: ${key}`);
    seen.add(key);
    const policyEvidence = `${edge.providerId ?? ""} ${edge.contract ?? ""} ${edge.rationale ?? ""}`;
    if (edge.type !== "oracle_uses" && FORBIDDEN_WHOLE_SYSTEMS.test(policyEvidence)) {
      throw new Error(`forbidden whole-system runtime/distribution dependency: ${edge.from} -> ${edge.to} (${policyEvidence.trim()})`);
    }
    if (edge.type !== "oracle_uses" && providerDecision?.runtimePolicy === "forbidden") {
      throw new Error(`forbidden canonical runtime provider ${providerDecision.id}: ${edge.from} -> ${edge.to}`);
    }
    if (edge.type !== "oracle_uses" && providerDecision?.runtimePolicy === "blocked") {
      throw new Error(`blocked canonical runtime provider ${providerDecision.id}: ${edge.from} -> ${edge.to}`);
    }
  }
}

export function tarjan(nodes, edges) {
  const adjacency = new Map([...nodes].map((id) => [id, []]));
  for (const edge of edges) adjacency.get(edge.from).push(edge.to);
  for (const values of adjacency.values()) values.sort();
  let nextIndex = 0;
  const indices = new Map();
  const low = new Map();
  const stack = [];
  const onStack = new Set();
  const components = [];
  function visit(node) {
    indices.set(node, nextIndex);
    low.set(node, nextIndex);
    nextIndex += 1;
    stack.push(node);
    onStack.add(node);
    for (const target of adjacency.get(node)) {
      if (!indices.has(target)) {
        visit(target);
        low.set(node, Math.min(low.get(node), low.get(target)));
      } else if (onStack.has(target)) {
        low.set(node, Math.min(low.get(node), indices.get(target)));
      }
    }
    if (low.get(node) === indices.get(node)) {
      const component = [];
      while (true) {
        const value = stack.pop();
        onStack.delete(value);
        component.push(value);
        if (value === node) break;
      }
      components.push(component.sort());
    }
  }
  for (const node of [...nodes].sort()) if (!indices.has(node)) visit(node);
  return components.sort((a, b) => a[0].localeCompare(b[0]));
}

export function dependencyAnalysis(clusters, edges, providers) {
  const clusterIds = new Set(clusters.map((item) => item.id));
  validateEdges(edges, clusterIds, providers);
  const hard = edges.filter((edge) => HARD_EDGE_TYPES.has(edge.type));
  const nonblocking = edges.filter((edge) => NONBLOCKING_EDGE_TYPES.has(edge.type));
  const components = tarjan(clusterIds, hard);
  const componentByCluster = new Map();
  const sccs = components.map((members) => {
    const id = opaque("scc", members);
    for (const member of members) componentByCluster.set(member, id);
    return { schemaVersion: SCHEMA_VERSION, id, memberClusterIds: members, memberCount: members.length, cyclicSerialBlocker: members.length > 1 };
  });
  const prerequisites = new Map(sccs.map((item) => [item.id, new Set()]));
  for (const edge of hard) {
    const from = componentByCluster.get(edge.from);
    const to = componentByCluster.get(edge.to);
    if (from !== to) prerequisites.get(from).add(to);
  }
  const layerMemo = new Map();
  function layer(id) {
    if (layerMemo.has(id)) return layerMemo.get(id);
    const value = prerequisites.get(id).size ? 1 + Math.max(...[...prerequisites.get(id)].map(layer)) : 0;
    layerMemo.set(id, value);
    return value;
  }
  for (const scc of sccs) {
    scc.prerequisiteSccIds = [...prerequisites.get(scc.id)].sort();
    scc.scheduleLayer = layer(scc.id);
  }
  const scheduleLayers = [];
  for (const scc of sccs) {
    while (scheduleLayers.length <= scc.scheduleLayer) scheduleLayers.push([]);
    scheduleLayers[scc.scheduleLayer].push(scc.id);
  }
  for (const row of scheduleLayers) row.sort();
  return {
    hardEdges: hard.sort(edgeOrder),
    nonblockingEdges: nonblocking.sort(edgeOrder),
    sccs: sccs.sort((a, b) => a.id.localeCompare(b.id)),
    schedule: {
      schemaVersion: SCHEMA_VERSION,
      edgeDirection: "dependent-to-prerequisite",
      hardEdgeTypes: [...HARD_EDGE_TYPES].sort(),
      nonblockingEdgeTypes: [...NONBLOCKING_EDGE_TYPES].sort(),
      layers: scheduleLayers.map((sccIds, index) => ({ index, sccIds })),
      cyclicSerialBlockerSccIds: sccs.filter((item) => item.cyclicSerialBlocker).map((item) => item.id).sort(),
      immediatelyParallelClusterIds: sccs.filter((item) => item.scheduleLayer === 0 && item.memberCount === 1).flatMap((item) => item.memberClusterIds).sort(),
    },
  };
}

function edgeOrder(a, b) {
  return canonical([a.from, a.to, a.type]).localeCompare(canonical([b.from, b.to, b.type]));
}

async function writeJsonlSharded(output, stem, records) {
  const shards = [];
  let lines = [];
  let bytes = 0;
  let rows = 0;
  async function flush() {
    const body = lines.join("");
    const compressed = gzipSync(Buffer.from(body), { level: 9, mtime: 0 });
    const name = `${stem}-${String(shards.length).padStart(3, "0")}.jsonl.gz`;
    await writeFile(join(output, name), compressed);
    shards.push({
      name,
      rows,
      compressedBytes: compressed.length,
      compressedSha256: digest(compressed),
      uncompressedBytes: Buffer.byteLength(body),
      uncompressedSha256: digest(body),
    });
    lines = [];
    bytes = 0;
    rows = 0;
  }
  for (const record of records) {
    const value = `${canonical(record)}\n`;
    const size = Buffer.byteLength(value);
    if (lines.length && bytes + size > OUTPUT_SHARD_MAX_UNCOMPRESSED_BYTES) await flush();
    lines.push(value);
    bytes += size;
    rows += 1;
  }
  if (lines.length || shards.length === 0) await flush();
  return shards;
}

async function writeJson(path, value) {
  const body = `${JSON.stringify(value, null, 2)}\n`;
  await writeFile(path, body);
  return { name: basename(path), bytes: Buffer.byteLength(body), sha256: digest(body) };
}

export async function generate(options) {
  const ledger = await json(options.portfolioLedger);
  assert(ledger.schemaVersion === 1 && ledger.ledgerKind === "portfolio-seed", "unsupported portfolio ledger");
  const providers = await json(options.providers);
  assert(providers.target.sageCommit === ledger.target.sageCommit, "provider decisions target a different Sage commit");
  assert(providers.target.sagejsCommit === ledger.target.sagejsCommit, "provider decisions target a different Sage.js commit");
  const sphinx = await readSphinxInput(options.sphinxManifest);
  assert(sphinx.manifest.sageCommit === ledger.target.sageCommit, `Sphinx target commit ${sphinx.manifest.sageCommit} differs from portfolio target ${ledger.target.sageCommit}`);
  let doctests = null;
  if (options.doctestSummary) {
    doctests = await readDoctestInput(options.doctestSummary);
    assert(doctests.summary.sageCommit === ledger.target.sageCommit, `doctest target commit ${doctests.summary.sageCommit} differs from portfolio target ${ledger.target.sageCommit}`);
    assert(doctests.summary.sageVersion === ledger.target.sageVersion, `doctest target version ${doctests.summary.sageVersion} differs from portfolio target ${ledger.target.sageVersion}`);
  }
  assert(doctests || options.allowMissingDoctests, "--doctest-summary is required unless --allow-missing-doctests is explicit");
  const sphinxOccurrenceCount = sphinx.records.length;
  const doctestOccurrenceCount = doctests?.records.length ?? 0;
  const occurrences = [...sphinx.records, ...(doctests?.records ?? [])].sort((a, b) => a.id.localeCompare(b.id));
  sphinx.records.length = 0;
  if (doctests) doctests.records.length = 0;
  assert(new Set(occurrences.map((item) => item.id)).size === occurrences.length, "occurrence IDs are not unique");
  const operations = canonicalizeOperations(occurrences, ledger);
  const proposals = proposeClusters(operations);
  const overlay = options.reviewOverlay ? await json(options.reviewOverlay) : {
    schemaVersion: SCHEMA_VERSION,
    reviewKind: "m1-cluster-review",
    target: ledger.target,
    clusters: [],
    unresolved: [],
    dependencyEdges: [],
  };
  assert(canonical(overlay.target) === canonical(ledger.target), "review target differs from portfolio target");
  const reviewed = applyReview(occurrences, operations, proposals, overlay);
  const portfolioIds = new Set(ledger.records.map((item) => item.id));
  for (const cluster of reviewed.clusters) assert(portfolioIds.has(cluster.portfolioId), `${cluster.id}: unknown portfolioId ${cluster.portfolioId}`);
  const graph = dependencyAnalysis(reviewed.clusters, overlay.dependencyEdges ?? [], providers);
  const operationById = new Map(operations.map((item) => [item.id, item]));
  const proposedOperationIds = proposals.flatMap((item) => item.operationIds);
  assert(proposedOperationIds.length === operations.length && new Set(proposedOperationIds).size === operations.length, "proposal operation frame has omissions or duplicates");
  const proposedOccurrenceCount = operations.reduce((sum, item) => sum + item.occurrenceIds.length, 0);
  assert(proposedOccurrenceCount === occurrences.length, "proposal occurrence frame has omissions or duplicates");
  const reviewedValues = [...reviewed.assignmentByOccurrence.values()];
  const reviewedAssigned = reviewedValues.filter((item) => item.disposition === "assigned").length;
  const reviewedUnresolved = reviewedValues.filter((item) => item.disposition === "unresolved").length;
  const unreviewed = occurrences.length - reviewed.assignmentByOccurrence.size;

  const output = resolve(options.output);
  assert(dirname(output) !== output && output !== resolve(process.cwd()), `refusing unsafe output path: ${output}`);
  await rm(output, { recursive: true, force: true });
  await mkdir(output, { recursive: true });
  const artifacts = [];
  artifacts.push(...await writeJsonlSharded(output, "input-occurrences", occurrences));
  artifacts.push(...await writeJsonlSharded(output, "canonical-operations", operations));
  artifacts.push(...await writeJsonlSharded(output, "proposed-clusters", proposals));
  const proposedAssignmentArtifacts = await writeJsonlSharded(output, "proposed-assignments", proposalAssignmentRecords(proposals, operationById));
  assert(proposedAssignmentArtifacts.reduce((sum, item) => sum + item.rows, 0) === occurrences.length, "serialized proposal assignment frame differs");
  artifacts.push(...proposedAssignmentArtifacts);
  artifacts.push(...await writeJsonlSharded(output, "reviewed-clusters", reviewed.clusters));
  const reviewedAssignmentArtifacts = await writeJsonlSharded(output, "reviewed-assignments", reviewAssignmentRecords(occurrences, reviewed.assignmentByOccurrence));
  assert(reviewedAssignmentArtifacts.reduce((sum, item) => sum + item.rows, 0) === occurrences.length, "serialized reviewed assignment frame differs");
  artifacts.push(...reviewedAssignmentArtifacts);
  artifacts.push(...await writeJsonlSharded(output, "hard-dependency-edges", graph.hardEdges));
  artifacts.push(...await writeJsonlSharded(output, "nonblocking-dependency-edges", graph.nonblockingEdges));
  artifacts.push(...await writeJsonlSharded(output, "dependency-sccs", graph.sccs));
  artifacts.push(await writeJson(join(output, "schedule.json"), graph.schedule));
  const manifest = {
    schemaVersion: SCHEMA_VERSION,
    artifactKind: "m1-capability-clusters",
    target: ledger.target,
    authority: {
      occurrences: "exact-adapted-input-frames",
      canonicalOperations: "deterministic-generated-identities",
      proposals: "generated-not-reviewed",
      reviewedClusters: "explicit-review-overlay-only",
      dependencyEdges: "explicit-review-overlay-only",
    },
    inputCompleteness: { documentedPublicSymbols: true, nativeDoctests: Boolean(doctests) },
    inputs: {
      portfolioLedger: { path: options.portfolioLedger, ...(await fileReceipt(options.portfolioLedger)) },
      providers: { path: options.providers, ...(await fileReceipt(options.providers)) },
      sphinx: sphinx.receipt,
      nativeDoctests: doctests?.receipt ?? null,
      reviewOverlay: options.reviewOverlay ? { path: options.reviewOverlay, ...(await fileReceipt(options.reviewOverlay)) } : null,
    },
    outputCompression: {
      algorithm: "gzip",
      level: 9,
      mtime: 0,
      headerFilename: "",
      shardMaxUncompressedBytes: OUTPUT_SHARD_MAX_UNCOMPRESSED_BYTES,
    },
    counts: {
      occurrences: occurrences.length,
      documentedPublicSymbolOccurrences: sphinxOccurrenceCount,
      nativeDoctestOccurrences: doctestOccurrenceCount,
      canonicalOperations: operations.length,
      generatedProposals: proposals.length,
      reviewedClusters: reviewed.clusters.length,
      reviewedAssignedOccurrences: reviewedAssigned,
      reviewedUnresolvedOccurrences: reviewedUnresolved,
      unreviewedOccurrences: unreviewed,
      orphanOccurrences: 0,
      hardDependencyEdges: graph.hardEdges.length,
      nonblockingDependencyEdges: graph.nonblockingEdges.length,
      dependencySccs: graph.sccs.length,
      cyclicSerialBlockerSccs: graph.sccs.filter((item) => item.cyclicSerialBlocker).length,
    },
    gates: {
      allInputFramesPresent: Boolean(doctests),
      exactlyOneReviewedAssignmentOrTypedUnresolved: unreviewed === 0,
      zeroOrphans: proposedOccurrenceCount === occurrences.length,
      m1ClusterGatePassed: Boolean(doctests) && unreviewed === 0,
    },
    artifacts,
  };
  await writeJson(join(output, "manifest.json"), manifest);
  return manifest;
}

function parseArguments(argv) {
  const options = { allowMissingDoctests: false, check: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--allow-missing-doctests") options.allowMissingDoctests = true;
    else if (argument === "--check") options.check = true;
    else if (argument.startsWith("--")) {
      const key = argument.slice(2).replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
      options[key] = argv[++index];
    } else throw new Error(`unexpected argument ${argument}`);
  }
  for (const key of ["portfolioLedger", "providers", "sphinxManifest", "output"]) assert(options[key], `--${key.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)} is required`);
  return options;
}

async function compareDirectories(expected, actual) {
  const expectedNames = (await readdir(expected)).sort();
  const actualNames = (await readdir(actual)).sort();
  assert(canonical(actualNames) === canonical(expectedNames), `generated artifact names drift: ${canonical(actualNames)} != ${canonical(expectedNames)}`);
  for (const name of expectedNames) {
    const left = await readFile(join(expected, name));
    const right = await readFile(join(actual, name));
    assert(left.equals(right), `generated cluster artifact drift: ${join(expected, name)}`);
  }
}

async function runCommand(options) {
  if (!options.check) return generate(options);
  const expected = resolve(options.output);
  assert(existsSync(expected), `--check output does not exist: ${expected}`);
  const temporary = await mkdtemp(join(tmpdir(), "sage-m1-cluster-check-"));
  try {
    const manifest = await generate({ ...options, check: false, output: join(temporary, "actual") });
    await compareDirectories(expected, join(temporary, "actual"));
    return manifest;
  } finally {
    await rm(temporary, { recursive: true, force: true });
  }
}

const thisFile = fileURLToPath(import.meta.url);
if (process.argv[1] && resolve(process.argv[1]) === resolve(thisFile)) {
  const options = parseArguments(process.argv.slice(2));
  runCommand(options).then((manifest) => {
    console.log(`M1 clustering ${options.check ? "check passed for" : "generated"} ${manifest.counts.canonicalOperations} operations and ${manifest.counts.generatedProposals} unreviewed proposals`);
  }).catch((error) => {
    console.error(error.stack ?? error.message);
    process.exitCode = 1;
  });
}

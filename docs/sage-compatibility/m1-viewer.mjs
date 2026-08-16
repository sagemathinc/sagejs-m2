const PAGE_SIZE = 50;

const DEFAULT_MANIFESTS = [
  { id: "sage", label: "Sage 10.9", url: "generated/sage-10.9/manifest.json" },
  { id: "sagejs", label: "Sage.js", url: "generated/sagejs-950f0134/manifest.json" },
  { id: "sphinx", label: "Sphinx Python-domain", url: "generated/sage-10.9/sphinx/sphinx-manifest.json" },
  { id: "clusters", label: "M1 clusters", url: "generated/sage-10.9/clusters/manifest.json" },
];

const COLUMN_SETS = {
  package: [
    ["Package", "name"],
    ["Type", "declared.type"],
    ["Version", "declared.version"],
    ["Role", "documentation.rolePhrase"],
    ["Dependencies", "$dependencies"],
    ["Policy", "$policy"],
  ],
  export: [
    ["Module", "module"],
    ["Path", "path"],
    ["Public names", "$publicNames"],
    ["Direct", "$directBindings"],
    ["Stars", "$starImports"],
    ["Unresolved", "$unresolved"],
  ],
  surface: [
    ["Name", "name"],
    ["Module", "module"],
    ["Surface", "surfaceKind"],
    ["Kind", "kind"],
    ["Compatibility", "declaredSageCompatibility.status"],
    ["Providers", "$providers"],
  ],
  evidence: [
    ["Evidence ID", "id"],
    ["Kind", "evidenceKind"],
    ["Authority", "authority"],
    ["Execution", "execution.status"],
    ["Unresolved", "$unresolved"],
  ],
  provider: [
    ["Fact ID", "id"],
    ["Kind", "factKind"],
    ["Authority", "authority"],
    ["Source", "source.path"],
    ["Unresolved", "$unresolved"],
  ],
  link: [
    ["Sage.js", "sagejsName"],
    ["Module", "sagejsModule"],
    ["Match", "matchKind"],
    ["Confidence", "confidence"],
    ["Candidates", "$candidates"],
    ["Semantic proof", "semanticCompatibilityInferred"],
  ],
  sphinx: [
    ["Name", "$identity"],
    ["Object type", "$objectType"],
    ["Documented by", "$module"],
    ["Rendered source", "$source"],
    ["Status", "$status"],
  ],
  cluster: [
    ["Operation / cluster", "$identity"],
    ["Status", "$status"],
    ["Portfolio", "$portfolio"],
    ["Size", "$size"],
    ["Source", "$source"],
  ],
  canonical_operation: [
    ["Operation", "$identity"],
    ["Type", "$objectType"],
    ["Status", "$status"],
    ["Portfolio", "$portfolio"],
    ["Occurrences", "$size"],
    ["Source module", "$source"],
  ],
  proposal_assignment: [
    ["Occurrence", "$identity"],
    ["Proposal", "$source"],
    ["Status", "$status"],
    ["Record type", "$objectType"],
  ],
  review_assignment: [
    ["Occurrence", "$identity"],
    ["Disposition", "$status"],
    ["Reason", "$reason"],
    ["Record type", "$objectType"],
  ],
  doctest: [
    ["Test", "$identity"],
    ["Source", "$source"],
    ["Line", "$line"],
    ["Classification", "$status"],
    ["Input", "$input"],
  ],
  generic: [
    ["Identity", "$identity"],
    ["Kind", "$objectType"],
    ["Module", "$module"],
    ["Source", "$source"],
    ["Status", "$status"],
  ],
};

export function parseJsonl(text) {
  const records = [];
  const errors = [];
  text.split(/\r?\n/).forEach((line, index) => {
    if (!line.trim()) return;
    try {
      records.push(JSON.parse(line));
    } catch (error) {
      errors.push({ line: index + 1, message: error.message });
    }
  });
  if (errors.length) {
    const preview = errors.slice(0, 3).map(({ line, message }) => `line ${line}: ${message}`).join("; ");
    throw new Error(`Invalid JSONL (${errors.length} bad line${errors.length === 1 ? "" : "s"}): ${preview}`);
  }
  return records;
}

export function getPath(record, path) {
  if (!path || path.startsWith("$")) return undefined;
  return path.split(".").reduce((value, key) => value?.[key], record);
}

export function classifyDataset(name = "") {
  const lower = name.toLowerCase();
  if (lower.includes("package-manifest")) return "package";
  if (lower.includes("public-export")) return "export";
  if (lower.includes("sagejs-surface")) return "surface";
  if (lower.includes("sagejs-evidence")) return "evidence";
  if (lower.includes("provider-platform")) return "provider";
  if (lower.includes("sagejs-sage-link")) return "link";
  if (lower.includes("proposed-assignment")) return "proposal_assignment";
  if (lower.includes("reviewed-assignment")) return "review_assignment";
  if (lower.includes("canonical-operation")) return "canonical_operation";
  if (lower.includes("sphinx") || lower.includes("python-domain") || lower.includes("documented-module-directive")) return "sphinx";
  if (lower.includes("doctest")) return "doctest";
  if (lower.includes("cluster") || lower.includes("operation") || lower.includes("dependency") || lower.includes("scc")) return "cluster";
  return "generic";
}

export function artifactSources(artifact, baseUrl = "") {
  const pieces = artifact.shards ?? artifact.parts ?? artifact.files;
  const raw = Array.isArray(pieces) && pieces.length ? pieces : [artifact];
  return raw.map((piece, index) => {
    const item = typeof piece === "string" ? { name: piece } : piece;
    const name = item.name ?? item.path ?? item.url;
    if (!name) throw new Error(`Artifact shard ${index + 1} has no name, path, or URL`);
    return {
      ...item,
      name,
      url: new URL(name, baseUrl).href,
      rows: item.rows ?? (raw.length === 1 ? artifact.rows : undefined),
      bytes: item.bytes ?? item.compressedBytes ?? (raw.length === 1 ? artifact.bytes ?? artifact.compressedBytes : undefined),
      sha256: item.sha256 ?? item.compressedSha256 ?? (raw.length === 1 ? artifact.sha256 ?? artifact.compressedSha256 : undefined),
      uncompressedBytes: item.uncompressedBytes ?? (raw.length === 1 ? artifact.uncompressedBytes : undefined),
      uncompressedSha256: item.uncompressedSha256 ?? (raw.length === 1 ? artifact.uncompressedSha256 : undefined),
    };
  });
}

export function groupNumberedArtifacts(artifacts) {
  const groups = new Map();
  const order = [];
  for (const artifact of artifacts) {
    const match = artifact.name?.match(/^(.*?)-(\d{3})(\.jsonl\.gz)$/i);
    const key = match ? `${match[1]}${match[3]}` : Symbol(artifact.name);
    if (!groups.has(key)) {
      groups.set(key, { match, artifacts: [] });
      order.push(key);
    }
    groups.get(key).artifacts.push(artifact);
  }
  return order.map((key) => {
    const group = groups.get(key);
    if (!group.match || group.artifacts.length === 1) return group.artifacts[0];
    return {
      name: `${group.match[1]}-shards${group.match[3]}`,
      rows: group.artifacts.reduce((sum, item) => sum + (item.rows ?? 0), 0),
      compressedBytes: group.artifacts.reduce((sum, item) => sum + (item.compressedBytes ?? item.bytes ?? 0), 0),
      shards: group.artifacts,
    };
  });
}

export function formatValue(value) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (Array.isArray(value)) {
    if (!value.length) return "—";
    return value.map((item) => typeof item === "object" ? compactIdentity(item) : String(item)).join(", ");
  }
  if (typeof value === "object") return compactIdentity(value);
  return String(value);
}

function firstDefined(...values) {
  return values.find((value) => value !== undefined && value !== null && value !== "");
}

function compactIdentity(value) {
  if (value === null || value === undefined) return "—";
  if (typeof value !== "object") return String(value);
  return String(firstDefined(value.name, value.id, value.path, value.module, value.target, value.kind, JSON.stringify(value)));
}

function count(record, key) {
  const value = record?.[key];
  return Array.isArray(value) ? value.length : typeof value === "number" ? value : value ? 1 : 0;
}

export function packageWarnings(record) {
  const paths = record?.policyEvidence?.forbiddenDependencyPaths ?? [];
  const forbiddenProvider = Boolean(record?.policyEvidence?.forbiddenProviderPackage);
  return {
    warning: forbiddenProvider || Boolean(paths.length),
    forbiddenProvider,
    paths,
  };
}

export function computedValue(record, key) {
  if (!key.startsWith("$")) return getPath(record, key);
  switch (key) {
    case "$dependencies": return (record.dependencyDeclarations ?? []).flatMap((entry) => entry.tokens ?? []).filter((token) => token.kind === "package").map((token) => token.target);
    case "$policy": {
      const warning = packageWarnings(record);
      if (!warning.warning) return "clear";
      return [warning.forbiddenProvider ? "FORBIDDEN PROVIDER" : null, warning.paths.length ? `FORBIDDEN PATH (${warning.paths.length})` : null].filter(Boolean).join(" · ");
    }
    case "$publicNames": return count(record, "resolvedPublicNames");
    case "$directBindings": return count(record, "directBindings");
    case "$starImports": return count(record, "starImports");
    case "$unresolved": return count(record, "unresolvedReasons") || count(record, "unresolved") || count(record, "unresolvedStarImports");
    case "$providers": return record.backendLabels ?? record.providers ?? [];
    case "$candidates": return count(record, "candidates");
    case "$identity": return firstDefined(record.name, record.publicName, record.doctestName, record.occurrenceId, record.fullName, record.canonicalName, record.owner, record.id, record.module, record.path);
    case "$objectType": return firstDefined(record.objectType, record.proposalId ? "proposed-assignment" : undefined, record.disposition ? "reviewed-assignment" : undefined, record.kind, record.type, record.domain, record.factKind, record.evidenceKind);
    case "$module": return firstDefined(record.documentedByModule, record.module, record.sageModule, record.sourceModule, record.owner);
    case "$source": return firstDefined(record.renderedSource, record.source?.path, record.path, record.file, record.provenance?.renderedSource, record.provenance?.path, record.location?.path, record.proposalId, record.affinitySignals?.sourceNeighborhood, record.module, record.publicName);
    case "$status": return firstDefined(record.nativeDisposition, record.disposition, record.status, record.classification, record.reviewStatus, record.authority, record.confidence, record.id && Array.isArray(record.occurrenceIds) ? "canonical-operation" : undefined);
    case "$reason": return firstDefined(record.reasonCode, record.reason, record.unresolvedReason);
    case "$operations": return count(record, "operations") || count(record, "members") || count(record, "operationIds");
    case "$size": return firstDefined(record.operationCount, record.occurrenceCount, count(record, "operationIds") || undefined, count(record, "occurrenceIds") || undefined, count(record, "members") || undefined);
    case "$portfolio": return firstDefined(record.portfolioId, record.proposedPortfolioId, record.portfolio);
    case "$line": return firstDefined(record.line, record.source?.line, record.location?.line);
    case "$input": return firstDefined(record.input, record.sourceText, typeof record.source === "string" ? record.source : undefined, record.example?.source);
    default: return undefined;
  }
}

export function recordSearchText(record, field = "") {
  const value = field ? computedValue(record, field) : record;
  return (typeof value === "string" ? value : JSON.stringify(value ?? "")).toLocaleLowerCase();
}

export function filterRecords(records, query = "", field = "", fieldValue = "") {
  const needle = query.trim().toLocaleLowerCase();
  const fieldNeedle = fieldValue.trim().toLocaleLowerCase();
  return records.filter((record) => {
    if (needle && !recordSearchText(record).includes(needle)) return false;
    return !(field && fieldNeedle) || recordSearchText(record, field).includes(fieldNeedle);
  });
}

export function columnsFor(name) {
  return COLUMN_SETS[classifyDataset(name)];
}

export function manifestDatasets(manifest, manifestUrl, label = "Census") {
  const baseUrl = new URL(".", manifestUrl).href;
  const groups = [{ artifacts: manifest.artifacts ?? [], baseUrl, suffix: "" }];
  for (const [setName, set] of Object.entries(manifest.externalArtifactSets ?? {})) {
    const directory = set.directory ? `${set.directory.replace(/\/$/, "")}/` : "";
    groups.push({ artifacts: set.artifacts ?? [], baseUrl: new URL(directory, baseUrl).href, suffix: ` · ${setName}` });
    if (set.summary?.name) groups.push({ artifacts: [set.summary], baseUrl: new URL(directory, baseUrl).href, suffix: ` · ${setName}` });
  }
  return groups.flatMap((group) => groupNumberedArtifacts(group.artifacts).map((artifact) => ({
      id: `${label}${group.suffix}:${artifact.name}`,
      label: `${label}${group.suffix} · ${artifact.name.replace(/\.jsonl(?:\.gz)?$|\.json(?:\.gz)?$/i, "")}`,
      artifact,
      baseUrl: group.baseUrl,
      kind: classifyDataset(artifact.name),
      sources: artifactSources(artifact, group.baseUrl),
    })));
}

export function summaryCards(manifests) {
  const sage = manifests.sage?.manifest?.counts ?? {};
  const sagejs = manifests.sagejs?.manifest?.counts ?? {};
  const clusters = manifests.clusters?.manifest?.counts ?? {};
  const sphinxArtifacts = manifests.sphinx?.manifest?.artifacts ?? [];
  const sphinxObjects = sphinxArtifacts.find((item) => item.name.includes("python-domain-objects"))?.rows;
  return [
    ["Sage reference areas", sage.referenceAreas],
    ["Documented modules", sage.documentedModules],
    ["Tracked Sage source files", sage.trackedSourceFiles],
    ["Public symbol candidates", sage.publicSymbolCandidates],
    ["Native prompt lines", sage.doctestPromptLines],
    ["Native doctest examples", sage.nativeDoctests?.examples],
    ["Runnable native doctests", sage.nativeDoctests?.runnableExamples],
    ["Sage packages", sage.packageManifests],
    ["Forbidden dependency paths", sage.packageEvidence?.packagesWithForbiddenDependencyPath, "warning"],
    ["sage.all public names", sage.publicExportGraph?.sageAllResolvedPublicNames],
    ["Sage.js surface records", sagejs.surface?.total],
    ["Sage.js evidence records", sagejs.evidence?.total],
    ["Provider/platform facts", sagejs.providerPlatform?.total],
    ["Sage.js → Sage links", sagejs.sageLinks?.total],
    ["Sphinx Python objects", sphinxObjects],
    ["Canonical operations", clusters.canonicalOperations],
    ["Generated cluster proposals", clusters.generatedProposals],
    ["Reviewed clusters", clusters.reviewedClusters],
    ["Unreviewed occurrences", clusters.unreviewedOccurrences, clusters.unreviewedOccurrences ? "warning" : undefined],
  ].filter(([, value]) => value !== undefined);
}

async function sha256Hex(bytes, cryptoImpl) {
  if (!cryptoImpl?.subtle) throw new Error("SHA-256 verification is required by the manifest, but WebCrypto is unavailable. Use a current browser with WebCrypto enabled.");
  const digest = await cryptoImpl.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function decompressGzip(bytes) {
  if (typeof DecompressionStream === "undefined") {
    throw new Error("This artifact is gzip-compressed, but this browser has no DecompressionStream support. Use a current browser or decompress the .gz file beside the viewer and update the manifest artifact path.");
  }
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

export async function fetchArtifactSource(source, fetchImpl = fetch, cryptoImpl = globalThis.crypto) {
  const response = await fetchImpl(source.url);
  if (!response.ok) throw new Error(`${response.status} ${response.statusText} while loading ${source.url}`);
  const fetched = new Uint8Array(await response.arrayBuffer());
  if (source.bytes !== undefined && fetched.byteLength !== source.bytes) {
    throw new Error(`Byte-count mismatch for ${source.name}: manifest ${source.bytes}, fetched ${fetched.byteLength}`);
  }
  const hash = source.sha256 ? await sha256Hex(fetched, cryptoImpl) : null;
  if (source.sha256 && hash !== source.sha256) {
    throw new Error(`SHA-256 mismatch for ${source.name}: manifest ${source.sha256}, fetched ${hash}`);
  }
  const gzip = fetched[0] === 0x1f && fetched[1] === 0x8b;
  const decoded = gzip ? await decompressGzip(fetched) : fetched;
  const uncompressedHash = source.uncompressedSha256 ? await sha256Hex(decoded, cryptoImpl) : gzip ? null : hash;
  if (source.uncompressedSha256 && uncompressedHash !== source.uncompressedSha256) {
    throw new Error(`Uncompressed SHA-256 mismatch for ${source.name}: manifest ${source.uncompressedSha256}, decoded ${uncompressedHash}`);
  }
  if (source.uncompressedBytes !== undefined && decoded.byteLength !== source.uncompressedBytes) {
    throw new Error(`Uncompressed byte-count mismatch for ${source.name}: manifest ${source.uncompressedBytes}, decoded ${decoded.byteLength}`);
  }
  const text = new TextDecoder().decode(decoded);
  const json = source.name.replace(/\.gz$/i, "").endsWith(".json");
  const parsed = json ? JSON.parse(text) : parseJsonl(text);
  const records = Array.isArray(parsed) ? parsed : [parsed];
  return { records, fetchedBytes: fetched.byteLength, hash, uncompressedHash, gzip };
}

function setText(element, value) { element.textContent = value == null ? "" : String(value); }
function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) setText(node, text);
  return node;
}

function niceNumber(value) { return Number(value).toLocaleString("en-US"); }

export function manifestIdentity(entry) {
  const manifest = entry.manifest;
  if (entry.id === "sage") return `Sage ${manifest.sageVersion ?? ""} @ ${(manifest.sageCommit ?? "").slice(0, 12)}`;
  if (entry.id === "sagejs") return `Sage.js @ ${(manifest.sagejs?.commit ?? "").slice(0, 12)}`;
  if (entry.id === "clusters" || manifest.artifactKind === "m1-capability-clusters") {
    return `M1 clusters · Sage ${(manifest.target?.sageCommit ?? "").slice(0, 12)} · Sage.js ${(manifest.target?.sagejsCommit ?? "").slice(0, 12)}`;
  }
  return `Sphinx ${manifest.sphinx?.environment?.sphinx ?? ""} · ${manifest.artifacts?.length ?? 0} artifacts`;
}

function describeError(error) {
  const fileHint = location.protocol === "file:"
    ? " Browsers block these relative requests from file:// pages; run a static HTTP server as described below."
    : "";
  return `${error.message}.${fileHint}`;
}

function topLevelFields(records, columns) {
  const fields = new Set(columns.map(([, path]) => path));
  for (const record of records.slice(0, 100)) Object.keys(record).forEach((key) => fields.add(key));
  return [...fields].sort();
}

function detailTitle(record) {
  return formatValue(firstDefined(record.name, record.id, record.module, record.path, record.fullName, "Record detail"));
}

function detailEntries(record) {
  const preferred = ["id", "name", "module", "path", "kind", "surfaceKind", "evidenceKind", "factKind", "authority", "signature", "source", "provenance", "limitations", "unresolvedReasons", "policyEvidence"];
  const keys = [...new Set([...preferred.filter((key) => key in record), ...Object.keys(record)])];
  return keys.map((key) => [key, record[key]]);
}

export function createViewer(root = document) {
  const elements = Object.fromEntries([
    "status", "reload", "summaries", "dataset-meta", "controls", "dataset", "search", "field", "field-value", "load", "notice",
    "table-head", "table-body", "previous", "next", "more", "page-status", "detail", "detail-title", "detail-flags", "detail-fields", "detail-json",
  ].map((id) => [id.replaceAll("-", "_"), root.getElementById(id)]));

  const state = { manifests: {}, datasets: [], dataset: null, records: [], filtered: [], page: 0, sourceIndex: 0, loadedSources: [] };

  function notice(message = "", error = false) {
    elements.notice.hidden = !message;
    elements.notice.classList.toggle("error", error);
    setText(elements.notice, message);
  }

  function renderSummaries() {
    elements.summaries.replaceChildren();
    for (const [label, value, tone] of summaryCards(state.manifests)) {
      const card = make("article", `summary-card${tone ? ` ${tone}` : ""}`);
      card.append(make("strong", "", niceNumber(value)), make("span", "", label));
      elements.summaries.append(card);
    }
  }

  function populateDatasets() {
    const current = elements.dataset.value;
    elements.dataset.replaceChildren();
    for (const dataset of state.datasets) {
      const option = make("option", "", dataset.label);
      option.value = dataset.id;
      elements.dataset.append(option);
    }
    if (state.datasets.some((dataset) => dataset.id === current)) elements.dataset.value = current;
    describeDataset();
  }

  function describeDataset() {
    const dataset = state.datasets.find((item) => item.id === elements.dataset.value);
    if (!dataset) return setText(elements.dataset_meta, "No dataset available");
    const rows = dataset.artifact.rows;
    const bytes = dataset.artifact.bytes ?? dataset.artifact.compressedBytes;
    const shards = dataset.sources.length;
    setText(elements.dataset_meta, [
      rows !== undefined ? `${niceNumber(rows)} rows` : null,
      bytes !== undefined ? `${niceNumber(bytes)} bytes` : null,
      shards > 1 ? `${shards} lazy shards` : null,
    ].filter(Boolean).join(" · "));
  }

  async function loadManifests() {
    elements.reload.disabled = true;
    setText(elements.status, "Loading small manifest files only…");
    state.manifests = {};
    state.datasets = [];
    const queryManifests = new URLSearchParams(location.search).getAll("manifest").map((url, index) => ({ id: `custom-${index + 1}`, label: `Custom ${index + 1}`, url }));
    const manifests = [...DEFAULT_MANIFESTS, ...queryManifests];
    const results = await Promise.allSettled(manifests.map(async (definition) => {
      const url = new URL(definition.url, location.href).href;
      const response = await fetch(url);
      if (!response.ok) throw new Error(`${response.status} ${response.statusText} for ${definition.url}`);
      return { ...definition, url, manifest: await response.json() };
    }));
    const failures = [];
    results.forEach((result, index) => {
      if (result.status === "rejected") return failures.push(`${manifests[index].label}: ${result.reason.message}`);
      const entry = result.value;
      state.manifests[entry.id] = entry;
      state.datasets.push(...manifestDatasets(entry.manifest, entry.url, entry.label));
    });
    renderSummaries();
    populateDatasets();
    const identities = Object.values(state.manifests).map(manifestIdentity);
    setText(elements.status, identities.length ? identities.join(" · ") : "No manifests loaded");
    notice(failures.length ? `Some optional manifests were unavailable: ${failures.join("; ")}` : "");
    elements.reload.disabled = false;
  }

  function rebuildFieldChoices() {
    const current = elements.field.value;
    elements.field.replaceChildren(new Option("All fields", ""));
    const columns = columnsFor(state.dataset?.artifact?.name ?? "");
    for (const field of topLevelFields(state.records, columns)) elements.field.append(new Option(field, field));
    if ([...elements.field.options].some((option) => option.value === current)) elements.field.value = current;
  }

  function openDetail(record) {
    setText(elements.detail_title, detailTitle(record));
    elements.detail_flags.replaceChildren();
    const packagePolicy = packageWarnings(record);
    if (packagePolicy.forbiddenProvider) elements.detail_flags.append(make("span", "badge warning", "Forbidden provider package"));
    if (packagePolicy.paths.length) elements.detail_flags.append(make("span", "badge warning", `Forbidden dependency path${packagePolicy.paths.length === 1 ? "" : "s"}: ${packagePolicy.paths.length}`));
    for (const reason of record.unresolvedReasons ?? []) elements.detail_flags.append(make("span", "badge", reason));
    elements.detail_fields.replaceChildren();
    for (const [key, value] of detailEntries(record)) {
      elements.detail_fields.append(make("dt", "", key), make("dd", "", typeof value === "object" ? JSON.stringify(value, null, 2) : formatValue(value)));
    }
    setText(elements.detail_json, JSON.stringify(record, null, 2));
    elements.detail.showModal();
  }

  function renderTable() {
    const columns = columnsFor(state.dataset?.artifact?.name ?? "");
    elements.table_head.replaceChildren();
    const header = make("tr");
    for (const [label] of columns) header.append(make("th", "", label));
    header.append(make("th", "", "Detail"));
    elements.table_head.append(header);
    elements.table_body.replaceChildren();
    const start = state.page * PAGE_SIZE;
    for (const record of state.filtered.slice(start, start + PAGE_SIZE)) {
      const row = make("tr", packageWarnings(record).warning ? "warning-row" : "");
      for (const [, key] of columns) row.append(make("td", "", formatValue(computedValue(record, key))));
      const detailCell = make("td");
      const button = make("button", "record-button", "Inspect");
      button.type = "button";
      button.addEventListener("click", () => openDetail(record));
      detailCell.append(button);
      row.append(detailCell);
      elements.table_body.append(row);
    }
    const totalPages = Math.max(1, Math.ceil(state.filtered.length / PAGE_SIZE));
    elements.previous.disabled = state.page === 0;
    elements.next.disabled = state.page + 1 >= totalPages;
    elements.more.hidden = !state.dataset || state.sourceIndex >= state.dataset.sources.length;
    setText(elements.page_status, state.records.length
      ? `${niceNumber(state.filtered.length)} matching of ${niceNumber(state.records.length)} loaded · page ${state.page + 1} of ${totalPages}`
      : "No records loaded");
  }

  function applyFilters() {
    state.filtered = filterRecords(state.records, elements.search.value, elements.field.value, elements.field_value.value);
    state.page = 0;
    renderTable();
  }

  async function loadNextSource(reset = false) {
    if (reset) {
      state.dataset = state.datasets.find((item) => item.id === elements.dataset.value);
      state.records = [];
      state.filtered = [];
      state.sourceIndex = 0;
      state.loadedSources = [];
    }
    const source = state.dataset?.sources[state.sourceIndex];
    if (!source) return;
    elements.load.disabled = true;
    elements.more.disabled = true;
    notice(`Loading ${source.name}${state.dataset.sources.length > 1 ? ` (shard ${state.sourceIndex + 1} of ${state.dataset.sources.length})` : ""}…`);
    try {
      const loaded = await fetchArtifactSource(source);
      state.records.push(...loaded.records);
      state.sourceIndex += 1;
      state.loadedSources.push({ ...source, ...loaded, records: undefined });
      rebuildFieldChoices();
      applyFilters();
      notice(`${niceNumber(loaded.records.length)} records loaded from ${source.name}. SHA-256 ${loaded.hash ? "verified" : "not available in this browser"}${loaded.gzip ? "; gzip decompressed in the browser" : ""}.`);
    } catch (error) {
      notice(describeError(error), true);
    } finally {
      elements.load.disabled = false;
      elements.more.disabled = false;
    }
  }

  elements.reload.addEventListener("click", loadManifests);
  elements.dataset.addEventListener("change", describeDataset);
  elements.load.addEventListener("click", () => loadNextSource(true));
  elements.more.addEventListener("click", () => loadNextSource(false));
  elements.search.addEventListener("input", applyFilters);
  elements.field.addEventListener("change", applyFilters);
  elements.field_value.addEventListener("input", applyFilters);
  elements.controls.addEventListener("submit", (event) => { event.preventDefault(); applyFilters(); });
  elements.previous.addEventListener("click", () => { state.page -= 1; renderTable(); });
  elements.next.addEventListener("click", () => { state.page += 1; renderTable(); });

  async function initialize() {
    await loadManifests();
    const params = new URLSearchParams(location.search);
    const requestedDataset = params.get("dataset");
    if (requestedDataset) {
      const match = state.datasets.find(({ id, artifact }) => id === requestedDataset || artifact.name === requestedDataset);
      if (match) {
        elements.dataset.value = match.id;
        describeDataset();
      }
    }
    if (params.get("autoload") === "1" && elements.dataset.value) {
      await loadNextSource(true);
      if (params.has("search")) elements.search.value = params.get("search");
      if (params.has("field")) elements.field.value = params.get("field");
      if (params.has("value")) elements.field_value.value = params.get("value");
      applyFilters();
      const requestedPage = Math.max(1, Number.parseInt(params.get("page") ?? "1", 10) || 1);
      state.page = Math.min(requestedPage - 1, Math.max(0, Math.ceil(state.filtered.length / PAGE_SIZE) - 1));
      renderTable();
      if (params.has("detail")) {
        const detailIndex = Number.parseInt(params.get("detail"), 10);
        if (Number.isInteger(detailIndex) && state.filtered[detailIndex]) openDetail(state.filtered[detailIndex]);
      }
    }
  }

  renderTable();
  state.ready = initialize().catch((error) => {
    setText(elements.status, "Manifest loading failed");
    notice(describeError(error), true);
  });
  return state;
}

if (typeof document !== "undefined") createViewer(document);

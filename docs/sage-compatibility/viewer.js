const files = {
  baseline: "baseline.json",
  ledger: "capability-ledger.seed.json",
  providers: "providers.json",
  taxonomy: "taxonomy.json",
  m1: "generated/sage-10.9/manifest.json",
};

const state = {
  data: null,
  view: "capabilities",
  query: "",
  status: "",
  group: "",
};

const byId = (id) => document.getElementById(id);

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = String(text);
  return element;
}

function append(parent, ...children) {
  for (const child of children) if (child) parent.append(child);
  return parent;
}

function pill(text, tone = "") {
  return node("span", `pill ${tone}`.trim(), text);
}

function list(items) {
  const result = node("ul", "compact");
  for (const item of items) result.append(node("li", "", item));
  return result;
}

function section(title, content) {
  const wrapper = document.createDocumentFragment();
  wrapper.append(node("h3", "", title), content);
  return wrapper;
}

function details(title, children) {
  const result = node("details");
  result.append(node("summary", "", title), ...children);
  return result;
}

function normalized(value) {
  return JSON.stringify(value).toLowerCase();
}

function matches(value) {
  return !state.query || normalized(value).includes(state.query.toLowerCase());
}

function setOptions(select, values, label) {
  select.replaceChildren();
  const all = node("option", "", label);
  all.value = "";
  select.append(all);
  for (const value of [...new Set(values)].sort()) {
    const option = node("option", "", value);
    option.value = value;
    select.append(option);
  }
}

function metric(value, label) {
  const card = node("div", "metric");
  append(card, node("strong", "", value), node("span", "", label));
  return card;
}

function renderSummary() {
  const { baseline, ledger, providers, taxonomy, m1 } = state.data;
  const summary = byId("summary");
  summary.replaceChildren(
    metric(taxonomy.areas.length, "Sage reference areas"),
    metric(baseline.sage.census.documentedModuleTargets.toLocaleString(), "documented modules"),
    metric(m1.counts.publicSymbolCandidates.toLocaleString(), "symbol candidates"),
    metric(m1.counts.publicExportGraph.sageAllResolvedPublicNames.toLocaleString(), "sage.all name candidates"),
    metric(m1.counts.doctestPromptLines.toLocaleString(), "doctest prompt locations"),
    metric(ledger.records.length, "seed portfolios"),
    metric(providers.forbiddenRuntimeProviders.length, "forbidden CAS runtimes"),
  );
  byId("snapshot").textContent =
    `Pinned to Sage ${baseline.sage.version} at ${baseline.sage.sourceCommit.slice(0, 10)} and ` +
    `Sage.js at ${baseline.sagejs.sourceCommit.slice(0, 10)}. ` +
    `M1 generator v${m1.generatorVersion}; candidate facts still require the reviews named in its manifest.`;
}

function capabilityCard(record) {
  const card = node("article", "card");
  card.id = `capability-${record.id}`;
  const heading = node("div", "card-header");
  append(
    heading,
    append(node("div"), node("h2", "", record.title), node("div", "identifier", record.id)),
    pill(record.current.state, record.current.state === "partial" ? "warn" : record.current.state === "absent" ? "bad" : "good"),
  );
  const badges = node("div", "pills");
  badges.append(pill(record.current.bestObservedEvidenceGrade));
  for (const queue of record.priority.queues) badges.append(pill(queue));

  const readiness = node("div", "readiness");
  for (const [name, value] of Object.entries(record.readiness)) {
    append(readiness, append(node("div"), node("span", "", name), node("span", "", value)));
  }

  const providerNames = record.implementation.providerDecisions.map((id) => id);
  const oracleNames = record.implementation.historicalOracleDecisions ?? [];
  const implementation = [];
  implementation.push(node("p", "compact", record.implementation.route));
  if (providerNames.length) implementation.push(section("Eligible libraries and policies", list(providerNames)));
  if (oracleNames.length) implementation.push(section("Historical oracles only", list(oracleNames)));

  append(
    card,
    heading,
    badges,
    node("p", "", record.current.summary),
    section("Readiness", readiness),
    details("Implementation, semantics, and decomposition", [
      ...implementation,
      section("Canonical representation", node("p", "compact", record.implementation.canonicalRepresentation)),
      section("Semantics to preserve", list(record.semantics)),
      section("Parallel clusters", list(record.decomposition)),
      section("Sage reference areas", list(record.sageReferenceAreas)),
    ]),
  );
  return card;
}

function providerTone(provider, forbidden) {
  if (forbidden) return "bad";
  if (provider.runtimePolicy === "blocked") return "warn";
  return provider.category.includes("current") || provider.decision.includes("integrated") ? "good" : "";
}

function providerCard(provider) {
  const forbidden = state.data.providers.forbiddenRuntimeProviders.includes(provider.id);
  const card = node("article", "card");
  card.id = `provider-${provider.id}`;
  const header = node("div", "card-header");
  append(
    header,
    append(node("div"), node("h2", "", provider.name), node("div", "identifier", provider.id)),
    pill(forbidden ? "FORBIDDEN RUNTIME" : provider.runtimePolicy === "blocked" ? "BLOCKED" : provider.priority, providerTone(provider, forbidden)),
  );
  const badges = node("div", "pills");
  append(badges, pill(provider.category), pill(provider.decision));
  if (forbidden) badges.append(pill("offline oracle/source only", "bad"));
  const sourceList = node("ul", "compact");
  for (const source of provider.sources) {
    const link = node("a", "", source);
    link.href = source;
    link.rel = "noreferrer";
    append(sourceList, append(node("li"), link));
  }
  append(
    card,
    header,
    badges,
    node("p", "", provider.route),
    section("Runtime boundary", node("p", "compact", provider.publicBoundary)),
    details("Platforms, license, and sources", [
      section("Windows", node("p", "compact", provider.windows)),
      section("Portable", node("p", "compact", provider.portable)),
      section("License", node("p", "compact", provider.license)),
      section("Sources", sourceList),
    ]),
  );
  return card;
}

function dependencyCard(edge, kind) {
  const card = node("article", "card edge-list");
  const title = kind === "capability" ? `${edge.from} → ${edge.to}` : `${edge.from} needs ${edge.to}`;
  append(card, node("h2", "", title), pill(kind === "capability" ? edge.type : "historical provider fact"));
  if (edge.reason) card.append(node("p", "", edge.reason));
  if (kind === "capability") {
    card.append(node("p", "muted compact", "Arrow direction: dependent capability → prerequisite."));
  }
  return card;
}

function configureFilters() {
  const status = byId("status-filter");
  const group = byId("group-filter");
  if (state.view === "capabilities") {
    setOptions(status, state.data.ledger.records.map((record) => record.current.state), "All statuses");
    setOptions(group, state.data.ledger.records.flatMap((record) => record.priority.queues), "All queues");
  } else if (state.view === "providers") {
    setOptions(status, ["eligible", "blocked", "forbidden-runtime"], "All policies");
    setOptions(group, state.data.providers.decisions.map((provider) => provider.category), "All categories");
  } else {
    setOptions(status, ["capability", "historical-provider"], "All edge sets");
    setOptions(group, state.data.ledger.edges.map((edge) => edge.type), "All edge types");
  }
  status.value = "";
  group.value = "";
  state.status = "";
  state.group = "";
}

function render() {
  const content = byId("content");
  let records;
  if (state.view === "capabilities") {
    records = state.data.ledger.records.filter((record) =>
      matches(record) && (!state.status || record.current.state === state.status) &&
      (!state.group || record.priority.queues.includes(state.group)));
    content.className = "card-grid";
    content.replaceChildren(...records.map(capabilityCard));
  } else if (state.view === "providers") {
    const forbidden = state.data.providers.forbiddenRuntimeProviders;
    records = state.data.providers.decisions.filter((provider) => {
      const policy = forbidden.includes(provider.id) ? "forbidden-runtime" : provider.runtimePolicy === "blocked" ? "blocked" : "eligible";
      return matches(provider) && (!state.status || policy === state.status) && (!state.group || provider.category === state.group);
    });
    content.className = "card-grid";
    content.replaceChildren(...records.map(providerCard));
  } else {
    const capabilityEdges = state.data.ledger.edges.map((edge) => ({ edge, kind: "capability" }));
    const providerEdges = state.data.providers.dependencyEdges.map((edge) => ({ edge, kind: "historical-provider" }));
    records = [...capabilityEdges, ...providerEdges].filter(({ edge, kind }) =>
      matches(edge) && (!state.status || kind === state.status) && (!state.group || edge.type === state.group));
    content.className = "card-grid";
    content.replaceChildren(...records.map(({ edge, kind }) => dependencyCard(edge, kind)));
  }
  byId("result-count").textContent = `${records.length} shown`;
}

function selectView(view) {
  state.view = view;
  for (const button of document.querySelectorAll("[data-view]")) {
    button.setAttribute("aria-pressed", String(button.dataset.view === view));
  }
  configureFilters();
  render();
}

async function load() {
  try {
    const entries = await Promise.all(
      Object.entries(files).map(async ([key, path]) => {
        const response = await fetch(path);
        if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
        return [key, await response.json()];
      }),
    );
    state.data = Object.fromEntries(entries);
    renderSummary();
    configureFilters();
    render();
  } catch (error) {
    const target = byId("error");
    target.hidden = false;
    target.textContent =
      `Could not load the survey JSON: ${error.message}\n\n` +
      "Serve this directory over HTTP, for example:\n" +
      "python3 -m http.server --directory docs/sage-compatibility 8000";
  }
}

for (const button of document.querySelectorAll("[data-view]")) {
  button.addEventListener("click", () => selectView(button.dataset.view));
}
byId("search").addEventListener("input", (event) => { state.query = event.target.value.trim(); render(); });
byId("status-filter").addEventListener("change", (event) => { state.status = event.target.value; render(); });
byId("group-filter").addEventListener("change", (event) => { state.group = event.target.value; render(); });

load();

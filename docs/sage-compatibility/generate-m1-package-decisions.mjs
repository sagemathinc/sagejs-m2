#!/usr/bin/env node

import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const INPUT_PATH = resolve(HERE, "generated/sage-10.9/package-manifests.jsonl");
const UNASSIGNED_PATH = resolve(
  HERE,
  "generated/sage-10.9/package-unassigned-tree-entries.jsonl",
);
const PROVIDERS_PATH = resolve(HERE, "providers.json");
const TAXONOMY_PATH = resolve(HERE, "taxonomy.json");
const OUTPUT_PATH = resolve(
  HERE,
  "generated/sage-10.9/package-decisions.seed.jsonl",
);
const SUMMARY_PATH = resolve(
  HERE,
  "generated/sage-10.9/package-decisions.summary.json",
);
const SUMMARY_MD_PATH = resolve(
  HERE,
  "generated/sage-10.9/package-decisions.summary.md",
);

const FORBIDDEN = new Set(["pari", "singular", "gap", "maxima"]);
const FORBIDDEN_PACKAGE_PROVIDER = new Map([
  ["pari", "pari"],
  ["singular", "singular"],
  ["gap", "gap"],
  ["gap3", "gap"],
  ["maxima", "maxima"],
]);
const ACCEPTED_FOCUSED = new Set([
  "gmp",
  "mpfr",
  "mpc",
  "flint",
  "openblas",
  "m4ri",
  "fflas_ffpack",
  "igraph",
]);
const PROVIDER_ID_ALIASES = new Map([["fflas_ffpack", "fflas-ffpack"]]);
const REVIEWER = {
  id: "providers-policy-v1",
  kind: "documented-project-policy",
  date: "2026-08-16",
};
const SPDX_ALLOWLIST = new Set([
  "AGPL-3.0-only",
  "AGPL-3.0-or-later",
  "Apache-2.0",
  "BSD-2-Clause",
  "BSD-3-Clause",
  "CC0-1.0",
  "GPL-2.0-only",
  "GPL-2.0-or-later",
  "GPL-3.0-only",
  "GPL-3.0-or-later",
  "ISC",
  "LGPL-2.0-only",
  "LGPL-2.0-or-later",
  "LGPL-2.1-only",
  "LGPL-2.1-or-later",
  "LGPL-3.0-only",
  "LGPL-3.0-or-later",
  "MIT",
  "MPL-2.0",
]);
const DECISION_FIELDS = [
  "functionalRole",
  "taxonomyPortfolios",
  "featureTags",
  "licenseAssessment",
  "platformAssessment",
  "proposedSagejsRoute",
];

const PORTFOLIO_RULES = [
  ["arithmetic-geometry", /elliptic|arithmetic geometry|moduli space|abelian variet/],
  ["modular-forms", /modular form|modular symbol|hecke|l-function|symmetric power/],
  ["fields-valuations", /number field|function field|galois|p-adic|valuation|real embedded/],
  ["analytic-number-theory", /prime|zeta|l-function|integer factori|number theory/],
  ["exact-arithmetic", /arbitrary precision|multiple.precision|integer matrix|finite field|gf\(2|flint|arithmetic of (?:complex|real)|interval arithmetic/],
  ["linear-algebra", /linear algebra|matrix|blas|lapack|factorization routine/],
  ["polynomials-series", /polynomial|groebner|power series|ore algebra|monomial ideal|boolean ring/],
  ["commutative-algebra", /commutative algebra|ideal|syzy|resolution|algebraic geometry|polynomial system/],
  ["groups-representations", /group|coxeter|representation theor|lie algebra|semigroup|monoid/],
  ["graphs-matroids", /graph|clique|network|tree decomposition|rank-width|matroid/],
  ["polyhedra-discrete-geometry", /polyhed|polytope|convex hull|lattice point|cone|triangulation|integer program|linear optimization/],
  ["topology-homology-knots", /topolog|homology|cohomology|knot|link|braid|3-manifold|surface/],
  ["combinatorics", /combinator|littlewood|finite state|benzenoid|fullerene|rubik|sat solver/],
  ["symbolics-calculus", /symbolic|computer algebra|calculus|expression|quantifier elimination|real algebraic|ode/],
  ["numerical-scientific", /numerical|scientific|optimization|solver|semidefinite|conic|floating.point|statistics/],
  ["plotting", /plot|graphics|viewer|visuali|contour|ray tracing|image/],
  ["coding-crypto-games", /crypt|coding theor|game|sat solver/],
  ["optional-data", /database|table of|data package|fonts/],
  ["object-model", /categor(?:y|ies)|parent|element|coercion|metaclass/],
  ["language-runtime", /compiler|runtime|python|jupyter|notebook|parser|debug|test|async|documentation|sphinx|build system/],
  ["interfaces-distribution", /interface|wrapper|bindings|distribution|package manager|foreign.function|transport|websocket|http|ffi/],
];

const FEATURE_RULES = [
  ["elliptic-curves", /elliptic curve/],
  ["modular-forms", /modular form|modular symbol|hecke/],
  ["l-functions", /l-function|zeta|symmetric power/],
  ["number-fields", /number field/],
  ["galois-groups", /galois/],
  ["integer-factorization", /integer factori|elliptic curve method/],
  ["prime-computation", /prime count|generating primes|prime numbers/],
  ["finite-fields", /finite field|gf\(2/],
  ["exact-linear-algebra", /integer matrix|finite.field matrix|exact linear algebra/],
  ["numerical-linear-algebra", /blas|lapack|floating.point.*matrix/],
  ["groebner-bases", /groebner|polynomial system/],
  ["polynomials", /polynomial|monomial ideal|boolean ring/],
  ["groups", /group|coxeter|semigroup|monoid/],
  ["representation-theory", /representation theor|kazhdan|littlewood/],
  ["graph-algorithms", /graph|clique|planarity|tree decomposition|rank-width/],
  ["matroids", /matroid/],
  ["polyhedra", /polyhed|polytope|convex hull|lattice point|cone/],
  ["optimization", /optimization|solver|integer program|semidefinite|conic/],
  ["topology", /topolog|3-manifold|surface/],
  ["homology", /homology|cohomology/],
  ["knots-links-braids", /knot|link|braid|homfly/],
  ["symbolic-computation", /symbolic|computer algebra|expression/],
  ["numerical-computation", /numerical|floating.point|scientific/],
  ["combinatorial-generation", /generate|combinator|finite state|fullerene|benzenoid/],
  ["sat-solving", /sat solver|picosat|cryptominisat/],
  ["plotting-rendering", /plot|graphics|viewer|visuali|ray tracing/],
  ["mathematical-data", /database|table of|data package/],
];

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function lines(text) {
  return text
    .split("\n")
    .filter((line) => line.length > 0)
    .map((line) => JSON.parse(line));
}

function reason(field, code, detail) {
  return { field, code, detail };
}

function uniqueSorted(values) {
  return [...new Set(values)].sort();
}

function compareString(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function manifestEvidence(record, recordSha256) {
  return {
    kind: "package-manifest-record",
    path: `generated/sage-10.9/package-manifests.jsonl#package=${record.name}`,
    sha256: recordSha256,
  };
}

function providerEvidence(providerId, providersSha256) {
  return {
    kind: "reviewed-provider-decision",
    path: `providers.json#decision=${providerId}`,
    sha256: providersSha256,
  };
}

function searchableText(record) {
  return [
    record.name,
    record.documentation?.title,
    record.documentation?.rolePhrase,
    record.documentation?.description?.text,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}

function classificationText(record) {
  return [record.name, record.documentation?.title, record.documentation?.rolePhrase]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
}

function inferFunctionalRole(record, provider) {
  const text = searchableText(record);
  if (FORBIDDEN_PACKAGE_PROVIDER.has(record.name)) return "forbidden-whole-system-runtime";
  if (/^database_|_db(?:_|$)|data package|database|table of/.test(text)) {
    return "mathematical-data";
  }
  if (record.declared?.markers?.math) {
    if (/python (?:interface|bindings|wrapper)|interface to|wrapper for|bindings for/.test(text)) {
      return "mathematical-language-binding";
    }
    if (/solver|optimization|linear program|semidefinite|conic/.test(text)) {
      return "mathematical-solver";
    }
    if (provider?.category === "focused-library" || /\blibrar|callable library|arithmetic/.test(text)) {
      return "focused-mathematical-library";
    }
    return "mathematical-application-or-package";
  }
  if (/^_|bootstrap|prerequisite|downstream package|distribution/.test(text)) {
    return "distribution-meta-package";
  }
  if (/sphinx|documentation|docutils|theme|bibtex|tex system|pandoc/.test(text)) {
    return "documentation-tooling";
  }
  if (/jupyter|notebook|ipython|kernel|widget/.test(text)) return "interactive-notebook-tooling";
  if (/plot|graphics|image|font|viewer|svg|jpeg|png/.test(text)) return "visualization-runtime";
  if (/build|compiler|cmake|meson|setuptools|wheel|packag|test|debugger|version control/.test(text)) {
    return "build-and-development-tooling";
  }
  return "general-runtime-library";
}

function inferByRules(text, rules) {
  return uniqueSorted(rules.filter(([, pattern]) => pattern.test(text)).map(([name]) => name));
}

function analyzeLicense(text) {
  if (!text) {
    return {
      spdxIdentifiers: [],
      declarationClassification: "absent",
      expressionFlags: ["unrecognized"],
    };
  }
  const explicitTokens = text.match(/\b(?:AGPL|GPL|LGPL|MPL|Apache|BSD|MIT|ISC|CC0)-[0-9A-Za-z.+-]+\b/g) ?? [];
  const lower = text.toLowerCase();
  const compatibilityProse = /\bcompatib(?:le|ility)\b/.test(lower);
  const explicit = explicitTokens.filter(
    (token) => SPDX_ALLOWLIST.has(token) && !(compatibilityProse && /^(?:A?GPL|LGPL)-/.test(token)),
  );
  const customTokens = explicitTokens.filter((token) => !SPDX_ALLOWLIST.has(token));
  const customComponents = [
    ...customTokens,
    ...(text.match(/\bCeCILL(?:-[A-Z])?\b/g) ?? []),
  ];
  const ids = [];
  const add = (condition, id) => {
    if (condition) ids.push(id);
  };
  add(/apache(?: software)? license(?:,?\s*(?:version\s*)?|\s+v)2(?:\.0)?/.test(lower), "Apache-2.0");
  add(/bsd[^\n]{0,40}(?:3[- ]clause|three[- ]clause)/.test(lower), "BSD-3-Clause");
  add(/bsd[^\n]{0,40}(?:2[- ]clause|two[- ]clause)/.test(lower), "BSD-2-Clause");
  add(/\bmit\b/.test(lower), "MIT");
  add(/mozilla public license[^\n]{0,20}2(?:\.0)?|\bmpl[- ]2\.0/.test(lower), "MPL-2.0");
  add(/\bisc license|licensed under isc\b/.test(lower), "ISC");
  add(/cc0|creative commons zero/.test(lower), "CC0-1.0");
  const explicitLgpl = explicit.some((token) => token.startsWith("LGPL-"));
  const explicitGpl = explicit.some((token) => token.startsWith("GPL-"));
  const inferGnu = (prefix, versionPattern) => {
    const match = lower.match(new RegExp(`\\b${prefix}\\b\\s*(?:v(?:ersion)?\\s*)?(${versionPattern})(?!\\.\\d)`));
    if (!match) return null;
    const tail = lower.slice(match.index, match.index + match[0].length + 40);
    const later = /or\s+(?:any\s+)?later|\+/.test(tail);
    const normalized = match[1].includes(".") ? match[1] : `${match[1]}.0`;
    return `${prefix.toUpperCase()}-${normalized}-${later ? "or-later" : "only"}`;
  };
  const inferredLgpl = explicitLgpl || compatibilityProse ? null : inferGnu("lgpl", "2\\.0|2\\.1|3(?:\\.0)?");
  const inferredGpl = explicitGpl || compatibilityProse ? null : inferGnu("gpl", "2(?:\\.0)?|3(?:\\.0)?");
  add(Boolean(inferredLgpl), inferredLgpl);
  add(Boolean(inferredGpl), inferredGpl);
  const spdxIdentifiers = uniqueSorted([...explicit, ...ids]).filter((id) => SPDX_ALLOWLIST.has(id));
  const expressionFlags = [];
  if (customComponents.length) expressionFlags.push("custom-token");
  if (spdxIdentifiers.length > 1) expressionFlags.push("multiple-spdx-candidates");
  if (customComponents.length && spdxIdentifiers.length) expressionFlags.push("compound");
  if (/\bdual licen|\beither\b|\blicensed?\b[^\n]{0,80}\band\b[^\n]{0,80}\blicen/i.test(text)) {
    expressionFlags.push("compound");
  }
  if (!spdxIdentifiers.length) expressionFlags.push("unrecognized");
  const declarationClassification = customComponents.length
    ? "custom-or-ambiguous"
    : spdxIdentifiers.length > 1 || expressionFlags.includes("compound")
      ? "compound-or-multiple"
      : spdxIdentifiers.length === 1
        ? "spdx-single-candidate"
        : "custom-or-ambiguous";
  return {
    spdxIdentifiers,
    declarationClassification,
    expressionFlags: uniqueSorted(expressionFlags),
  };
}

function routeFor(record, provider) {
  const forbiddenPaths = record.policyEvidence?.forbiddenDependencyPaths ?? [];
  if (FORBIDDEN_PACKAGE_PROVIDER.has(record.name)) {
    return {
      route: "offline-oracle-and-source-study-only",
      disposition: "rejected",
      detail: "The whole system is forbidden in the Sage.js runtime and distribution; only source study, offline differential-oracle use, and benchmark comparison are allowed.",
      status: "reviewed",
    };
  }
  if (record.name === "eclib") {
    return {
      route: "fork-remove-forbidden-dependency",
      disposition: "blocked",
      detail: "Investigate a maintained eclib fork that removes PARI. The focused C++ library is ineligible until the forbidden transitive dependency is removed and evidenced.",
      status: "unresolved",
    };
  }
  if (forbiddenPaths.length > 0) {
    return {
      route: "replace-forbidden-dependent-package",
      disposition: "blocked",
      detail: "Port, fork, or replace this package before use; the current Sage package graph reaches a forbidden provider.",
      status: "unresolved",
    };
  }
  if (ACCEPTED_FOCUSED.has(record.name)) {
    return {
      route: "use-focused-library",
      disposition: "accepted",
      detail: provider.route,
      status: "reviewed",
    };
  }
  if (provider?.category === "focused-library") {
    return {
      route: "evaluate-focused-library-or-port",
      disposition: "evaluate",
      detail: provider.route,
      status: "reviewed",
    };
  }
  if (provider?.category === "stateful-cas-engine" || provider?.category === "stateful-language-engine") {
    return {
      route: "evaluate-external-interoperability",
      disposition: "evaluate",
      detail: "Do not embed a second mathematical runtime by default; any independent interoperability must preserve the Sage.js-owned object and execution model.",
      status: "proposed",
    };
  }
  if (/^database_|_db(?:_|$)/.test(record.name) || /data package|database|table of/.test(searchableText(record))) {
    return {
      route: "evaluate-data-import",
      disposition: "evaluate",
      detail: "Evaluate the data format, provenance, license, size, update policy, and whether it should be bundled or fetched separately.",
      status: "proposed",
    };
  }
  if (record.declared?.markers?.math) {
    return {
      route: "evaluate-focused-library-or-port",
      disposition: "evaluate",
      detail: "Determine whether this is a focused library with a narrow boundary; otherwise port the required Sage or published algorithms into Sage.js-owned representations.",
      status: "unresolved",
    };
  }
  return {
    route: "exclude-sage-build-runtime",
    disposition: "not-applicable",
    detail: "This Sage distribution/build dependency is not presumed to be a Sage.js runtime dependency; add it only if a concrete Sage.js capability establishes the need.",
    status: "proposed",
  };
}

function makeRecord(record, rawLine, context) {
  const recordSha256 = sha256(rawLine);
  const baseEvidence = [manifestEvidence(record, recordSha256)];
  const providerId = FORBIDDEN_PACKAGE_PROVIDER.get(record.name) ?? PROVIDER_ID_ALIASES.get(record.name) ?? record.name;
  const provider = context.providersById.get(providerId) ?? null;
  const reviewedEvidence = provider
    ? [providerEvidence(providerId, context.providersSha256)]
    : [];
  const text = classificationText(record);
  const functionalRoleValue = inferFunctionalRole(record, provider);
  const roleReviewed = provider && (FORBIDDEN_PACKAGE_PROVIDER.has(record.name) || provider.category === "focused-library");
  const functionalRoleReasons = roleReviewed
    ? []
    : [reason("functionalRole", "functional-role-needs-review", "The controlled role is a deterministic proposal from the package marker and SPKG role phrase.")];

  let portfolios = inferByRules(text, PORTFOLIO_RULES).filter((value) => context.portfolios.has(value));
  if (!record.declared?.markers?.math) {
    portfolios = portfolios.filter((value) => ["interfaces-distribution", "language-runtime", "optional-data", "plotting"].includes(value));
  }
  const portfolioReasons = portfolios.length
    ? [reason("taxonomyPortfolios", "taxonomy-needs-review", "Keyword-derived portfolio candidates require semantic review.")]
    : [reason("taxonomyPortfolios", "taxonomy-unclassified", "No mechanically safe taxonomy portfolio candidate was found.")];

  const featureTags = record.declared?.markers?.math ? inferByRules(text, FEATURE_RULES) : [];
  const featureReasons = record.declared?.markers?.math
    ? featureTags.length
      ? [reason("featureTags", "feature-tags-need-review", "Feature candidates are grounded in the SPKG description but are not yet mapped to native doctest or runtime evidence.")]
      : [reason("featureTags", "feature-tags-unclassified", "The math marker is present but no controlled feature tag can be assigned safely from package prose.")]
    : [reason("featureTags", "feature-tags-outside-math-priority", "The package is outside the Sage math-marked priority set; an empty seed is not a reviewed assertion that it has no mathematical relevance.")];

  const rawLicense = provider?.license ?? record.documentation?.license?.text ?? null;
  const license = analyzeLicense(rawLicense);
  const spdx = license.spdxIdentifiers;
  const licenseReasons = [];
  if (!spdx.length) {
    licenseReasons.push(reason("licenseAssessment.spdxIdentifiers", "license-spdx-unknown", "No unambiguous SPDX identifier was extracted from the available declaration."));
  }
  if (["compound-or-multiple", "custom-or-ambiguous"].includes(license.declarationClassification)) {
    licenseReasons.push(reason("licenseAssessment.declarationClassification", "license-compound-or-custom-expression", "The preserved declaration is compound, custom, or ambiguous; individual allowlisted SPDX candidates are evidence only."));
  }
  licenseReasons.push(reason("licenseAssessment.clearance", "license-clearance-not-provided", "Neither SPKG prose nor free-text provider policy is structured license and redistribution clearance."));
  licenseReasons.push(reason("licenseAssessment.redistribution", "license-redistribution-needs-review", "Redistribution remains review-required until structured clearance cites its evidence."));
  const redistribution = record.declared?.markers?.has_nonfree_dependencies
    ? "restricted-review-required"
    : spdx.length
      ? "review-required"
      : "unknown";

  const distributionMaps = uniqueSorted(
    (record.platformEvidence ?? [])
      .filter((item) => item.kind === "distribution-package-map")
      .map((item) => item.value),
  );
  const wheelPlatforms = uniqueSorted(
    (record.platformEvidence ?? [])
      .filter((item) => item.kind === "wheel-platform-tag")
      .map((item) => item.platform ?? item.value),
  );
  const platformReviewed = Boolean(provider?.windows && provider?.portable);
  const platformReasons = platformReviewed
    ? []
    : [
        reason("platformAssessment.nativeWindows", "platform-native-windows-unknown", "Distro mappings, wheel tags, and source mentions do not prove a native Windows x64 Sage.js path."),
        reason("platformAssessment.browserWasm", "platform-browser-wasm-unknown", "No reviewed browser/Wasm execution and fallback assessment is available."),
      ];

  const route = routeFor(record, provider);
  const forbiddenPaths = record.policyEvidence?.forbiddenDependencyPaths ?? [];
  const requiresRemoval = forbiddenPaths.length > 0 && !FORBIDDEN_PACKAGE_PROVIDER.has(record.name);
  const routeReasons = [];
  if (requiresRemoval) {
    routeReasons.push(reason("proposedSagejsRoute.forbiddenDependencyRemoval", "forbidden-dependency-removal-not-evidenced", `The current package graph reaches ${uniqueSorted(forbiddenPaths.map((path) => path.provider)).join(", ")}; no removal evidence exists in the M1 input.`));
  }
  if (route.status !== "reviewed" && record.name !== "eclib") {
    routeReasons.push(reason("proposedSagejsRoute", "route-needs-review", "The route is a conservative seed classification and requires review against concrete Sage.js capabilities."));
  }

  const fieldEvidence = roleReviewed ? [...baseEvidence, ...reviewedEvidence] : baseEvidence;
  const unresolved = [
    ...functionalRoleReasons,
    ...portfolioReasons,
    ...featureReasons,
    ...licenseReasons,
    ...platformReasons,
    ...routeReasons,
  ];
  const reviewedFields = [];
  if (roleReviewed) reviewedFields.push("functionalRole");
  if (platformReviewed) reviewedFields.push("platformAssessment");
  if (route.status === "reviewed") reviewedFields.push("proposedSagejsRoute");

  return {
    schemaVersion: 1,
    package: record.name,
    source: {
      artifact: "generated/sage-10.9/package-manifests.jsonl",
      recordSha256,
    },
    priority: {
      tier: forbiddenPaths.length > 0 ? "P0-forbidden-path" : record.declared?.markers?.math ? "P1-mathematics" : "P2-support",
      mathMarked: Boolean(record.declared?.markers?.math),
      forbiddenDependencyPath: forbiddenPaths.length > 0,
    },
    functionalRole: {
      value: functionalRoleValue,
      status: roleReviewed ? "reviewed" : "proposed",
      evidence: fieldEvidence,
      reviewer: roleReviewed ? REVIEWER : null,
      unresolvedReasons: functionalRoleReasons,
    },
    taxonomyPortfolios: {
      values: portfolios,
      status: portfolios.length ? "proposed" : "unresolved",
      evidence: baseEvidence,
      reviewer: null,
      unresolvedReasons: portfolioReasons,
    },
    featureTags: {
      values: featureTags,
      status: record.declared?.markers?.math ? (featureTags.length ? "proposed" : "unresolved") : "unresolved",
      evidence: baseEvidence,
      reviewer: null,
      unresolvedReasons: featureReasons,
    },
    licenseAssessment: {
      spdxIdentifiers: spdx,
      redistribution,
      rawDeclaration: rawLicense,
      declarationClassification: license.declarationClassification,
      expressionFlags: license.expressionFlags,
      clearance: {
        status: "not-provided",
        evidence: [],
      },
      status: spdx.length ? "proposed" : "unresolved",
      evidence: provider?.license ? [...baseEvidence, ...reviewedEvidence] : baseEvidence,
      reviewer: null,
      unresolvedReasons: licenseReasons,
    },
    platformAssessment: {
      nativeWindows: platformReviewed ? provider.windows : "unknown",
      browserWasm: platformReviewed ? provider.portable : "unknown",
      portableFallback: platformReviewed ? provider.portable : "unknown",
      distributionMaps,
      wheelPlatforms,
      status: platformReviewed ? "reviewed" : "unresolved",
      evidence: platformReviewed ? [...baseEvidence, ...reviewedEvidence] : baseEvidence,
      reviewer: platformReviewed ? REVIEWER : null,
      unresolvedReasons: platformReasons,
    },
    proposedSagejsRoute: {
      route: route.route,
      disposition: route.disposition,
      detail: route.detail,
      forbiddenDependencyRemoval: {
        required: requiresRemoval,
        status: requiresRemoval ? "not-evidenced" : "not-required",
        evidence: [],
      },
      status: route.status,
      evidence: provider ? [...baseEvidence, ...reviewedEvidence] : baseEvidence,
      reviewer: route.status === "reviewed" ? REVIEWER : null,
      unresolvedReasons: routeReasons,
    },
    review: {
      overallStatus: unresolved.length === 0 && reviewedFields.length ? "policy-reviewed" : reviewedFields.length ? "partially-reviewed" : unresolved.length ? "unresolved" : "proposed",
      reviewer: reviewedFields.length ? REVIEWER : null,
      reviewedFields: reviewedFields.sort(),
    },
    unresolved,
  };
}

function countBy(records, selector) {
  return Object.fromEntries(
    [...records.reduce((map, record) => {
      const key = selector(record);
      map.set(key, (map.get(key) ?? 0) + 1);
      return map;
    }, new Map()).entries()].sort(([left], [right]) => compareString(left, right)),
  );
}

export function validateDecisionRecords(records, sourceRecords, validPortfolios) {
  if (records.length !== sourceRecords.length) {
    throw new Error(`package decision coverage mismatch: ${records.length} != ${sourceRecords.length}`);
  }
  const sourceNames = sourceRecords.map((record) => record.name).sort();
  const names = records.map((record) => record.package).sort();
  if (new Set(names).size !== names.length) throw new Error("duplicate package decision record");
  if (JSON.stringify(names) !== JSON.stringify(sourceNames)) throw new Error("package decision names do not exactly reconcile with package manifests");
  for (const record of records) {
    for (const portfolio of record.taxonomyPortfolios.values) {
      if (!validPortfolios.has(portfolio)) throw new Error(`${record.package}: unknown taxonomy portfolio ${portfolio}`);
    }
    const removal = record.proposedSagejsRoute.forbiddenDependencyRemoval;
    if (record.priority.forbiddenDependencyPath && !FORBIDDEN_PACKAGE_PROVIDER.has(record.package)) {
      if (!removal.required) throw new Error(`${record.package}: forbidden path must require removal`);
      if (removal.status === "not-required") throw new Error(`${record.package}: forbidden path removal cannot be not-required`);
    }
    if (record.proposedSagejsRoute.disposition === "accepted" && record.priority.forbiddenDependencyPath) {
      if (removal.status !== "evidenced" || removal.evidence.length === 0) {
        throw new Error(`${record.package}: accepted route has an unevidenced transitive forbidden-provider path`);
      }
    }
    if (FORBIDDEN_PACKAGE_PROVIDER.has(record.package)) {
      if (record.proposedSagejsRoute.disposition !== "rejected" || record.proposedSagejsRoute.route !== "offline-oracle-and-source-study-only") {
        throw new Error(`${record.package}: forbidden provider must be rejected for runtime use`);
      }
    }
    for (const identifier of record.licenseAssessment.spdxIdentifiers) {
      if (!SPDX_ALLOWLIST.has(identifier)) throw new Error(`${record.package}: SPDX identifier is not allowlisted: ${identifier}`);
      if (identifier.toLowerCase().includes("compatible")) throw new Error(`${record.package}: compatibility prose is not an SPDX identifier`);
    }
    const clearance = record.licenseAssessment.clearance;
    if (clearance.status !== "cleared" && record.licenseAssessment.status === "reviewed") {
      throw new Error(`${record.package}: free-text license evidence cannot produce reviewed clearance`);
    }
    if (clearance.status === "cleared" && (!clearance.evidence.length || record.licenseAssessment.status !== "reviewed")) {
      throw new Error(`${record.package}: structured clearance needs evidence and reviewed license status`);
    }
    const reviewedFields = [];
    for (const field of DECISION_FIELDS) {
      const decision = record[field];
      if (!decision.status || !Array.isArray(decision.evidence) || !("reviewer" in decision) || !Array.isArray(decision.unresolvedReasons)) {
        throw new Error(`${record.package}: incomplete decision metadata for ${field}`);
      }
      if (decision.status === "reviewed") {
        reviewedFields.push(field);
        if (!decision.reviewer) throw new Error(`${record.package}: reviewed ${field} has no reviewer`);
        if (decision.unresolvedReasons.length) throw new Error(`${record.package}: reviewed ${field} retains unresolved reasons`);
        if (!decision.evidence.some((item) => item.kind === "reviewed-provider-decision")) {
          throw new Error(`${record.package}: reviewed ${field} lacks reviewed decision evidence`);
        }
      } else if (decision.reviewer !== null) {
        throw new Error(`${record.package}: non-reviewed ${field} has a reviewer`);
      }
    }
    reviewedFields.sort();
    if (JSON.stringify(reviewedFields) !== JSON.stringify(record.review.reviewedFields)) {
      throw new Error(`${record.package}: review.reviewedFields does not match field statuses`);
    }
    if (reviewedFields.length > 0 && !record.review.reviewer) throw new Error(`${record.package}: reviewed fields lack an overall reviewer`);
    if (reviewedFields.length === 0 && record.review.reviewer !== null) throw new Error(`${record.package}: overall reviewer exists without reviewed fields`);
    const expectedUnresolved = DECISION_FIELDS.flatMap((field) => record[field].unresolvedReasons);
    if (JSON.stringify(expectedUnresolved) !== JSON.stringify(record.unresolved)) {
      throw new Error(`${record.package}: unresolved list is not the ordered concatenation of field reasons`);
    }
    const expectedOverallStatus = record.unresolved.length === 0 && reviewedFields.length
      ? "policy-reviewed"
      : reviewedFields.length
        ? "partially-reviewed"
        : record.unresolved.length
          ? "unresolved"
          : "proposed";
    if (record.review.overallStatus !== expectedOverallStatus) {
      throw new Error(`${record.package}: overall review status does not match field statuses`);
    }
  }
}

export async function buildPackageDecisions() {
  const [inputText, unassignedText, providersText, taxonomyText] = await Promise.all([
    readFile(INPUT_PATH, "utf8"),
    readFile(UNASSIGNED_PATH, "utf8"),
    readFile(PROVIDERS_PATH, "utf8"),
    readFile(TAXONOMY_PATH, "utf8"),
  ]);
  const rawLines = inputText.split("\n").filter(Boolean);
  const sourceRecords = rawLines.map((line) => JSON.parse(line));
  const providers = JSON.parse(providersText);
  const taxonomy = JSON.parse(taxonomyText);
  const portfolios = new Set(taxonomy.areas.map((area) => area.portfolio));
  const providersById = new Map(providers.decisions.map((decision) => [decision.id, decision]));
  const context = { portfolios, providersById, providersSha256: sha256(providersText) };
  const records = sourceRecords
    .map((record, index) => makeRecord(record, rawLines[index], context))
    .sort((left, right) => compareString(left.package, right.package));
  validateDecisionRecords(records, sourceRecords, portfolios);

  const outputText = `${records.map((record) => JSON.stringify(record)).join("\n")}\n`;
  const unassigned = lines(unassignedText);
  const unresolvedByField = {};
  const unresolvedByCode = {};
  for (const record of records) {
    for (const item of record.unresolved) {
      unresolvedByField[item.field] = (unresolvedByField[item.field] ?? 0) + 1;
      unresolvedByCode[item.code] = (unresolvedByCode[item.code] ?? 0) + 1;
    }
  }
  const summary = {
    schemaVersion: 1,
    generatedAt: "2026-08-16",
    inputs: {
      packageManifests: { path: "generated/sage-10.9/package-manifests.jsonl", sha256: sha256(inputText), records: sourceRecords.length },
      unassignedTreeEntries: { path: "generated/sage-10.9/package-unassigned-tree-entries.jsonl", sha256: sha256(unassignedText), records: unassigned.length },
      providers: { path: "providers.json", sha256: sha256(providersText) },
      taxonomy: { path: "taxonomy.json", sha256: sha256(taxonomyText), portfolios: portfolios.size },
    },
    output: { path: "generated/sage-10.9/package-decisions.seed.jsonl", sha256: sha256(outputText), records: records.length },
    counts: {
      packages: records.length,
      mathMarked: records.filter((record) => record.priority.mathMarked).length,
      forbiddenDependencyPath: records.filter((record) => record.priority.forbiddenDependencyPath).length,
      priorityTier: countBy(records, (record) => record.priority.tier),
      route: countBy(records, (record) => record.proposedSagejsRoute.route),
      disposition: countBy(records, (record) => record.proposedSagejsRoute.disposition),
      overallReviewStatus: countBy(records, (record) => record.review.overallStatus),
      functionalRoleStatus: countBy(records, (record) => record.functionalRole.status),
      taxonomyStatus: countBy(records, (record) => record.taxonomyPortfolios.status),
      featureTagStatus: countBy(records, (record) => record.featureTags.status),
      licenseStatus: countBy(records, (record) => record.licenseAssessment.status),
      structuredLicenseClearances: records.filter((record) => record.licenseAssessment.clearance.status === "cleared").length,
      platformStatus: countBy(records, (record) => record.platformAssessment.status),
      routeStatus: countBy(records, (record) => record.proposedSagejsRoute.status),
      packagesWithAnyUnresolved: records.filter((record) => record.unresolved.length > 0).length,
      unresolvedItems: records.reduce((sum, record) => sum + record.unresolved.length, 0),
      unresolvedByField: Object.fromEntries(Object.entries(unresolvedByField).sort(([left], [right]) => compareString(left, right))),
      unresolvedByCode: Object.fromEntries(Object.entries(unresolvedByCode).sort(([left], [right]) => compareString(left, right))),
    },
    acceptanceInvariants: {
      exactPackageCoverage: true,
      uniquePackageAssignment: true,
      forbiddenProviderFamilies: [...FORBIDDEN].sort(),
      forbiddenProviderPackageRecords: [...FORBIDDEN_PACKAGE_PROVIDER.keys()].sort(),
      forbiddenProviderFamilyCount: FORBIDDEN.size,
      forbiddenProviderPackageRecordCount: FORBIDDEN_PACKAGE_PROVIDER.size,
      reviewedLicensesWithoutStructuredClearance: records.filter((record) => record.licenseAssessment.status === "reviewed" && record.licenseAssessment.clearance.status !== "cleared").length,
      acceptedForbiddenPathsWithoutRemovalEvidence: 0,
      removalEvidenceStandard: "An accepted use/fork route with a current transitive forbidden-provider path must set forbiddenDependencyRemoval.status=evidenced and cite at least one evidence record. The seed supplies no such removal evidence.",
    },
  };
  const summaryText = `${JSON.stringify(summary, null, 2)}\n`;
  const table = (counts) =>
    Object.entries(counts)
      .map(([label, count]) => `| \`${label}\` | ${count} |`)
      .join("\n");
  const summaryMarkdown = `# Sage 10.9 package decision seed

This deterministic M1 layer assigns all **${records.length}** Sage package manifests exactly once. It separates factual evidence from reviewed policy, conservative proposals, and typed unresolved work. It does not accept generated guesses as resolved decisions.

The hard policy is enforced structurally for four provider families: PARI, Singular, GAP, and Maxima. Five whole-system package records are rejected because both GAP and GAP3 represent the forbidden GAP family. All **${summary.counts.forbiddenDependencyPath}** packages whose current dependency graph reaches one of the four families are blocked unless a future reviewed record cites evidence that the forbidden path was removed. In particular, eclib is routed to an explicit fork/removal investigation, not accepted in its current PARI-dependent form.

## Priority coverage

| Priority | Packages |
| --- | ---: |
${table(summary.counts.priorityTier)}

The P0 set is the exact 24-package forbidden-path census. The P1 set contains the remaining math-marked packages; together P0 and P1 cover all ${summary.counts.mathMarked} math-marked records, with overlap assigned to P0.

## Proposed routes

| Route | Packages |
| --- | ---: |
${table(summary.counts.route)}

## Review state

| Overall state | Packages |
| --- | ---: |
${table(summary.counts.overallReviewStatus)}

Every package still has at least one typed unresolved field. This is intentional: package prose and build metadata do not prove Sage.js semantics, license/redistribution clearance, native Windows support, a browser/Wasm fallback, or a final provider choice. License strings in SPKG documents and provider policy are retained as evidence only; this seed contains zero structured redistribution clearances and never turns free text into a reviewed license decision.

| Unresolved reason | Items |
| --- | ---: |
${table(summary.counts.unresolvedByCode)}

The full record schema is in \`package-decisions.schema.json\`; the exact counts, input hashes, output hash, and acceptance invariants are in \`package-decisions.summary.json\`.
`;
  return { records, sourceRecords, portfolios, outputText, summary, summaryText, summaryMarkdown };
}

async function main() {
  const check = process.argv.includes("--check");
  const built = await buildPackageDecisions();
  if (check) {
    const [currentOutput, currentSummary, currentSummaryMarkdown] = await Promise.all([
      readFile(OUTPUT_PATH, "utf8"),
      readFile(SUMMARY_PATH, "utf8"),
      readFile(SUMMARY_MD_PATH, "utf8"),
    ]);
    if (currentOutput !== built.outputText) throw new Error("package decision seed is stale; run generate-m1-package-decisions.mjs");
    if (currentSummary !== built.summaryText) throw new Error("package decision summary is stale; run generate-m1-package-decisions.mjs");
    if (currentSummaryMarkdown !== built.summaryMarkdown) throw new Error("package decision Markdown summary is stale; run generate-m1-package-decisions.mjs");
    process.stdout.write(`package decisions are deterministic and current (${built.records.length} packages)\n`);
    return;
  }
  await Promise.all([
    writeFile(OUTPUT_PATH, built.outputText),
    writeFile(SUMMARY_PATH, built.summaryText),
    writeFile(SUMMARY_MD_PATH, built.summaryMarkdown),
  ]);
  process.stdout.write(`wrote ${built.records.length} package decisions\n`);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((error) => {
    console.error(error.stack ?? error.message);
    process.exitCode = 1;
  });
}

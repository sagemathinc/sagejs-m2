#!/usr/bin/env node

import { createHash } from "node:crypto";
import { gzipSync } from "node:zlib";
import { readFile, writeFile } from "node:fs/promises";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const COMPATIBILITY_ROOT = resolve(HERE, "..");
const DEFAULT_OUTPUT = resolve(
  COMPATIBILITY_ROOT,
  "generated/sage-10.9/package-audit-composite",
);
const MANIFEST_INPUT = resolve(
  COMPATIBILITY_ROOT,
  "generated/sage-10.9/package-manifests.jsonl",
);
const DECISION_INPUT = resolve(
  COMPATIBILITY_ROOT,
  "generated/sage-10.9/package-decisions.seed.jsonl",
);
const SCHEMA_PATH = resolve(HERE, "package-audit-record.schema.json");
const GENERATOR_PATH = fileURLToPath(import.meta.url);
const EXPECTED_PACKAGES = 437;
const SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";

const SOURCE_ARCHIVE_SUFFIXES = [
  ".tar.bz2",
  ".tar.gz",
  ".tar.xz",
  ".tbz2",
  ".tgz",
  ".zip",
];
const ROUTES = new Set([
  "use-focused-library",
  "evaluate-focused-library-or-port",
  "evaluate-data-import",
  "port-sage-or-literature-algorithms",
  "fork-remove-forbidden-dependency",
  "replace-forbidden-dependent-package",
  "offline-oracle-and-source-study-only",
  "evaluate-external-interoperability",
  "exclude-sage-build-runtime",
  "unresolved",
]);
const DISPOSITIONS = new Set([
  "accepted",
  "evaluate",
  "blocked",
  "rejected",
  "not-applicable",
  "unresolved",
]);
const STATUSES = new Set(["reviewed", "proposed", "unresolved"]);

function fail(message) {
  throw new Error(message);
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function countBy(rows, select) {
  const counts = {};
  for (const row of rows) {
    const value = String(select(row));
    counts[value] = (counts[value] ?? 0) + 1;
  }
  return Object.fromEntries(Object.entries(counts).sort(([left], [right]) => compareText(left, right)));
}

function canonicalJson(value) {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  const fields = Object.keys(value)
    .sort(compareText)
    .map((key) => `${JSON.stringify(key)}:${canonicalJson(value[key])}`);
  return `{${fields.join(",")}}`;
}

function parseJsonl(text, label) {
  const rows = [];
  const names = new Set();
  for (const [index, rawLine] of text.split("\n").entries()) {
    if (!rawLine) continue;
    let record;
    try {
      record = JSON.parse(rawLine);
    } catch (error) {
      fail(`${label} line ${index + 1} is not JSON: ${error.message}`);
    }
    const name = label === "package manifests" ? record.name : record.package;
    if (typeof name !== "string" || !name) fail(`${label} line ${index + 1} has no package name`);
    if (names.has(name)) fail(`${label} contains duplicate package ${name}`);
    names.add(name);
    rows.push({ name, rawLine, record, recordSha256: sha256(rawLine) });
  }
  return rows;
}

export function classifyArtifact(artifact) {
  if (!artifact || typeof artifact.value !== "string") return "other";
  const value = artifact.value.toLowerCase();
  if (artifact.wheelTags !== null && artifact.wheelTags !== undefined) return "wheel";
  if (value.endsWith(".whl")) return "wheel";
  if (SOURCE_ARCHIVE_SUFFIXES.some((suffix) => value.endsWith(suffix))) {
    return "source-archive";
  }
  return "other";
}

export function sourceFormClass(artifacts) {
  if (!Array.isArray(artifacts)) fail("declared.artifacts must be an array");
  if (artifacts.length === 0) return "none";
  const classes = new Set(artifacts.map(classifyArtifact));
  if (classes.size === 1) return [...classes][0];
  return "mixed";
}

export function platformRouteClass(decision) {
  const route = decision?.proposedSagejsRoute?.route;
  const disposition = decision?.proposedSagejsRoute?.disposition;
  const status = decision?.platformAssessment?.status;
  if (!ROUTES.has(route)) fail(`unknown proposed Sage.js route ${JSON.stringify(route)}`);
  if (!DISPOSITIONS.has(disposition)) fail(`unknown route disposition ${JSON.stringify(disposition)}`);
  if (!STATUSES.has(status)) fail(`unknown platform assessment status ${JSON.stringify(status)}`);
  return `${route}|${disposition}|platform-${status}`;
}

function validateCompositeRecords(rows, manifestRows, decisionRows) {
  if (rows.length !== EXPECTED_PACKAGES) {
    fail(`expected ${EXPECTED_PACKAGES} composite rows, found ${rows.length}`);
  }
  if (manifestRows.length !== EXPECTED_PACKAGES) {
    fail(`expected ${EXPECTED_PACKAGES} package manifest rows, found ${manifestRows.length}`);
  }
  if (decisionRows.length !== EXPECTED_PACKAGES) {
    fail(`expected ${EXPECTED_PACKAGES} package decision rows, found ${decisionRows.length}`);
  }
  const names = rows.map((row) => row.package);
  if (new Set(names).size !== rows.length) fail("composite contains duplicate packages");
  const sortedNames = [...names].sort(compareText);
  if (names.some((name, index) => name !== sortedNames[index])) {
    fail("composite packages are not sorted bytewise by name");
  }
  const manifestByName = new Map(manifestRows.map((row) => [row.name, row]));
  const decisionByName = new Map(decisionRows.map((row) => [row.name, row]));
  if (manifestByName.size !== manifestRows.length) fail("duplicate package manifest input name");
  if (decisionByName.size !== decisionRows.length) fail("duplicate package decision input name");
  for (const row of rows) {
    const manifest = manifestByName.get(row.package);
    const decision = decisionByName.get(row.package);
    if (!manifest || !decision) fail(`composite package ${row.package} is not in both inputs`);
    if (row.inputRecords.packageManifest.recordSha256 !== manifest.recordSha256) {
      fail(`${row.package}: package manifest record hash drift`);
    }
    if (row.inputRecords.packageDecision.recordSha256 !== decision.recordSha256) {
      fail(`${row.package}: package decision record hash drift`);
    }
    if (decision.record.source?.recordSha256 !== manifest.recordSha256) {
      fail(`${row.package}: decision source hash does not match package manifest record`);
    }
    if (canonicalJson(row.rawEvidence.packageManifest) !== canonicalJson(manifest.record)) {
      fail(`${row.package}: embedded package manifest is not the complete input record`);
    }
    if (canonicalJson(row.rawEvidence.packageDecision) !== canonicalJson(decision.record)) {
      fail(`${row.package}: embedded package decision is not the complete input record`);
    }
    if (canonicalJson(row.unresolved) !== canonicalJson(decision.record.unresolved)) {
      fail(`${row.package}: unresolved fields do not exactly preserve the decision record`);
    }
    if (row.sourceFormClass !== sourceFormClass(manifest.record.declared.artifacts)) {
      fail(`${row.package}: source form class drift`);
    }
    if (row.platformRouteClass !== platformRouteClass(decision.record)) {
      fail(`${row.package}: platform route class drift`);
    }
  }
  const manifestNames = [...manifestByName.keys()].sort(compareText);
  const decisionNames = [...decisionByName.keys()].sort(compareText);
  if (canonicalJson(names) !== canonicalJson(manifestNames)) fail("package manifest omissions detected");
  if (canonicalJson(names) !== canonicalJson(decisionNames)) fail("package decision omissions detected");
}

function gzipDeterministically(bytes) {
  return gzipSync(bytes, { level: 9, mtime: 0 });
}

function inputReceipt(path, bytes, rows) {
  return {
    path,
    bytes: bytes.length,
    sha256: sha256(bytes),
    rows,
  };
}

function outputReceipt(name, compressed, uncompressed, rows) {
  return {
    name,
    rows,
    compression: "gzip-level-9-mtime-0-empty-filename",
    compressedBytes: compressed.length,
    compressedSha256: sha256(compressed),
    uncompressedBytes: uncompressed.length,
    uncompressedSha256: sha256(uncompressed),
  };
}

export async function buildPackageAuditComposite() {
  const [manifestBytes, decisionBytes, schemaBytes, generatorBytes] = await Promise.all([
    readFile(MANIFEST_INPUT),
    readFile(DECISION_INPUT),
    readFile(SCHEMA_PATH),
    readFile(GENERATOR_PATH),
  ]);
  const manifestRows = parseJsonl(manifestBytes.toString("utf8"), "package manifests");
  const decisionRows = parseJsonl(decisionBytes.toString("utf8"), "package decisions");
  const manifestByName = new Map(manifestRows.map((row) => [row.name, row]));
  const decisionByName = new Map(decisionRows.map((row) => [row.name, row]));
  const unionNames = [...new Set([...manifestByName.keys(), ...decisionByName.keys()])].sort(compareText);
  const rows = unionNames.map((name) => {
    const manifest = manifestByName.get(name);
    const decision = decisionByName.get(name);
    if (!manifest) fail(`package ${name} has a decision but no manifest`);
    if (!decision) fail(`package ${name} has a manifest but no decision`);
    if (decision.record.source?.recordSha256 !== manifest.recordSha256) {
      fail(
        `${name}: decision binds ${decision.record.source?.recordSha256 ?? "no hash"}, ` +
          `but manifest record is ${manifest.recordSha256}`,
      );
    }
    return {
      schemaVersion: 1,
      package: name,
      inputRecords: {
        packageManifest: {
          artifact: "generated/sage-10.9/package-manifests.jsonl",
          recordSha256: manifest.recordSha256,
        },
        packageDecision: {
          artifact: "generated/sage-10.9/package-decisions.seed.jsonl",
          recordSha256: decision.recordSha256,
        },
      },
      packageTypeClass: manifest.record.declared.type,
      mathMarkerClass: manifest.record.declared.markers.math,
      sourceFormClass: sourceFormClass(manifest.record.declared.artifacts),
      licenseClass: decision.record.licenseAssessment.declarationClassification,
      platformRouteClass: platformRouteClass(decision.record),
      decisionStatus: {
        overall: decision.record.review.overallStatus,
        license: decision.record.licenseAssessment.status,
        platform: decision.record.platformAssessment.status,
        route: decision.record.proposedSagejsRoute.status,
      },
      unresolved: decision.record.unresolved,
      rawEvidence: {
        packageManifest: manifest.record,
        packageDecision: decision.record,
      },
    };
  });
  validateCompositeRecords(rows, manifestRows, decisionRows);

  const outputBytes = Buffer.from(rows.map((row) => JSON.stringify(row)).join("\n") + "\n");
  const compressed = gzipDeterministically(outputBytes);
  const artifact = outputReceipt("package-audit-records.jsonl.gz", compressed, outputBytes, rows.length);
  const manifest = {
    schemaVersion: 1,
    artifactKind: "m1-package-audit-composite",
    target: { sageVersion: "10.9", sageCommit: SAGE_COMMIT },
    authority: {
      join: "exact package name plus the package-manifest JSONL record SHA-256 stored by the decision",
      rawEvidence: "byte-hash-bound complete parsed records from both generated inputs",
      sourceFormClass: "filename and parsed wheel-tag classification of declared artifacts only",
      platformRouteClass:
        "literal decision route, disposition, and platform-assessment status; it is not a platform-support claim",
    },
    inputs: {
      packageManifests: inputReceipt(
        "generated/sage-10.9/package-manifests.jsonl",
        manifestBytes,
        manifestRows.length,
      ),
      packageDecisions: inputReceipt(
        "generated/sage-10.9/package-decisions.seed.jsonl",
        decisionBytes,
        decisionRows.length,
      ),
      schema: inputReceipt(
        "package-audit-composite/package-audit-record.schema.json",
        schemaBytes,
        null,
      ),
      generator: inputReceipt("package-audit-composite/generate.mjs", generatorBytes, null),
    },
    classificationRules: {
      sourceFormClass: {
        values: ["none", "source-archive", "wheel", "mixed", "other"],
        none: "no declared artifacts",
        wheel: "every declared artifact has parsed wheel tags or a .whl suffix",
        sourceArchive: `every declared artifact has one of: ${SOURCE_ARCHIVE_SUFFIXES.join(", ")}`,
        mixed: "declared artifacts span more than one artifact class",
        other: "every declared artifact is present but is neither a recognized source archive nor a wheel",
      },
      platformRouteClass:
        "<proposedSagejsRoute.route>|<proposedSagejsRoute.disposition>|platform-<platformAssessment.status>",
    },
    counts: {
      packages: rows.length,
      packageTypeClass: countBy(rows, (row) => row.packageTypeClass),
      mathMarkerClass: countBy(rows, (row) => row.mathMarkerClass),
      sourceFormClass: countBy(rows, (row) => row.sourceFormClass),
      licenseClass: countBy(rows, (row) => row.licenseClass),
      platformRouteClass: countBy(rows, (row) => row.platformRouteClass),
      decisionOverallStatus: countBy(rows, (row) => row.decisionStatus.overall),
      recordsWithUnresolvedFields: rows.filter((row) => row.unresolved.length > 0).length,
    },
    gates: {
      expectedPackageCount: rows.length === EXPECTED_PACKAGES,
      uniqueManifestPackages: manifestByName.size === manifestRows.length,
      uniqueDecisionPackages: decisionByName.size === decisionRows.length,
      exactNameSetJoin:
        manifestByName.size === decisionByName.size &&
        [...manifestByName.keys()].every((name) => decisionByName.has(name)),
      everyDecisionBindsManifestRecordHash: rows.every(
        (row) =>
          row.inputRecords.packageManifest.recordSha256 ===
          row.rawEvidence.packageDecision.source.recordSha256,
      ),
      fullRawRecordsPreserved: true,
      noPlatformSupportInference: true,
    },
    artifacts: [artifact],
    limitations: [
      "Source-form classes describe only artifacts declared by the pinned Sage package metadata.",
      "A wheel or source archive does not establish native Windows, browser/Wasm, or fallback support.",
      "Decision and unresolved fields are preserved as M1 evidence; proposed or unresolved values are not upgraded by this join.",
    ],
  };
  if (Object.values(manifest.gates).some((value) => value !== true)) {
    fail(`one or more package composite gates failed: ${JSON.stringify(manifest.gates)}`);
  }
  const manifestText = `${JSON.stringify(manifest, null, 2)}\n`;
  return {
    rows,
    outputBytes,
    compressed,
    manifest,
    manifestText,
    inputRows: { packageManifests: manifestRows, packageDecisions: decisionRows },
  };
}

async function writeOrCheck(path, expected, check) {
  if (check) {
    let actual;
    try {
      actual = await readFile(path);
    } catch (error) {
      fail(`${path}: cannot read generated artifact during --check: ${error.message}`);
    }
    if (!actual.equals(expected)) fail(`${path}: generated artifact is stale`);
    return;
  }
  await writeFile(path, expected);
}

function parseArguments(argv) {
  const options = { check: false, output: DEFAULT_OUTPUT };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--check") options.check = true;
    else if (argument === "--output") options.output = resolve(argv[++index]);
    else if (argument === "--help" || argument === "-h") {
      process.stdout.write("Usage: node generate.mjs [--check] [--output DIR]\n");
      process.exit(0);
    } else fail(`unknown argument: ${argument}`);
  }
  return options;
}

async function main() {
  const options = parseArguments(process.argv.slice(2));
  const built = await buildPackageAuditComposite();
  await writeOrCheck(
    resolve(options.output, "package-audit-records.jsonl.gz"),
    built.compressed,
    options.check,
  );
  await writeOrCheck(
    resolve(options.output, "manifest.json"),
    Buffer.from(built.manifestText),
    options.check,
  );
  process.stdout.write(
    `${options.check ? "checked" : "wrote"} ${built.rows.length} package audit records; ` +
      `manifest ${sha256(built.manifestText)}\n`,
  );
}

if (process.argv[1] && resolve(process.argv[1]) === resolve(GENERATOR_PATH)) {
  await main();
}

export { validateCompositeRecords };

#!/usr/bin/env node

import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import { existsSync, lstatSync, readFileSync, readdirSync, writeFileSync, mkdirSync } from "node:fs";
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

function doctestCandidates(sageSource, sourceFiles) {
  const candidates = [];
  const eligible = new Set(["py", "pyx", "pxd", "pxi", "rst"]);
  for (const source of sourceFiles) {
    if (!eligible.has(source.extension)) continue;
    const lines = readFileSync(join(sageSource, source.path), "utf8").split(/\r?\n/);
    const promptLines = [];
    let continuationLines = 0;
    for (let index = 0; index < lines.length; index += 1) {
      if (/^\s*sage:/.test(lines[index])) promptLines.push(index + 1);
      else if (/^\s*\.\.\.\.:/.test(lines[index])) continuationLines += 1;
    }
    if (promptLines.length) {
      candidates.push({
        path: source.path,
        sourceSha256: source.sha256,
        parser: "prompt-location-candidate-v1",
        promptCount: promptLines.length,
        continuationCount: continuationLines,
        firstPromptLine: promptLines[0],
        lastPromptLine: promptLines.at(-1),
      });
    }
  }
  return candidates;
}

function readOptional(path) {
  return existsSync(path) ? readFileSync(path, "utf8") : null;
}

function packageInventory(sageSource) {
  const packageRoot = join(sageSource, "build/pkgs");
  const names = readdirSync(packageRoot).filter((name) => existsSync(join(packageRoot, name, "type"))).sort();
  const known = new Set(names);
  return names.map((name) => {
    const root = join(packageRoot, name);
    const type = readFileSync(join(root, "type"), "utf8").trim();
    const version = readOptional(join(root, "package-version.txt"))?.trim() ?? null;
    const dependenciesText = readOptional(join(root, "dependencies")) ?? "";
    const dependencyNames = [...new Set(dependenciesText.match(/[A-Za-z0-9_.+-]+/g) ?? [])]
      .filter((candidate) => candidate !== name && known.has(candidate))
      .sort();
    const metadataFiles = readdirSync(root).sort().filter((file) => lstatSync(join(root, file)).isFile());
    const metadataSha256 = Object.fromEntries(metadataFiles.map((file) => [file, sha256(readFileSync(join(root, file)))]));
    return {
      name,
      type,
      version,
      mathematicalPackage: existsSync(join(root, "math")),
      sourceForm: existsSync(join(root, "checksums.ini")) ? "upstream-archive" : "script-system-or-no-archive",
      dependencyNames,
      dependenciesText: dependenciesText.trim() || null,
      metadataFiles,
      metadataSha256,
      reviewNeeded: ["functionalRole", "featureTags", "licenseAndRedistribution", "platforms", "proposedSagejsRoute"],
    };
  });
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

function buildArtifacts(sageSource) {
  const taxonomy = JSON.parse(readFileSync(join(here, "taxonomy.json"), "utf8"));
  const sourceFiles = sourceInventory(sageSource);
  const reference = referenceInventory(sageSource, taxonomy);
  const symbols = symbolCandidates(sageSource, sourceFiles);
  const doctestFiles = trackedFiles(sageSource, "src")
    .filter((path) => ["py", "pyx", "pxd", "pxi", "rst"].includes(extname(path).slice(1).toLowerCase()))
    .filter((path) => existsSync(join(sageSource, path)) && !lstatSync(join(sageSource, path)).isSymbolicLink())
    .map((path) => ({
      path,
      extension: extname(path).slice(1).toLowerCase(),
      sha256: sha256(readFileSync(join(sageSource, path))),
    }));
  const doctests = doctestCandidates(sageSource, doctestFiles);
  const packages = packageInventory(sageSource);
  const exports = exportInventory(sageSource);

  if (reference.areas.length !== 78) fail(`expected 78 reference areas, found ${reference.areas.length}`);
  if (reference.modules.length !== 2361) fail(`expected 2361 documented modules, found ${reference.modules.length}`);
  if (sourceFiles.filter(({ extension }) => extension === "py" || extension === "pyx").length !== 2999) fail("unexpected .py/.pyx source count");
  if (packages.length !== 437) fail(`expected 437 package manifests, found ${packages.length}`);
  if (doctests.reduce((sum, value) => sum + value.promptCount, 0) !== 440622) fail("unexpected doctest prompt count");

  const artifacts = new Map([
    ["reference-areas.jsonl", jsonLines(reference.areas)],
    ["documented-modules.jsonl", jsonLines(reference.modules)],
    ["source-files.jsonl", jsonLines(sourceFiles)],
    ["public-symbol-candidates.jsonl", jsonLines(symbols)],
    ["doctest-location-candidates.jsonl", jsonLines(doctests)],
    ["package-manifests.jsonl", jsonLines(packages)],
    ["public-export-candidates.jsonl", jsonLines(exports.records)],
  ]);
  const inventory = [...artifacts].map(([name, content]) => ({
    name,
    rows: content ? content.trimEnd().split("\n").length : 0,
    bytes: Buffer.byteLength(content),
    sha256: sha256(content),
  }));
  const manifest = {
    schemaVersion: 1,
    generatorVersion,
    sageVersion: "10.9",
    sageCommit: expectedSageCommit,
    taxonomySha256: sha256(readFileSync(join(here, "taxonomy.json"))),
    artifacts: inventory,
    counts: {
      referenceAreas: reference.areas.length,
      documentedModules: reference.modules.length,
      trackedSourceFiles: sourceFiles.length,
      sourceExtensions: countsBy(sourceFiles, "extension"),
      sourceClassifications: countsBy(sourceFiles, "classification"),
      filesWithPublicSymbolCandidates: symbols.length,
      publicSymbolCandidates: symbols.reduce((sum, value) => sum + value.symbols.length, 0),
      filesWithDoctestPrompts: doctests.length,
      doctestPromptLines: doctests.reduce((sum, value) => sum + value.promptCount, 0),
      packageManifests: packages.length,
      packageTypes: countsBy(packages, "type"),
      mathematicalPackagesByType: countsBy(packages.filter(({ mathematicalPackage }) => mathematicalPackage), "type"),
      publicExportGraph: exports.summary,
    },
    authority: {
      authoritative: ["tracked source paths", "file hashes and sizes", "reference area paths", "documented module targets and locations", "package metadata file bytes", "prompt-line locations"],
      candidatesRequiringParserOrReview: ["public symbol visibility", "static all.py export candidates", "doctest example IDs and metadata", "source classification heuristics", "package roles licenses platforms and Sage.js routes"],
      explicitlyPending: ["Sage runtime validation of dynamic and conditional all.py exports", "Sage 10.9 native doctest parser pass", "instrumented historical-backend traces", "Sage.js public-surface mapper", "reviewed capability clustering", "dependency SCCs", "independent sample error estimate"],
    },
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

#!/usr/bin/env node

import { createHash } from "node:crypto";
import { execFileSync, spawnSync } from "node:child_process";
import {
  existsSync,
  mkdirSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const SAGEJS_COMMIT = "950f0134dd51ca66776dc3d6290a5807cf3fd77f";
const SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const GENERATOR_VERSION = 1;
const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const outputDirectory = join(
  here,
  "generated",
  `sagejs-${SAGEJS_COMMIT.slice(0, 8)}`,
);
const sageDirectory = join(here, "generated", "sage-10.9");
const check = process.argv.slice(2).includes("--check");

for (const argument of process.argv.slice(2)) {
  if (argument !== "--check") {
    throw new Error(`unknown argument: ${argument}`);
  }
}

function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function sha256(value) {
  return createHash("sha256").update(value).digest("hex");
}

function jsonLine(record) {
  return `${JSON.stringify(record)}\n`;
}

function jsonLines(records) {
  return [...records]
    .sort((left, right) => compareText(left.id, right.id))
    .map(jsonLine)
    .join("");
}

function git(args, options = {}) {
  return execFileSync("git", args, {
    cwd: root,
    encoding: "utf8",
    maxBuffer: 256 * 1024 * 1024,
    ...options,
  });
}

const baselineInputs = new Map();
const sageInputs = new Map();

function baselineBlob(path) {
  const value = git(["show", `${SAGEJS_COMMIT}:${path}`]);
  baselineInputs.set(path, sha256(value));
  return value;
}

function baselineJson(path) {
  return JSON.parse(baselineBlob(path));
}

function sageGenerated(name) {
  const path = join(sageDirectory, name);
  const value = readFileSync(path, "utf8");
  sageInputs.set(`generated/sage-10.9/${name}`, sha256(value));
  return value;
}

function parseJsonLines(value) {
  return value
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line));
}

function aggregateInputHash(inputs) {
  return sha256(
    [...inputs]
      .sort(([left], [right]) => compareText(left, right))
      .map(([path, digest]) => `${path}\0${digest}\n`)
      .join(""),
  );
}

function sourceHash(path) {
  if (!baselineInputs.has(path)) baselineBlob(path);
  return baselineInputs.get(path);
}

function moduleName(path, prefix) {
  let relative = path.slice(prefix.length).replace(/\.py$/, "");
  if (relative.endsWith("/__init__")) relative = relative.slice(0, -9);
  return relative.replaceAll("/", ".");
}

const trackedPaths = git([
  "ls-tree",
  "-r",
  "--name-only",
  SAGEJS_COMMIT,
])
  .split("\n")
  .filter(Boolean)
  .sort(compareText);

function extractPythonFacts(paths) {
  const files = paths.map((path) => ({ path, source: baselineBlob(path) }));
  const python = String.raw`
import ast, json, sys

payload = json.load(sys.stdin)

def target_names(node):
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, (ast.Tuple, ast.List)):
        return [name for item in node.elts for name in target_names(item)]
    return []

def literal_strings(node):
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values = []
        for item in node.elts:
            if not isinstance(item, ast.Constant) or not isinstance(item.value, str):
                return None
            values.append(item.value)
        return values
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = literal_strings(node.left)
        right = literal_strings(node.right)
        return None if left is None or right is None else left + right
    return None

def bindings(statements, answer):
    for statement in statements:
        pairs = []
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pairs = [(statement.name, "function")]
        elif isinstance(statement, ast.ClassDef):
            pairs = [(statement.name, "class")]
        # The compiler keeps imported names in their lexical module namespace,
        # but does not publish them through the historical shared facade.
        elif isinstance(statement, (ast.Import, ast.ImportFrom)):
            pairs = []
        elif isinstance(statement, ast.Assign):
            pairs = [(name, "assignment") for target in statement.targets for name in target_names(target)]
        elif isinstance(statement, ast.AnnAssign):
            pairs = [(name, "annotated-assignment") for name in target_names(statement.target)]
        elif isinstance(statement, ast.AugAssign):
            pairs = [(name, "augmented-assignment") for name in target_names(statement.target)]
        elif isinstance(statement, (ast.For, ast.AsyncFor)):
            pairs = [(name, "loop-target") for name in target_names(statement.target)]
        elif isinstance(statement, (ast.With, ast.AsyncWith)):
            pairs = [(name, "with-target") for item in statement.items if item.optional_vars for name in target_names(item.optional_vars)]
        elif isinstance(statement, ast.Try):
            for handler in statement.handlers:
                if handler.name:
                    pairs.append((handler.name, "exception-target"))
        for name, kind in pairs:
            item = answer.setdefault(name, {"name": name, "line": statement.lineno, "bindingKinds": []})
            if kind not in item["bindingKinds"]:
                item["bindingKinds"].append(kind)
        if isinstance(statement, (ast.If, ast.For, ast.AsyncFor, ast.While)):
            bindings(statement.body, answer)
            bindings(statement.orelse, answer)
        elif isinstance(statement, (ast.With, ast.AsyncWith)):
            bindings(statement.body, answer)
        elif isinstance(statement, ast.Try):
            bindings(statement.body, answer)
            bindings(statement.orelse, answer)
            bindings(statement.finalbody, answer)
            for handler in statement.handlers:
                bindings(handler.body, answer)
        elif isinstance(statement, ast.Match):
            for case in statement.cases:
                bindings(case.body, answer)

result = []
for item in payload["files"]:
    try:
        tree = ast.parse(item["source"], filename=item["path"])
        found = {}
        bindings(tree.body, found)
        declared_all = None
        for statement in tree.body:
            if isinstance(statement, (ast.Assign, ast.AnnAssign)):
                targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                if any("__all__" in target_names(target) for target in targets):
                    value = literal_strings(statement.value)
                    if value is not None:
                        declared_all = value
            elif isinstance(statement, ast.AugAssign) and "__all__" in target_names(statement.target):
                value = literal_strings(statement.value)
                if value is not None and declared_all is not None:
                    declared_all += value
        result.append({
            "path": item["path"],
            "bindings": sorted(found.values(), key=lambda value: value["name"]),
            "declaredAll": declared_all,
            "parseError": None,
        })
    except SyntaxError as error:
        result.append({
            "path": item["path"],
            "bindings": [],
            "declaredAll": None,
            "parseError": {"line": error.lineno, "message": error.msg},
        })
json.dump({"files": result}, sys.stdout, sort_keys=True, separators=(",", ":"))
`;
  const result = spawnSync("python3", ["-c", python], {
    cwd: root,
    encoding: "utf8",
    input: JSON.stringify({ files }),
    maxBuffer: 256 * 1024 * 1024,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`Python source inventory failed:\n${result.stderr}`);
  }
  return JSON.parse(result.stdout).files;
}

const rootBaselibPaths = trackedPaths.filter(
  (path) => /^src\/baselib\/[^/]+\.py$/.test(path),
);
const libraryPaths = trackedPaths.filter((path) =>
  /^src\/(?:lib|baselib\/sagejs)\/.*\.py$/.test(path),
);
const pythonFacts = extractPythonFacts([
  ...new Set([...rootBaselibPaths, ...libraryPaths]),
]);
const pythonByPath = new Map(pythonFacts.map((record) => [record.path, record]));

const bindingOwners = new Map();
for (const path of rootBaselibPaths) {
  for (const binding of pythonByPath.get(path).bindings) {
    const owners = bindingOwners.get(binding.name) ?? [];
    owners.push({ path, binding });
    bindingOwners.set(binding.name, owners);
  }
}

const surface = [];
for (const [name, owners] of bindingOwners) {
  if (owners.length !== 1) continue;
  const [{ path, binding }] = owners;
  surface.push({
    id: `facade-candidate:${name}`,
    surfaceKind: "facade-candidate",
    visibilityAuthority: "static-candidate",
    name,
    module: `sagejs._baselib.${path.slice("src/baselib/".length, -3)}`,
    kind: binding.bindingKinds,
    source: {
      path,
      line: binding.line,
      sha256: sourceHash(path),
    },
    conventionalUserFacing: !name.startsWith("_") && !name.startsWith("ρσ_"),
    unresolvedReasons: ["undocumented-facade-candidate"],
  });
}

const referenceData = baselineJson("website/reference-data.json");
for (const entry of referenceData.entries) {
  const path = entry.source?.path ?? null;
  surface.push({
    id: `docspec:${entry.name}`,
    surfaceKind: "docspec-declared",
    visibilityAuthority: "declared-public",
    name: entry.name,
    aliases: entry.aliases,
    module: entry.module,
    kind: entry.kind,
    signature: entry.signature,
    tags: entry.tags,
    backendLabels: entry.backends,
    declaredSageCompatibility: entry.sage_compatibility,
    provenance: entry.provenance,
    limitations: entry.limitations,
    source: path
      ? {
          path,
          line: entry.source.line,
          sha256: sourceHash(path),
        }
      : null,
    conventionalUserFacing: true,
    unresolvedReasons: [],
  });
}

const declaredDocSpecNames = new Set(
  referenceData.entries.flatMap((entry) => [entry.name, ...entry.aliases]),
);
for (const item of surface) {
  if (
    item.surfaceKind === "facade-candidate" &&
    declaredDocSpecNames.has(item.name)
  ) {
    item.unresolvedReasons = [];
  }
}

for (const fact of pythonFacts) {
  if (!Array.isArray(fact.declaredAll)) continue;
  const prefix = fact.path.startsWith("src/lib/")
    ? "src/lib/"
    : "src/baselib/";
  const module = moduleName(fact.path, prefix);
  for (const name of fact.declaredAll) {
    surface.push({
      id: `module-all:${module}:${name}`,
      surfaceKind: "module-__all__",
      visibilityAuthority: "declared-module-public",
      name,
      module,
      kind: null,
      source: {
        path: fact.path,
        line: null,
        sha256: sourceHash(fact.path),
      },
      conventionalUserFacing: !name.startsWith("_"),
      unresolvedReasons: [],
    });
  }
}

const packageJson = baselineJson("package.json");
for (const [name, target] of Object.entries(packageJson.exports)) {
  surface.push({
    id: `npm-export:${name}`,
    surfaceKind: "npm-export",
    visibilityAuthority: "declared-package-public",
    name,
    module: packageJson.name,
    kind: "javascript-export",
    target,
    source: {
      path: "package.json",
      line: null,
      sha256: sourceHash("package.json"),
    },
    conventionalUserFacing: true,
    unresolvedReasons: [],
  });
}

const evidence = [];
const testManifestSource = baselineBlob("test/node-test-manifest.cjs");
const testManifestSandbox = { module: { exports: {} }, exports: {} };
vm.runInNewContext(testManifestSource, testManifestSandbox, {
  filename: "test/node-test-manifest.cjs",
  timeout: 1_000,
});
const testManifest = testManifestSandbox.module.exports;
const testTiers = new Map();
for (const tier of ["portable", "unit", "integration"]) {
  for (const path of testManifest[tier]) {
    const tiers = testTiers.get(path) ?? [];
    tiers.push(tier);
    testTiers.set(path, tiers);
  }
}
const manifestPolicySource = baselineBlob("test/test-manifest.test.cjs");
const specializedBlock = manifestPolicySource.match(
  /const specialized = new Set\(\[([\s\S]*?)\]\);/,
);
if (!specializedBlock) throw new Error("cannot extract specialized test policy");
const specializedTests = new Set(
  [...specializedBlock[1].matchAll(/"([^"]+\.cjs)"/g)].map(
    (match) => `test/${match[1]}`,
  ),
);
const scriptDrivers = Object.entries(packageJson.scripts);
const trackedTestSources = trackedPaths.filter((path) =>
  /^test\/.*\.(?:cjs|py|js)$/.test(path),
);

function classifyTestSource(path) {
  if (testTiers.has(path)) return "node-test-manifest-member";
  if (specializedTests.has(path)) return "specialized-node-test";
  if (path.startsWith("test/helpers/") || path.endsWith("-addon-child.cjs")) {
    return "test-helper";
  }
  if (path.startsWith("test/fixtures/")) return "test-fixture";
  if (path === "test/_import_one.py" || path.startsWith("test/_import_two/")) {
    return "compiler-import-fixture";
  }
  if (/^test\/[^/]+\.py$/.test(path)) return "compiler-corpus";
  if (path.endsWith(".js")) return "manual-audit-test";
  return "unresolved-test-source";
}

for (const path of trackedTestSources) {
  const source = baselineBlob(path);
  const classification = classifyTestSource(path);
  const drivers = scriptDrivers
    .filter(([, command]) => command.includes(path))
    .map(([name]) => name)
    .sort(compareText);
  const testCalls = path.endsWith(".cjs")
    ? source.match(/\btest(?:\.(?:skip|todo|only))?\s*\(/g) ?? []
    : [];
  evidence.push({
    id: `tracked-test-source:${path}`,
    evidenceKind: "tracked-test-source",
    authority: "exhaustive-tracked-test-source-classification",
    path,
    extension: path.slice(path.lastIndexOf(".") + 1),
    classification,
    tiers: [...(testTiers.get(path) ?? [])].sort(compareText),
    specialized: specializedTests.has(path),
    packageScriptDrivers: drivers,
    staticTestCallCandidates: testCalls.length,
    sourceSha256: sourceHash(path),
    execution: {
      status: "not-receipted-by-m1",
      sagejsCommit: SAGEJS_COMMIT,
      platforms: [],
    },
    unresolvedReasons: [
      ...(classification === "unresolved-test-source" ? ["test-driver-unresolved"] : []),
      "platform-declared-not-receipted",
    ],
  });
}
const trackedTestSourceCounts = countBy(
  trackedTestSources.map((path) => ({
    extension: path.slice(path.lastIndexOf(".") + 1),
  })),
  "extension",
);
const expectedTrackedTestSourceCounts = { cjs: 203, js: 1, py: 43 };
if (
  JSON.stringify(trackedTestSourceCounts) !==
  JSON.stringify(expectedTrackedTestSourceCounts)
) {
  throw new Error(
    "tracked baseline test source count changed: " +
      `${JSON.stringify(trackedTestSourceCounts)} != ` +
      JSON.stringify(expectedTrackedTestSourceCounts),
  );
}

const uniqueExamples = new Map();
for (const entry of referenceData.entries) {
  for (const example of entry.examples) {
    const owners = uniqueExamples.get(example.id)?.owners ?? [];
    owners.push(entry.name);
    uniqueExamples.set(example.id, { ...example, owners: [...new Set(owners)].sort(compareText) });
  }
}
for (const example of uniqueExamples.values()) {
  evidence.push({
    id: `reference-example:${example.id}`,
    evidenceKind: "reference-example",
    authority: "committed-result-without-full-receipt",
    ownerCandidates: example.owners,
    path: example.path,
    line: example.line,
    language: example.language,
    source: example.source,
    want: example.want,
    tags: example.tags,
    verification: example.verification,
    execution: {
      status: example.verification.status,
      sagejsCommit: SAGEJS_COMMIT,
      platforms: [],
    },
    unresolvedReasons: ["platform-declared-not-receipted"],
  });
}

const upstreamFixturePaths = trackedPaths.filter(
  (path) => path.startsWith("upstream-tests/sage/") && path.endsWith(".doctests.json"),
);
for (const fixturePath of upstreamFixturePaths) {
  const fixture = baselineJson(fixturePath);
  for (const group of fixture.groups ?? []) {
    for (const example of group.examples ?? []) {
      evidence.push({
        id: `upstream-doctest:${fixturePath}:${example.id}`,
        evidenceKind: "upstream-sage-doctest",
        authority: "imported-upstream-example",
        fixture: fixturePath,
        sourceRevision: fixture.source?.revision ?? null,
        sourcePath: fixture.source?.path ?? null,
        group: group.id,
        owner: group.owner,
        example,
        execution: {
          status: "fixture-not-result",
          sagejsCommit: SAGEJS_COMMIT,
          platforms: [],
        },
        unresolvedReasons: [
          ...(fixture.source?.revision === SAGE_COMMIT ? [] : ["stale-upstream-revision"]),
          "platform-declared-not-receipted",
        ],
      });
    }
  }
}

for (const [name, command] of Object.entries(packageJson.scripts)) {
  if (!name.startsWith("test")) continue;
  evidence.push({
    id: `test-script:${name}`,
    evidenceKind: "test-script",
    authority: "declared-package-script",
    name,
    command,
    sourceSha256: sourceHash("package.json"),
    execution: {
      status: "not-receipted-by-m1",
      sagejsCommit: SAGEJS_COMMIT,
      platforms: [],
    },
    unresolvedReasons: ["platform-declared-not-receipted"],
  });
}

const capabilities = baselineJson("website/capabilities.json");
for (const capability of capabilities.capabilities) {
  evidence.push({
    id: `coarse-capability:${capability.id}`,
    evidenceKind: "coarse-capability-claim",
    authority: "declared-prior-not-census-fact",
    capability,
    execution: {
      status: "prose-evidence-only",
      sagejsCommit: SAGEJS_COMMIT,
      platforms: [],
    },
    unresolvedReasons: ["coarse-capability-not-method-evidence"],
  });
}

const benchmarks = baselineJson("website/benchmarks.json");
for (const suite of benchmarks.suites) {
  evidence.push({
    id: `benchmark-suite:${suite.id}`,
    evidenceKind: "benchmark-suite",
    authority: "declared-benchmark-registry",
    suite,
    execution: {
      status: suite.status,
      sagejsCommit: SAGEJS_COMMIT,
      platforms: [],
    },
    unresolvedReasons: suite.status === "existing"
      ? ["platform-declared-not-receipted"]
      : [],
  });
}

const providerPlatform = [];
const dependencyIdentities = [];
const forbiddenRuntimeDependencies = new Set([
  "pari",
  "singular",
  "gap",
  "maxima",
]);

function recordDependencyIdentity(surface, path, identity) {
  dependencyIdentities.push({ surface, path, identity: String(identity) });
}

function recordManifestDependencies(surface, path, manifest) {
  for (const group of [
    "dependencies",
    "optionalDependencies",
    "peerDependencies",
    "devDependencies",
  ]) {
    for (const name of Object.keys(manifest[group] ?? {})) {
      recordDependencyIdentity(`${surface}:${group}`, path, name);
    }
  }
  for (const [name, command] of Object.entries(manifest.scripts ?? {})) {
    recordDependencyIdentity(`${surface}:scripts`, path, `${name}: ${command}`);
  }
}

recordManifestDependencies("root-npm-manifest", "package.json", packageJson);

const providerWorkspacePaths = [
  "packages/fflas/package.json",
  "packages/flint/package.json",
  "packages/flint-wasm/package.json",
  "packages/graph/package.json",
  "packages/m4ri/package.json",
];
for (const path of providerWorkspacePaths) {
  if (!trackedPaths.includes(path)) {
    throw new Error(`missing provider workspace manifest at baseline: ${path}`);
  }
  const workspaceManifest = baselineJson(path);
  recordManifestDependencies("provider-workspace-manifest", path, workspaceManifest);
  providerPlatform.push({
    id: `provider-workspace-manifest:${workspaceManifest.name}`,
    factKind: "provider-workspace-manifest",
    authority: "declared-workspace-package",
    manifest: {
      name: workspaceManifest.name,
      version: workspaceManifest.version,
      scripts: workspaceManifest.scripts ?? {},
      dependencies: workspaceManifest.dependencies ?? {},
      optionalDependencies: workspaceManifest.optionalDependencies ?? {},
      peerDependencies: workspaceManifest.peerDependencies ?? {},
      devDependencies: workspaceManifest.devDependencies ?? {},
      os: workspaceManifest.os ?? [],
      cpu: workspaceManifest.cpu ?? [],
    },
    source: { path, sha256: sourceHash(path) },
    unresolvedReasons: [],
  });
}

const ffiPaths = trackedPaths.filter((path) => /^ffi\/[^/]+\.ffi\.json$/.test(path));
for (const path of ffiPaths) {
  const declaration = baselineJson(path);
  const providerId = declaration.library.id;
  for (const dependency of declaration.library.native?.dependencies ?? []) {
    recordDependencyIdentity("ffi-native-dependency", path, dependency);
  }
  if (declaration.library.dynamic?.package) {
    recordDependencyIdentity(
      "ffi-dynamic-package",
      path,
      declaration.library.dynamic.package,
    );
  }
  providerPlatform.push({
    id: `ffi-library:${providerId}`,
    factKind: "ffi-library",
    authority: "checked-declaration-lowering",
    providerId,
    library: declaration.library,
    source: { path, sha256: sourceHash(path) },
    unresolvedReasons: [],
  });
  for (const item of declaration.functions ?? []) {
    providerPlatform.push({
      id: `ffi-function:${providerId}:${item.id}`,
      factKind: "declared-ffi-function",
      authority: "checked-declaration-lowering",
      providerId,
      name: item.python_name,
      declarationId: item.id,
      signature: item.signature,
      effects: item.effects,
      targets: item.targets,
      source: { path, sha256: sourceHash(path) },
      unresolvedReasons: [],
    });
  }
  for (const item of declaration.resources ?? []) {
    providerPlatform.push({
      id: `ffi-resource:${providerId}:${item.id}`,
      factKind: "declared-ffi-resource",
      authority: "checked-declaration-lowering",
      providerId,
      name: item.python_name,
      declarationId: item.id,
      ownership: item.ownership,
      targets: item.targets,
      source: { path, sha256: sourceHash(path) },
      unresolvedReasons: [],
    });
  }
}

const vcpkgPath = "packages/flint/vcpkg.json";
const vcpkg = baselineJson(vcpkgPath);
for (const dependency of vcpkg.dependencies ?? []) {
  recordDependencyIdentity(
    "native-build-manifest",
    vcpkgPath,
    typeof dependency === "string" ? dependency : dependency.name,
  );
}
providerPlatform.push({
  id: "native-build-manifest:flint-vcpkg",
  factKind: "native-build-manifest",
  authority: "declared-native-build-dependencies",
  manifest: vcpkg,
  source: { path: vcpkgPath, sha256: sourceHash(vcpkgPath) },
  unresolvedReasons: [],
});

for (const path of ["pnpm-lock.yaml", "pnpm-workspace.yaml"]) {
  const source = baselineBlob(path);
  for (const line of source.split("\n")) {
    const match = line.match(/^\s*(?:'([^']+)'|"([^"]+)"|([^:#][^:]*)):\s*/);
    const identity = match?.[1] ?? match?.[2] ?? match?.[3];
    if (identity) recordDependencyIdentity("pnpm-resolved-key", path, identity.trim());
  }
}

const providerWorkspaceDirectories = providerWorkspacePaths.map((path) =>
  path.slice(0, -"package.json".length),
);
const providerBuildSurfacePaths = trackedPaths.filter(
  (path) =>
    providerWorkspaceDirectories.some((directory) => path.startsWith(directory)) &&
    (
      path.includes("/scripts/") ||
      path.includes("/vcpkg-ports/") ||
      path.includes("/triplets/") ||
      /\/(?:binding\.gyp|CMakeLists\.txt|vcpkg\.json)$/.test(path)
    ),
);
for (const path of providerBuildSurfacePaths) {
  const source = baselineBlob(path);
  for (const line of source.split("\n")) {
    if (line.trim()) recordDependencyIdentity("provider-build-source", path, line);
  }
}

const boundaries = baselineJson("architecture/native-boundaries.json");
for (const boundary of boundaries.boundaries) {
  providerPlatform.push({
    id: `native-boundary:${boundary.id}`,
    factKind: "native-boundary",
    authority: "checked-architecture-inventory",
    boundary,
    source: {
      path: "architecture/native-boundaries.json",
      sha256: sourceHash("architecture/native-boundaries.json"),
    },
    unresolvedReasons: [],
  });
}

const kernels = baselineJson("architecture/native-kernels.json");
for (const kernel of kernels.kernels) {
  providerPlatform.push({
    id: `native-kernel:${kernel.id}`,
    factKind: "native-kernel",
    authority: "declared-kernel-witness",
    kernel,
    source: {
      path: "architecture/native-kernels.json",
      sha256: sourceHash("architecture/native-kernels.json"),
    },
    unresolvedReasons: ["platform-declared-not-receipted"],
  });
}

const matrixDispatch = baselineJson("dispatch/generated/matrix.dispatch.json");
for (const operation of matrixDispatch.operations) {
  for (const algorithm of operation.algorithms) {
    providerPlatform.push({
      id: `dispatch-algorithm:${matrixDispatch.id}:${operation.id}:${algorithm.id}`,
      factKind: "dispatch-algorithm",
      authority: "checked-dispatch-lowering",
      family: matrixDispatch.id,
      operation: operation.id,
      algorithm,
      source: {
        path: "dispatch/generated/matrix.dispatch.json",
        sha256: sourceHash("dispatch/generated/matrix.dispatch.json"),
      },
      unresolvedReasons: [],
    });
  }
}

const profileDispatch = baselineJson("dispatch/generated/profiles.dispatch.json");
for (const profile of profileDispatch.profiles) {
  for (const operation of profile.operations) {
    for (const rule of operation.rules) {
      providerPlatform.push({
        id: `dispatch-rule:${profile.id}:${operation.family}:${operation.operation}:${rule.id}`,
        factKind: "dispatch-selection-rule",
        authority: "checked-dispatch-lowering",
        profile: profile.id,
        family: operation.family,
        operation: operation.operation,
        rule,
        source: {
          path: "dispatch/generated/profiles.dispatch.json",
          sha256: sourceHash("dispatch/generated/profiles.dispatch.json"),
        },
        unresolvedReasons: [],
      });
    }
  }
}

const providerAliases = new Map([
  ["Cortex Compute Engine", ["compute-engine"]],
  ["FLINT", ["flint"]],
  ["Plotly", ["plotly"]],
]);
const backendCounts = new Map();
for (const entry of referenceData.entries) {
  for (const label of entry.backends) {
    backendCounts.set(label, (backendCounts.get(label) ?? 0) + 1);
  }
}
for (const [label, count] of backendCounts) {
  const providerIds = providerAliases.get(label) ?? [];
  providerPlatform.push({
    id: `docspec-backend-label:${label}`,
    factKind: "docspec-backend-label",
    authority: "declared-free-form-label",
    label,
    entryCount: count,
    providerIds,
    source: {
      path: "website/reference-data.json",
      sha256: sourceHash("website/reference-data.json"),
    },
    unresolvedReasons: providerIds.length === 0 ? ["provider-label-unmapped"] : [],
  });
}

for (const [name, version] of Object.entries(packageJson.dependencies ?? {})) {
  providerPlatform.push({
    id: `npm-dependency:${name}`,
    factKind: "npm-dependency",
    authority: "declared-runtime-dependency",
    providerId: name,
    version,
    source: { path: "package.json", sha256: sourceHash("package.json") },
    unresolvedReasons: [],
  });
}

for (const [name, version] of Object.entries(packageJson.optionalDependencies ?? {})) {
  providerPlatform.push({
    id: `npm-optional-dependency:${name}`,
    factKind: "npm-optional-dependency",
    authority: "declared-optional-runtime-dependency",
    providerId: name,
    version,
    source: { path: "package.json", sha256: sourceHash("package.json") },
    unresolvedReasons: [],
  });
}

const platformPackagePaths = trackedPaths.filter((path) =>
  /^packages\/native-[^/]+\/package\.json$/.test(path),
);
for (const path of platformPackagePaths) {
  const manifest = baselineJson(path);
  recordManifestDependencies("native-platform-package", path, manifest);
  providerPlatform.push({
    id: `native-platform-package:${manifest.name}`,
    factKind: "native-platform-package",
    authority: "declared-package-target",
    package: manifest.name,
    version: manifest.version,
    os: manifest.os ?? [],
    cpu: manifest.cpu ?? [],
    source: { path, sha256: sourceHash(path) },
    unresolvedReasons: ["platform-declared-not-receipted"],
  });
}

const ciPath = ".github/workflows/ci.yml";
const ciSource = baselineBlob(ciPath);
const ciLines = ciSource.split("\n");
let inJobs = false;
let job = null;
const ciJobs = [];
for (let index = 0; index < ciLines.length; index += 1) {
  const line = ciLines[index];
  if (line === "jobs:") {
    inJobs = true;
    continue;
  }
  if (!inJobs) continue;
  const heading = line.match(/^  ([A-Za-z0-9_-]+):\s*$/);
  if (heading) {
    if (job) ciJobs.push(job);
    job = { id: heading[1], line: index + 1, name: null, runner: null };
    continue;
  }
  if (!job) continue;
  const name = line.match(/^    name:\s*(.+)$/);
  const runner = line.match(/^    runs-on:\s*(.+)$/);
  if (name) job.name = name[1];
  if (runner) job.runner = runner[1];
}
if (job) ciJobs.push(job);
for (const item of ciJobs) {
  providerPlatform.push({
    id: `ci-job:${item.id}`,
    factKind: "ci-job-declaration",
    authority: "workflow-declaration-not-run-receipt",
    job: item,
    source: { path: ciPath, line: item.line, sha256: sourceHash(ciPath) },
    unresolvedReasons: ["platform-declared-not-receipted"],
  });
}

function forbiddenNamesInIdentity(identity) {
  // Dependency identities occur as package names, command arguments, paths,
  // static-library names, import-library names, and executable names. Split
  // at punctuation rather than searching substrings, then recognize the
  // conventional `libNAME` spelling. Thus `libpari.a` and `node-maxima`
  // match, while `libparity.a`, `singularity`, and `maximal` do not.
  const segments = String(identity).toLowerCase().match(/[a-z0-9]+/g) ?? [];
  const candidates = new Set(segments);
  for (const segment of segments) {
    if (segment.startsWith("lib") && segment.length > 3) {
      candidates.add(segment.slice(3));
    }
    if (segment.startsWith("l") && segment.length > 1) {
      candidates.add(segment.slice(1));
    }
  }
  return [...forbiddenRuntimeDependencies]
    .filter((name) => candidates.has(name))
    .sort(compareText);
}

const forbiddenMatcherFixtures = {
  positive: [
    ["pari", ["pari"]],
    ["/usr/local/lib/libpari.a", ["pari"]],
    ["C:\\math\\singular.lib", ["singular"]],
    ["maxima.exe", ["maxima"]],
    ["libgap.so", ["gap"]],
    ["libgap.so.9", ["gap"]],
    ["node-maxima", ["maxima"]],
    ["@math/node-maxima@1.2.3", ["maxima"]],
    ["-lpari", ["pari"]],
  ],
  negative: [
    "libparity.a",
    "singularity.lib",
    "maximal.exe",
    "gapless.so",
    "node-maximal",
    "comparison",
    "library.a",
    "paragraph",
    "OpenBLAS",
    "GMP",
  ],
};

function assertForbiddenMatcherFixtures() {
  for (const [identity, expected] of forbiddenMatcherFixtures.positive) {
    const actual = forbiddenNamesInIdentity(identity);
    if (JSON.stringify(actual) !== JSON.stringify(expected)) {
      throw new Error(
        `forbidden dependency matcher missed ${identity}: ` +
          `${JSON.stringify(actual)} != ${JSON.stringify(expected)}`,
      );
    }
  }
  for (const identity of forbiddenMatcherFixtures.negative) {
    const actual = forbiddenNamesInIdentity(identity);
    if (actual.length > 0) {
      throw new Error(
        `forbidden dependency matcher false positive for ${identity}: ` +
          JSON.stringify(actual),
      );
    }
  }
}

assertForbiddenMatcherFixtures();

const forbiddenDependencyHits = dependencyIdentities.flatMap((item) =>
  forbiddenNamesInIdentity(item.identity).map((forbiddenProvider) => ({
    ...item,
    forbiddenProvider,
  })),
);
if (forbiddenDependencyHits.length > 0) {
  throw new Error(
    "forbidden runtime dependency found in Sage.js dependency surfaces:\n" +
      forbiddenDependencyHits
        .map(
          (hit) =>
            `${hit.forbiddenProvider}: ${hit.surface} ${hit.path} ${hit.identity}`,
        )
        .join("\n"),
  );
}
const dependencyAudit = {
  forbiddenProviders: [...forbiddenRuntimeDependencies].sort(compareText),
  checkedIdentities: dependencyIdentities.length,
  checkedSurfaces: [...new Set(dependencyIdentities.map((item) => item.surface))]
    .sort(compareText),
  matcherSelfTest: {
    positiveFixtures: forbiddenMatcherFixtures.positive.length,
    negativeFixtures: forbiddenMatcherFixtures.negative.length,
    status: "pass",
  },
  hits: forbiddenDependencyHits,
  status: "pass",
};
providerPlatform.push({
  id: "dependency-audit:forbidden-runtime-providers",
  factKind: "forbidden-runtime-dependency-audit",
  authority: "fail-closed-generated-assertion",
  audit: dependencyAudit,
  source: {
    paths: [...new Set([
      "package.json",
      ...providerWorkspacePaths,
      ...platformPackagePaths,
      vcpkgPath,
      "pnpm-lock.yaml",
      "pnpm-workspace.yaml",
      ...ffiPaths,
      ...providerBuildSurfacePaths,
    ])].sort(compareText),
  },
  unresolvedReasons: [],
});

const sageManifest = JSON.parse(sageGenerated("manifest.json"));
if (sageManifest.sageCommit !== SAGE_COMMIT) {
  throw new Error(
    `Sage generated facts use ${sageManifest.sageCommit}, expected ${SAGE_COMMIT}`,
  );
}
const sageArtifactsByName = new Map(
  sageManifest.artifacts.map((artifact) => [artifact.name, artifact]),
);

function verifiedSageJsonLines(name) {
  const expected = sageArtifactsByName.get(name);
  if (!expected) throw new Error(`Sage manifest does not declare ${name}`);
  const contents = sageGenerated(name);
  const actual = {
    rows: contents.split("\n").filter(Boolean).length,
    bytes: Buffer.byteLength(contents),
    sha256: sha256(contents),
  };
  for (const field of ["rows", "bytes", "sha256"]) {
    if (actual[field] !== expected[field]) {
      throw new Error(
        `Sage artifact ${name} ${field} is ${actual[field]}, expected ${expected[field]}`,
      );
    }
  }
  return parseJsonLines(contents);
}

function indexMany(records, field) {
  const result = new Map();
  for (const record of records) {
    const values = result.get(record[field]) ?? [];
    values.push(record);
    result.set(record[field], values);
  }
  return result;
}

const documentedModules = verifiedSageJsonLines("documented-modules.jsonl");
const publicSymbols = verifiedSageJsonLines("public-symbol-candidates.jsonl");
const exportModules = verifiedSageJsonLines("public-export-candidates.jsonl");
const documentedByModule = indexMany(documentedModules, "module");
const symbolsByModule = indexMany(publicSymbols, "module");
const sageAll = exportModules.find((record) => record.module === "sage.all");
if (!sageAll) throw new Error("missing sage.all generated export record");
const sageAllNames = new Set(sageAll.resolvedPublicNames);

function linkSurface(item) {
  const unresolvedReasons = [];
  const candidates = [];
  let matchKind = "none";
  let confidence = "unresolved";
  const moduleRecords = item.module ? documentedByModule.get(item.module) ?? [] : [];
  const symbolRecords = item.module ? symbolsByModule.get(item.module) ?? [] : [];
  const symbols = symbolRecords.flatMap((record) =>
    record.symbols
      .filter((candidate) => candidate.name === item.name)
      .map((symbol) => ({ record, symbol })),
  );

  if (symbols.length > 0 && item.kind !== "method") {
    matchKind = "exact-module-symbol";
    confidence = "strong-candidate";
    for (const { record, symbol } of symbols) {
      candidates.push({
        kind: "sage-symbol-candidate",
        module: item.module,
        name: item.name,
        path: record.path,
        line: symbol.line,
        sourceSha256: record.sourceSha256,
      });
    }
  } else if (item.kind !== "method" && sageAllNames.has(item.name)) {
    matchKind = "exact-sage-all-name";
    confidence = "candidate";
    candidates.push({ kind: "sage-all-export-candidate", name: item.name });
  } else if (moduleRecords.length > 0) {
    matchKind = "module-only";
    confidence = "candidate";
    for (const moduleRecord of moduleRecords) {
      candidates.push({
        kind: "documented-module-target",
        module: item.module,
        path: moduleRecord.path,
      });
    }
  }

  if (item.kind === "method") unresolvedReasons.push("method-owner-not-in-static-census");
  if (matchKind === "none") unresolvedReasons.push("no-sage-counterpart");
  if (matchKind === "module-only") unresolvedReasons.push("umbrella-module");
  if (candidates.length > 1) unresolvedReasons.push("multiple-sage-targets");
  return {
    id: `sage-link:${item.id}`,
    sagejsSurfaceId: item.id,
    sagejsName: item.name,
    sagejsModule: item.module,
    matchKind,
    confidence,
    candidates,
    semanticCompatibilityInferred: false,
    unresolvedReasons,
  };
}

const linkableSurface = surface.filter(
  (item) => item.surfaceKind !== "facade-candidate" || item.conventionalUserFacing,
);
const sageLinks = linkableSurface.map(linkSurface);

const artifacts = new Map([
  ["sagejs-surface.jsonl", jsonLines(surface)],
  ["sagejs-evidence.jsonl", jsonLines(evidence)],
  ["sagejs-provider-platform.jsonl", jsonLines(providerPlatform)],
  ["sagejs-sage-links.jsonl", jsonLines(sageLinks)],
]);

function countBy(records, field) {
  const result = {};
  for (const record of records) {
    const value = record[field];
    result[value] = (result[value] ?? 0) + 1;
  }
  return Object.fromEntries(Object.entries(result).sort(([left], [right]) => compareText(left, right)));
}

function unresolvedCounts(recordSets) {
  const result = {};
  for (const records of recordSets) {
    for (const record of records) {
      for (const reason of record.unresolvedReasons ?? []) {
        result[reason] = (result[reason] ?? 0) + 1;
      }
    }
  }
  return Object.fromEntries(Object.entries(result).sort(([left], [right]) => compareText(left, right)));
}

const manifest = {
  schemaVersion: 1,
  generatorVersion: GENERATOR_VERSION,
  sagejs: {
    commit: SAGEJS_COMMIT,
    tree: git(["rev-parse", `${SAGEJS_COMMIT}^{tree}`]).trim(),
    exactGitBlobs: true,
    inputPaths: baselineInputs.size,
    aggregateInputSha256: aggregateInputHash(baselineInputs),
  },
  sage: {
    commit: SAGE_COMMIT,
    generatedInputPaths: sageInputs.size,
    aggregateInputSha256: aggregateInputHash(sageInputs),
    verifiedArtifacts: [
      "documented-modules.jsonl",
      "public-symbol-candidates.jsonl",
      "public-export-candidates.jsonl",
    ].map((name) => ({ ...sageArtifactsByName.get(name) })),
    verificationFields: ["rows", "bytes", "sha256"],
    joinIndex: {
      documentedModuleRecords: documentedModules.length,
      documentedModuleKeys: documentedByModule.size,
      publicSymbolRecords: publicSymbols.length,
      publicSymbolModuleKeys: symbolsByModule.size,
      duplicatePublicSymbolModuleRecords:
        publicSymbols.length - symbolsByModule.size,
      publicExportRecords: exportModules.length,
    },
  },
  artifacts: [...artifacts].map(([name, contents]) => ({
    name,
    rows: contents.split("\n").filter(Boolean).length,
    bytes: Buffer.byteLength(contents),
    sha256: sha256(contents),
  })),
  counts: {
    surface: {
      total: surface.length,
      byKind: countBy(surface, "surfaceKind"),
      facadeCandidates: surface.filter((item) => item.surfaceKind === "facade-candidate").length,
      conventionalUserFacingFacadeCandidates: surface.filter(
        (item) => item.surfaceKind === "facade-candidate" && item.conventionalUserFacing,
      ).length,
      docspecCompatibility: countBy(
        surface
          .filter((item) => item.surfaceKind === "docspec-declared")
          .map((item) => ({ status: item.declaredSageCompatibility.status })),
        "status",
      ),
    },
    evidence: {
      total: evidence.length,
      byKind: countBy(evidence, "evidenceKind"),
      trackedTestSources: {
        total: trackedTestSources.length,
        byExtension: trackedTestSourceCounts,
        byClassification: countBy(
          evidence.filter((item) => item.evidenceKind === "tracked-test-source"),
          "classification",
        ),
      },
      staticNodeTestCallCandidates: evidence.reduce(
        (sum, item) => sum + (item.staticTestCallCandidates ?? 0),
        0,
      ),
    },
    providerPlatform: {
      total: providerPlatform.length,
      byKind: countBy(providerPlatform, "factKind"),
      forbiddenRuntimeDependencyAudit: dependencyAudit,
    },
    sageLinks: {
      total: sageLinks.length,
      byMatchKind: countBy(sageLinks, "matchKind"),
      semanticCompatibilityInferences: sageLinks.filter(
        (item) => item.semanticCompatibilityInferred,
      ).length,
    },
    pythonParseErrors: pythonFacts.filter((item) => item.parseError).length,
    unresolvedReasons: unresolvedCounts([surface, evidence, providerPlatform, sageLinks]),
  },
  authority: {
    authoritative: [
      "exact Sage.js Git blob paths and bytes at the frozen commit",
      "DocSpec declarations and their declared compatibility metadata",
      "package exports dependencies scripts and platform constraints",
      "test manifest membership and imported fixture bytes",
      "checked FFI dispatch architecture and kernel registry bytes",
      "all tracked baseline test sources classified exactly once",
      "Sage generated JSONL row byte and SHA-256 checks against its manifest",
      "forbidden runtime dependency identities rejected across npm FFI and native build manifests",
    ],
    candidatesNotSemanticProof: [
      "static facade bindings",
      "lexical test call counts",
      "exact-name and exact-module Sage joins",
      "coarse product capability claims",
      "declared platform coverage without execution receipts",
    ],
    excludedFromCrossProjectLinks: [
      "facade candidates beginning with underscore or rho-sigma internal prefix",
    ],
  },
};

const manifestContents = `${JSON.stringify(manifest, null, 2)}\n`;
artifacts.set("manifest.json", manifestContents);

let different = false;
for (const [name, contents] of artifacts) {
  const path = join(outputDirectory, name);
  if (check) {
    const current = existsSync(path) ? readFileSync(path, "utf8") : null;
    if (current !== contents) {
      different = true;
      process.stderr.write(`stale Sage.js M1 artifact: ${path}\n`);
    }
  } else {
    mkdirSync(outputDirectory, { recursive: true });
    writeFileSync(path, contents);
  }
}

if (different) process.exitCode = 1;
else {
  const verb = check ? "Verified" : "Generated";
  process.stdout.write(
    `${verb} ${artifacts.size} Sage.js M1 artifacts from ${baselineInputs.size} ` +
      `exact baseline blobs (${surface.length} surface records, ${evidence.length} ` +
      `evidence records, ${providerPlatform.length} provider/platform facts, ` +
      `${sageLinks.length} Sage link candidates).\n`,
  );
}

#!/usr/bin/env node

import { createHash } from "node:crypto";
import { posix, resolve } from "node:path";
import { execFileSync, spawnSync } from "node:child_process";
import { writeFileSync } from "node:fs";

const SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50";
const DEPENDENCY_FILES = new Map([
  ["dependencies", "required"],
  ["dependencies_check", "test"],
  ["dependencies_optional", "optional"],
  ["dependencies_order_only", "order-only"],
]);
const FORBIDDEN_PROVIDERS = new Set(["pari", "singular", "gap", "maxima"]);

function fail(message) {
  throw new Error(message);
}

function compareText(left, right) {
  return left < right ? -1 : left > right ? 1 : 0;
}

function sha256(content) {
  return createHash("sha256").update(content).digest("hex");
}

function parseArguments(argv) {
  const result = { sageSource: null, output: null, selfTest: false };
  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    if (argument === "--sage-source") result.sageSource = argv[++index];
    else if (argument === "--output") result.output = argv[++index];
    else if (argument === "--self-test") result.selfTest = true;
    else if (argument === "--help" || argument === "-h") {
      process.stdout.write(
        "Usage: node extract-m1-packages.mjs --sage-source PATH [--output FILE] [--self-test]\n",
      );
      process.exit(0);
    } else fail(`unknown argument: ${argument}`);
  }
  if (!result.sageSource) fail("--sage-source is required");
  if (result.output && result.selfTest) fail("--output and --self-test cannot be combined");
  result.sageSource = resolve(result.sageSource);
  if (result.output) result.output = resolve(result.output);
  return result;
}

function git(sageSource, args, options = {}) {
  return execFileSync("git", ["-C", sageSource, ...args], {
    encoding: options.encoding ?? "utf8",
    maxBuffer: 512 * 1024 * 1024,
  });
}

function parseTree(buffer) {
  const entries = new Map();
  for (const record of buffer.toString("utf8").split("\0")) {
    if (!record) continue;
    const tab = record.indexOf("\t");
    if (tab < 0) fail(`invalid git ls-tree record: ${record}`);
    const [mode, objectType, objectId] = record.slice(0, tab).split(" ");
    const path = record.slice(tab + 1);
    entries.set(path, { path, mode, objectType, objectId });
  }
  return entries;
}

function readBatchBlobs(sageSource, objectIds) {
  const ids = [...new Set(objectIds)].sort(compareText);
  if (!ids.length) return new Map();
  const processResult = spawnSync("git", ["-C", sageSource, "cat-file", "--batch"], {
    input: `${ids.join("\n")}\n`,
    maxBuffer: 512 * 1024 * 1024,
  });
  if (processResult.status !== 0) {
    fail(`git cat-file --batch failed: ${processResult.stderr.toString("utf8")}`);
  }
  const output = processResult.stdout;
  const blobs = new Map();
  let offset = 0;
  for (const requestedId of ids) {
    const newline = output.indexOf(0x0a, offset);
    if (newline < 0) fail(`missing cat-file header for ${requestedId}`);
    const header = output.subarray(offset, newline).toString("utf8");
    const [objectId, objectType, sizeText] = header.split(" ");
    if (objectType === "missing") fail(`missing git object: ${requestedId}`);
    const size = Number(sizeText);
    if (!Number.isSafeInteger(size)) fail(`invalid object size in header: ${header}`);
    const start = newline + 1;
    const end = start + size;
    const content = output.subarray(start, end);
    if (output[end] !== 0x0a) fail(`missing cat-file record terminator for ${objectId}`);
    blobs.set(objectId, Buffer.from(content));
    offset = end + 1;
  }
  return blobs;
}

function createRepository(sageSource) {
  const commit = git(sageSource, ["rev-parse", "HEAD"]).trim();
  if (commit !== SAGE_COMMIT) {
    fail(`expected Sage commit ${SAGE_COMMIT}, found ${commit}`);
  }
  const tree = parseTree(git(sageSource, ["ls-tree", "-r", "-z", "HEAD"], { encoding: null }));
  const packageEntries = [...tree.values()]
    .filter(({ path }) => path.startsWith("build/pkgs/"))
    .sort((left, right) => compareText(left.path, right.path));
  const featureEntries = [...tree.values()]
    .filter(({ path }) => path.startsWith("src/sage/features/") && path.endsWith(".py"))
    .sort((left, right) => compareText(left.path, right.path));
  const blobs = readBatchBlobs(
    sageSource,
    [...packageEntries, ...featureEntries].map(({ objectId }) => objectId),
  );

  function blob(entryOrPath) {
    const entry = typeof entryOrPath === "string" ? tree.get(entryOrPath) : entryOrPath;
    if (!entry) return null;
    if (!blobs.has(entry.objectId)) {
      blobs.set(entry.objectId, git(sageSource, ["cat-file", "blob", entry.objectId], { encoding: null }));
    }
    return blobs.get(entry.objectId);
  }

  function resolveTreePath(initialPath) {
    let path = posix.normalize(initialPath);
    const links = [];
    for (let attempt = 0; attempt < 32; attempt += 1) {
      const parts = path.split("/");
      let changed = false;
      for (let count = 1; count <= parts.length; count += 1) {
        const prefix = parts.slice(0, count).join("/");
        const entry = tree.get(prefix);
        if (!entry || entry.mode !== "120000") continue;
        const target = blob(entry).toString("utf8");
        const resolved = posix.normalize(posix.join(posix.dirname(prefix), target, ...parts.slice(count)));
        links.push({ path: prefix, objectId: entry.objectId, target, resolved });
        path = resolved;
        changed = true;
        break;
      }
      if (!changed) return { requestedPath: initialPath, resolvedPath: path, links, entry: tree.get(path) ?? null };
    }
    fail(`symlink resolution exceeded 32 steps: ${initialPath}`);
  }

  function resolvedBlob(path) {
    const resolution = resolveTreePath(path);
    return { ...resolution, content: resolution.entry ? blob(resolution.entry) : null };
  }

  return { commit, tree, packageEntries, featureEntries, blob, resolvedBlob };
}

function lineSection(lines, names) {
  for (let index = 0; index + 1 < lines.length; index += 1) {
    const title = lines[index].trim().toLowerCase();
    const underline = lines[index + 1].trim();
    if (!names.has(title) || !/^[-=~^"`:+*#<>_]{3,}$/.test(underline)) continue;
    let end = index + 2;
    while (end < lines.length) {
      if (
        end + 1 < lines.length &&
        lines[end].trim() &&
        /^[-=~^"`:+*#<>_]{3,}$/.test(lines[end + 1].trim())
      ) break;
      end += 1;
    }
    return {
      heading: lines[index].trim(),
      lineStart: index + 3,
      lineEnd: end,
      text: lines.slice(index + 2, end).join("\n").trim(),
    };
  }
  return null;
}

function parseSpkgDocument(repository, packageName) {
  const declaredPath = `build/pkgs/${packageName}/SPKG.rst`;
  if (!repository.tree.has(declaredPath)) {
    return { status: "absent", declaredPath, resolvedPath: null, symlinks: [], title: null, rolePhrase: null, description: null, license: null };
  }
  const resolved = repository.resolvedBlob(declaredPath);
  if (!resolved.content) {
    return { status: "unresolved-target", declaredPath, resolvedPath: resolved.resolvedPath, symlinks: resolved.links, title: null, rolePhrase: null, description: null, license: null };
  }
  const lines = resolved.content.toString("utf8").replaceAll("\r\n", "\n").split("\n");
  let title = null;
  let titleLine = null;
  for (let index = 0; index + 1 < lines.length; index += 1) {
    const candidate = lines[index].trim();
    const underline = lines[index + 1].trim();
    if (candidate && /^=+$/.test(underline) && underline.length >= candidate.length) {
      title = candidate;
      titleLine = index + 1;
      break;
    }
  }
  const description = lineSection(lines, new Set(["description"]));
  const license = lineSection(lines, new Set(["license", "licence"]));
  return {
    status: "present",
    declaredPath,
    resolvedPath: resolved.resolvedPath,
    symlinks: resolved.links,
    sourceObjectId: resolved.entry.objectId,
    sourceSha256: sha256(resolved.content),
    title,
    titleLine,
    rolePhrase: title?.includes(":") ? title.slice(title.indexOf(":") + 1).trim() : null,
    description,
    license: license
      ? { ...license, declarationStatus: license.text ? "nonempty-section" : "empty-section" }
      : { declarationStatus: "section-absent", heading: null, lineStart: null, lineEnd: null, text: null },
  };
}

function readDeclaredText(repository, packageName, basename) {
  const path = `build/pkgs/${packageName}/${basename}`;
  if (!repository.tree.has(path)) return null;
  const resolved = repository.resolvedBlob(path);
  return {
    path,
    resolvedPath: resolved.resolvedPath,
    symlinks: resolved.links,
    objectId: resolved.entry?.objectId ?? null,
    sha256: resolved.content ? sha256(resolved.content) : null,
    text: resolved.content?.toString("utf8") ?? null,
  };
}

function dependencyToken(raw, knownPackages) {
  if (knownPackages.has(raw)) return { kind: "package", target: raw };
  if (raw === "FORCE") return { kind: "force-sentinel", target: null };
  if (/^\$\([A-Za-z0-9_]+\)$/.test(raw)) return { kind: "virtual-macro", target: raw.slice(2, -1) };
  if (raw.includes("/")) return { kind: "file-or-generated-target", target: raw };
  return { kind: "unresolved", target: null };
}

function parseDependencyFile(repository, packageName, basename, baseScope, knownPackages) {
  const source = readDeclaredText(repository, packageName, basename);
  if (!source || source.text === null) return null;
  const firstLine = source.text.replaceAll("\r\n", "\n").split("\n", 1)[0];
  const semantic = firstLine.trim() && !firstLine.trimStart().startsWith("#");
  const sides = semantic ? firstLine.split("|", 2) : [""];
  const tokens = [];
  for (let side = 0; side < sides.length; side += 1) {
    const scope = side === 1 ? "order-only" : baseScope;
    for (const raw of sides[side].trim().split(/\s+/).filter(Boolean)) {
      tokens.push({ raw, scope, ...dependencyToken(raw, knownPackages) });
    }
  }
  return {
    basename,
    path: source.path,
    resolvedPath: source.resolvedPath,
    symlinks: source.symlinks,
    sourceObjectId: source.objectId,
    sourceSha256: source.sha256,
    firstLine,
    firstLineDisposition: !firstLine.trim() ? "blank" : firstLine.trimStart().startsWith("#") ? "comment" : "declaration",
    tokens,
  };
}

function parseChecksums(repository, packageName) {
  const source = readDeclaredText(repository, packageName, "checksums.ini");
  if (!source?.text) return { source, entries: [], artifacts: [] };
  const entries = [];
  for (const [index, line] of source.text.replaceAll("\r\n", "\n").split("\n").entries()) {
    const match = line.match(/^([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$/);
    if (match) entries.push({ key: match[1], value: match[2], line: index + 1 });
  }
  const artifacts = entries.filter(({ key }) => key === "tarball" || key.startsWith("tarball_")).map((entry) => {
    const wheel = entry.value.match(/-([^-]+)-([^-]+)-([^-]+)\.whl$/);
    let wheelTags = null;
    if (wheel) {
      const platform = wheel[3];
      const platformFamily = platform === "any"
        ? "any"
        : platform.startsWith("win")
          ? "windows"
          : platform.startsWith("macosx")
            ? "macos"
            : platform.includes("linux")
              ? "linux"
              : "other";
      wheelTags = { python: wheel[1], abi: wheel[2], platform, platformFamily };
    }
    return { ...entry, wheelTags };
  });
  return { source, entries, artifacts };
}

function isProbablyText(content) {
  return !content.subarray(0, Math.min(content.length, 8192)).includes(0);
}

const PLATFORM_PATTERNS = [
  ["windows", /\b(?:windows|win32|win64|mingw|msys2?|cygwin)\b/i],
  ["macos", /\b(?:macos|mac os|darwin|os x)\b/i],
  ["linux", /\blinux\b/i],
  ["bsd", /\b(?:freebsd|openbsd|netbsd)\b/i],
];

function platformEvidence(repository, packageName, packageEntries, checksums) {
  const evidence = [];
  for (const artifact of checksums.artifacts) {
    if (!artifact.wheelTags) continue;
    evidence.push({
      kind: "wheel-platform-tag",
      platform: artifact.wheelTags.platformFamily,
      value: artifact.wheelTags.platform,
      path: checksums.source.path,
      line: artifact.line,
      polarity: "artifact-available",
    });
  }
  for (const entry of packageEntries) {
    const relative = entry.path.slice(`build/pkgs/${packageName}/`.length);
    const distro = relative.match(/^distros\/([^/]+)\.txt$/);
    if (distro) {
      evidence.push({ kind: "distribution-package-map", platform: null, value: distro[1], path: entry.path, line: null, polarity: "mapping-present" });
    }
    if (entry.mode === "120000") continue;
    const content = repository.blob(entry);
    if (content.length > 2 * 1024 * 1024 || !isProbablyText(content)) continue;
    const lines = content.toString("utf8").replaceAll("\r\n", "\n").split("\n");
    for (const [index, line] of lines.entries()) {
      for (const [platform, pattern] of PLATFORM_PATTERNS) {
        if (!pattern.test(line)) continue;
        evidence.push({
          kind: "text-mention",
          platform,
          value: line.trim().slice(0, 240),
          path: entry.path,
          line: index + 1,
          polarity: "unknown",
        });
      }
    }
  }
  return evidence.sort((left, right) =>
    compareText(left.path, right.path) || (left.line ?? 0) - (right.line ?? 0) || compareText(left.platform ?? "", right.platform ?? ""));
}

function extractFeatureEvidence(repository, knownPackages) {
  const byPackage = new Map([...knownPackages].map((name) => [name, []]));
  const pattern = /\bspkg\s*=\s*(["'])([^"']+)\1/g;
  for (const entry of repository.featureEntries) {
    const lines = repository.blob(entry).toString("utf8").replaceAll("\r\n", "\n").split("\n");
    for (const [index, line] of lines.entries()) {
      pattern.lastIndex = 0;
      for (let match = pattern.exec(line); match; match = pattern.exec(line)) {
        if (!knownPackages.has(match[2])) continue;
        byPackage.get(match[2]).push({
          kind: "literal-spkg-source-text-candidate",
          value: match[2],
          path: entry.path,
          line: index + 1,
          sourceSha256: sha256(repository.blob(entry)),
          snippet: line.trim().slice(0, 240),
        });
      }
    }
  }
  return byPackage;
}

function packageTreeEntry(repository, entry, packagePrefix) {
  const content = repository.blob(entry);
  return {
    path: entry.path,
    relativePath: entry.path.slice(packagePrefix.length),
    gitMode: entry.mode,
    gitObjectType: entry.objectType,
    gitObjectId: entry.objectId,
    kind: entry.mode === "120000" ? "symlink" : "file",
    bytes: content.length,
    sha256: sha256(content),
    symlinkTarget: entry.mode === "120000" ? content.toString("utf8") : null,
  };
}

function shortestForbiddenPaths(packages) {
  const graph = new Map(packages.map(({ name }) => [name, []]));
  for (const pkg of packages) {
    for (const declaration of pkg.dependencyDeclarations) {
      for (const token of declaration.tokens) {
        if (token.kind === "package") graph.get(pkg.name).push({ target: token.target, scope: token.scope, sourcePath: declaration.path });
      }
    }
    graph.get(pkg.name).sort((left, right) => compareText(left.target, right.target) || compareText(left.scope, right.scope));
  }
  const result = new Map();
  for (const pkg of packages) {
    const queue = [{ name: pkg.name, edges: [] }];
    const seen = new Set([pkg.name]);
    const found = new Map();
    for (let cursor = 0; cursor < queue.length; cursor += 1) {
      const current = queue[cursor];
      for (const edge of graph.get(current.name) ?? []) {
        if (seen.has(edge.target)) continue;
        seen.add(edge.target);
        const edges = [...current.edges, { from: current.name, to: edge.target, scope: edge.scope, sourcePath: edge.sourcePath }];
        if (FORBIDDEN_PROVIDERS.has(edge.target) && !found.has(edge.target)) found.set(edge.target, edges);
        queue.push({ name: edge.target, edges });
      }
    }
    result.set(pkg.name, [...found.entries()].sort(([left], [right]) => compareText(left, right)).map(([provider, edges]) => ({ provider, edges })));
  }
  return result;
}

function buildSurvey(sageSource) {
  const repository = createRepository(sageSource);
  const packageNames = [...new Set(repository.packageEntries
    .filter(({ path }) => path.endsWith("/type") && path.split("/").length === 4)
    .map(({ path }) => path.split("/")[2]))].sort(compareText);
  const knownPackages = new Set(packageNames);
  const featureEvidence = extractFeatureEvidence(repository, knownPackages);
  const entriesByPackage = new Map(packageNames.map((name) => [name, []]));
  const unassignedSourceEntries = [];
  for (const entry of repository.packageEntries) {
    const name = entry.path.split("/")[2];
    if (entriesByPackage.has(name)) entriesByPackage.get(name).push(entry);
    else unassignedSourceEntries.push(entry);
  }

  const packages = packageNames.map((name) => {
    const sourceEntries = entriesByPackage.get(name);
    const prefix = `build/pkgs/${name}/`;
    const treeEntries = sourceEntries.map((entry) => packageTreeEntry(repository, entry, prefix));
    const typeSource = readDeclaredText(repository, name, "type");
    const versionSource = readDeclaredText(repository, name, "package-version.txt");
    const document = parseSpkgDocument(repository, name);
    const checksums = parseChecksums(repository, name);
    const dependencyDeclarations = [];
    for (const [basename, scope] of DEPENDENCY_FILES) {
      const declaration = parseDependencyFile(repository, name, basename, scope, knownPackages);
      if (declaration) dependencyDeclarations.push(declaration);
    }
    const markers = Object.fromEntries(
      ["math", "huge", "has_nonfree_dependencies", "front-end"].map((marker) => [marker, repository.tree.has(`${prefix}${marker}`)]),
    );
    const unresolved = [
      { field: "functionalRole", reason: document.rolePhrase ? "raw role phrase extracted; controlled role requires review" : "no role phrase extracted" },
      { field: "featureTags", reason: "literal source-text candidates are not Sage runtime/native-doctest feature resolution" },
      {
        field: "licenseAndRedistribution",
        reason: document.license?.declarationStatus === "nonempty-section"
          ? "raw license text extracted; SPDX identity and redistribution assessment require review"
          : "no nonempty explicit License section was found",
      },
      { field: "platformSupport", reason: "artifact, distro, and text evidence do not establish supported platforms" },
      { field: "proposedSagejsRoute", reason: "route selection is a reviewed decision, not a generated package fact" },
    ];
    for (const declaration of dependencyDeclarations) {
      for (const token of declaration.tokens.filter(({ kind }) => kind === "unresolved")) {
        unresolved.push({ field: "dependencyToken", reason: `unclassified token ${JSON.stringify(token.raw)}`, evidencePath: declaration.path });
      }
    }
    return {
      name,
      packageRoot: `build/pkgs/${name}`,
      treeEntries,
      declared: {
        type: typeSource?.text.trim() || null,
        typeEvidence: typeSource && { path: typeSource.path, resolvedPath: typeSource.resolvedPath, sourceObjectId: typeSource.objectId, sourceSha256: typeSource.sha256 },
        version: versionSource?.text.trim() || null,
        versionEvidence: versionSource && { path: versionSource.path, resolvedPath: versionSource.resolvedPath, sourceObjectId: versionSource.objectId, sourceSha256: versionSource.sha256, symlinks: versionSource.symlinks },
        markers,
        checksumEntries: checksums.entries,
        artifacts: checksums.artifacts,
        checksumEvidence: checksums.source && { path: checksums.source.path, resolvedPath: checksums.source.resolvedPath, sourceObjectId: checksums.source.objectId, sourceSha256: checksums.source.sha256, symlinks: checksums.source.symlinks },
      },
      documentation: document,
      dependencyDeclarations,
      featureEvidence: featureEvidence.get(name),
      platformEvidence: platformEvidence(repository, name, sourceEntries, checksums),
      policyEvidence: { forbiddenProviderPackage: FORBIDDEN_PROVIDERS.has(name), forbiddenDependencyPaths: [] },
      unresolved,
    };
  });

  const forbiddenPaths = shortestForbiddenPaths(packages);
  for (const pkg of packages) pkg.policyEvidence.forbiddenDependencyPaths = forbiddenPaths.get(pkg.name);

  const allDependencyDeclarations = packages.flatMap(({ dependencyDeclarations }) => dependencyDeclarations);
  const allDependencyTokens = allDependencyDeclarations.flatMap(({ tokens }) => tokens);
  const allPlatformEvidence = packages.flatMap(({ platformEvidence }) => platformEvidence);
  const allFeatureEvidence = packages.flatMap(({ featureEvidence: evidence }) => evidence);
  const unassignedTreeEntries = unassignedSourceEntries.map((entry) =>
    packageTreeEntry(repository, entry, "build/pkgs/"));
  const assignedTreeEntries = packages.reduce((sum, pkg) => sum + pkg.treeEntries.length, 0);
  const serializedTreeEntries = [
    ...packages.flatMap(({ treeEntries }) => treeEntries),
    ...unassignedTreeEntries,
  ].sort((left, right) => compareText(left.path, right.path));
  const serializedPaths = serializedTreeEntries.map(({ path }) => path);
  const trackedPaths = repository.packageEntries.map(({ path }) => path).sort(compareText);
  const trackedPathsSha256 = sha256(`${trackedPaths.join("\n")}\n`);
  const serializedPathsSha256 = sha256(`${serializedPaths.join("\n")}\n`);
  const trackedIdentitiesSha256 = sha256(`${repository.packageEntries
    .map(({ path, mode, objectId }) => `${path}\t${mode}\t${objectId}`)
    .sort(compareText).join("\n")}\n`);
  const serializedIdentitiesSha256 = sha256(`${serializedTreeEntries
    .map(({ path, gitMode, gitObjectId }) => `${path}\t${gitMode}\t${gitObjectId}`)
    .join("\n")}\n`);
  const counts = {
    packages: packages.length,
    treeEntries: repository.packageEntries.length,
    treeFiles: repository.packageEntries.filter(({ mode }) => mode !== "120000").length,
    treeSymlinks: repository.packageEntries.filter(({ mode }) => mode === "120000").length,
    assignedTreeEntries,
    unassignedTreeEntries: unassignedTreeEntries.length,
    serializedTreeEntries: serializedPaths.length,
    serializedTreeFiles: serializedTreeEntries.filter(({ kind }) => kind === "file").length,
    serializedTreeSymlinks: serializedTreeEntries.filter(({ kind }) => kind === "symlink").length,
    dependencyFiles: allDependencyDeclarations.length,
    dependencyFilesByBasename: Object.fromEntries(
      [...DEPENDENCY_FILES.keys()].map((basename) => [basename, allDependencyDeclarations.filter((item) => item.basename === basename).length]),
    ),
    dependencyTokens: allDependencyTokens.length,
    dependencyTokensByKind: Object.fromEntries(
      ["package", "virtual-macro", "file-or-generated-target", "force-sentinel", "unresolved"].map((kind) => [kind, allDependencyTokens.filter((token) => token.kind === kind).length]),
    ),
    spkgDocuments: packages.filter(({ documentation }) => documentation.status === "present").length,
    spkgTitles: packages.filter(({ documentation }) => documentation.title).length,
    spkgDescriptions: packages.filter(({ documentation }) => documentation.description).length,
    nonemptyLicenseSections: packages.filter(({ documentation }) => documentation.license?.declarationStatus === "nonempty-section").length,
    emptyLicenseSections: packages.filter(({ documentation }) => documentation.license?.declarationStatus === "empty-section").length,
    absentLicenseSections: packages.filter(({ documentation }) => documentation.license?.declarationStatus === "section-absent").length,
    packagesWithoutSpkgDocument: packages.filter(({ documentation }) => documentation.status !== "present").length,
    featureEvidence: allFeatureEvidence.length,
    packagesWithFeatureEvidence: packages.filter(({ featureEvidence: evidence }) => evidence.length).length,
    platformEvidence: allPlatformEvidence.length,
    wheelPlatformEvidence: allPlatformEvidence.filter(({ kind }) => kind === "wheel-platform-tag").length,
    packagesWithForbiddenDependencyPath: packages.filter(({ policyEvidence }) => policyEvidence.forbiddenDependencyPaths.length).length,
  };
  return {
    schemaVersion: 1,
    target: { sageVersion: "10.9", sageCommit: repository.commit },
    extraction: {
      method: "exact-git-tree-package-evidence-v1",
      factualOnly: true,
      reviewedRoutesLicensesAndPlatformSupportInferred: false,
    },
    treeCoverage: { trackedPathsSha256, serializedPathsSha256, trackedIdentitiesSha256, serializedIdentitiesSha256 },
    counts,
    packages,
    unassignedTreeEntries,
  };
}

function selfTest(survey) {
  const expected = {
    packages: 437,
    treeEntries: 5771,
    treeFiles: 5733,
    treeSymlinks: 38,
    assignedTreeEntries: 5761,
    unassignedTreeEntries: 10,
    serializedTreeEntries: 5771,
    serializedTreeFiles: 5733,
    serializedTreeSymlinks: 38,
    dependencyFiles: 410,
    spkgDocuments: 431,
    spkgTitles: 431,
    spkgDescriptions: 418,
    nonemptyLicenseSections: 365,
    emptyLicenseSections: 20,
    absentLicenseSections: 46,
    packagesWithoutSpkgDocument: 6,
    packagesWithForbiddenDependencyPath: 24,
  };
  for (const [field, value] of Object.entries(expected)) {
    if (survey.counts[field] !== value) fail(`self-test expected counts.${field}=${value}, found ${survey.counts[field]}`);
  }
  const expectedDependencyFiles = { dependencies: 390, dependencies_check: 14, dependencies_optional: 4, dependencies_order_only: 2 };
  for (const [field, value] of Object.entries(expectedDependencyFiles)) {
    if (survey.counts.dependencyFilesByBasename[field] !== value) {
      fail(`self-test expected ${field}=${value}, found ${survey.counts.dependencyFilesByBasename[field]}`);
    }
  }
  const unresolved = survey.packages.flatMap((pkg) => pkg.dependencyDeclarations.flatMap((declaration) =>
    declaration.tokens.filter(({ kind }) => kind === "unresolved").map(({ raw }) => `${pkg.name}:${declaration.basename}:${raw}`)));
  if (unresolved.length !== 1 || unresolved[0] !== "mathics:dependencies_check:importlib_metadata") {
    fail(`self-test expected the one explicit unresolved dependency token mathics:dependencies_check:importlib_metadata, found: ${unresolved.join(", ")}`);
  }
  const names = survey.packages.map(({ name }) => name);
  if (new Set(names).size !== names.length) fail("self-test found duplicate package names");
  if (names.some((name, index) => index && compareText(names[index - 1], name) >= 0)) fail("self-test package order is not strictly sorted");
  for (const pkg of survey.packages) {
    if (!pkg.treeEntries.length) fail(`self-test package has no tree entries: ${pkg.name}`);
    if (pkg.unresolved.length < 5) fail(`self-test package lacks explicit unresolved review fields: ${pkg.name}`);
  }
  const serializedPaths = [
    ...survey.packages.flatMap(({ treeEntries }) => treeEntries.map(({ path }) => path)),
    ...survey.unassignedTreeEntries.map(({ path }) => path),
  ];
  if (new Set(serializedPaths).size !== serializedPaths.length) fail("self-test found a tree entry serialized more than once");
  if (serializedPaths.length !== survey.counts.treeEntries) {
    fail(`self-test serialized ${serializedPaths.length} of ${survey.counts.treeEntries} tree entries`);
  }
  if (survey.treeCoverage.trackedPathsSha256 !== survey.treeCoverage.serializedPathsSha256) {
    fail("self-test serialized tree-entry path set differs from the tracked Git tree");
  }
  if (survey.treeCoverage.trackedIdentitiesSha256 !== survey.treeCoverage.serializedIdentitiesSha256) {
    fail("self-test serialized tree-entry modes or object identities differ from the tracked Git tree");
  }
  const serializedFiles = survey.packages.flatMap(({ treeEntries }) => treeEntries)
    .concat(survey.unassignedTreeEntries).filter(({ kind }) => kind === "file").length;
  const serializedSymlinks = survey.packages.flatMap(({ treeEntries }) => treeEntries)
    .concat(survey.unassignedTreeEntries).filter(({ kind }) => kind === "symlink").length;
  if (serializedFiles !== survey.counts.treeFiles || serializedSymlinks !== survey.counts.treeSymlinks) {
    fail(`self-test serialized file/symlink counts ${serializedFiles}/${serializedSymlinks} do not match tracked counts ${survey.counts.treeFiles}/${survey.counts.treeSymlinks}`);
  }
  const expectedUnassigned = [
    "build/pkgs/_python3.12/distros/arch.txt",
    "build/pkgs/_python3.12/distros/conda.txt",
    "build/pkgs/_python3.12/distros/debian.txt",
    "build/pkgs/_python3.12/distros/fedora.txt",
    "build/pkgs/_python3.12/distros/freebsd.txt",
    "build/pkgs/_python3.12/distros/homebrew.txt",
    "build/pkgs/_python3.12/distros/macports.txt",
    "build/pkgs/_python3.12/distros/opensuse.txt",
    "build/pkgs/palettable/distros/fedora.txt",
    "build/pkgs/pint/distros/fedora.txt",
  ];
  const actualUnassigned = survey.unassignedTreeEntries.map(({ path }) => path);
  if (JSON.stringify(actualUnassigned) !== JSON.stringify(expectedUnassigned)) {
    fail(`self-test unexpected unassigned tree entries: ${actualUnassigned.join(", ")}`);
  }
  return { ok: true, target: survey.target, counts: survey.counts };
}

const options = parseArguments(process.argv.slice(2));
const survey = buildSurvey(options.sageSource);
const testResult = selfTest(survey);
const value = options.selfTest ? testResult : survey;
const output = `${JSON.stringify(value, null, 2)}\n`;
if (options.output) writeFileSync(options.output, output);
else process.stdout.write(output);

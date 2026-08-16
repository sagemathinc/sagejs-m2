#!/usr/bin/env node
"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const HERE = __dirname;
const REPO = path.resolve(HERE, "../../../../..");
const OUTPUT = process.argv[2] ?? path.join(HERE, "sagejs-measurement.json");
const sha256 = (value) => crypto.createHash("sha256").update(value).digest("hex");

function errorClass(error) {
  const text = String(error?.message ?? error);
  return ["ModuleNotFoundError", "ImportError", "NameError", "AttributeError", "NotImplementedError", "TypeError", "ValueError"]
    .find((name) => text.includes(name)) ?? error?.name ?? "Error";
}

async function evaluate(session, id, source) {
  const before = process.resourceUsage();
  const started = process.hrtime.bigint();
  try {
    const answer = await session.evaluate(source);
    const after = process.resourceUsage();
    return {
      id,
      sourceSha256: sha256(source),
      status: "passed",
      repr: answer.repr,
      reprSha256: sha256(answer.repr),
      errorClass: null,
      wallNanoseconds: Number(process.hrtime.bigint() - started),
      userCpuMicroseconds: after.userCPUTime - before.userCPUTime,
      systemCpuMicroseconds: after.systemCPUTime - before.systemCPUTime,
    };
  } catch (error) {
    const after = process.resourceUsage();
    const text = String(error?.message ?? error);
    return {
      id,
      sourceSha256: sha256(source),
      status: "exception",
      repr: null,
      reprSha256: null,
      errorClass: errorClass(error),
      errorMessageSha256: sha256(text),
      wallNanoseconds: Number(process.hrtime.bigint() - started),
      userCpuMicroseconds: after.userCPUTime - before.userCPUTime,
      systemCpuMicroseconds: after.systemCPUTime - before.systemCPUTime,
    };
  }
}

async function evaluateIsolated(createSage, id, source) {
  const session = await createSage();
  try {
    return await evaluate(session, id, source);
  } finally {
    await session.close();
  }
}

function implementationFiles() {
  const files = [];
  function visit(relative) {
    const absolute = path.join(REPO, relative);
    for (const entry of fs.readdirSync(absolute, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const child = path.join(relative, entry.name);
      if (entry.isDirectory()) {
        if (!["node_modules", "dist", "build", "generated", "vendor"].includes(entry.name)) visit(child);
      } else if (/\.(?:py|pyi|ts|js|cjs|mjs|c|h|json)$/.test(entry.name)) {
        files.push(child);
      }
    }
  }
  for (const root of ["src", "packages"]) visit(root);
  return files;
}

async function main() {
  const { createSage } = require(path.join(REPO, "dist/tools/kernel.js"));
  const probes = [];
  probes.push(await evaluateIsolated(createSage, "exact-module-import", "from sage.homology.graded_resolution import GradedFiniteFreeResolution, GradedFiniteFreeResolution_singular\nTrue"));
  probes.push(await evaluateIsolated(createSage, "global-graded-resolution-class", "GradedFiniteFreeResolution"));
  probes.push(await evaluateIsolated(createSage, "existing-polynomial-ideal", "R = PolynomialRing(QQ, names=('x','y'))\nx,y = R.gens()\nI = R.ideal(x^2, y^3)\n(len(I.gens()), I.gens())"));
  probes.push(await evaluateIsolated(createSage, "existing-groebner-basis", "R = PolynomialRing(QQ, names=('x','y'))\nx,y = R.gens()\nI = R.ideal(x^2, y^3)\nI.groebner_basis()"));
  probes.push(await evaluateIsolated(createSage, "selected-constructor-workflow", "R = PolynomialRing(QQ, names=('x','y'))\nx,y = R.gens()\nI = R.ideal(x^2, y^3)\nr = I.graded_free_resolution(algorithm='heuristic')\n(r.shifts(1), r.betti(1))"));
  probes.push(await evaluateIsolated(createSage, "existing-matrix-product", "A = matrix(QQ, 1, 2, [1,2])\nB = matrix(QQ, 2, 1, [2,-1])\nA*B"));

  const files = implementationFiles();
    const terms = [
      "class GradedFiniteFreeResolution",
      "class GradedFiniteFreeResolution_singular",
      "class FiniteFreeResolution",
      "def graded_free_resolution",
      "def syzygy_module",
      "def syzygies",
      "class FreeModule",
      "class PolynomialIdeal",
      "def groebner_basis",
    ];
    const sourceMatches = Object.fromEntries(terms.map((term) => [term, []]));
    for (const relative of files) {
      const text = fs.readFileSync(path.join(REPO, relative), "utf8");
      for (const term of terms) if (text.includes(term)) sourceMatches[term].push(relative);
    }
    const requiredCanonicalPaths = [
      "src/lib/sage/homology/graded_resolution.py",
      "src/lib/sage/homology/free_resolution.py",
      "src/lib/sage/modules/free_module.py",
      "src/lib/sage/modules/free_module_element.py",
      "src/lib/sage/rings/ideal.py",
      "src/lib/sage/rings/polynomial/laurent_polynomial_ring.py",
      "src/lib/sage/libs/singular/function.py",
      "src/lib/sage/libs/singular/singular.py",
    ];
    const canonicalPathStatus = requiredCanonicalPaths.map((relative) => ({
      path: relative,
      present: fs.existsSync(path.join(REPO, relative)),
    }));
    const manifests = [
      "package.json",
      ...fs.readdirSync(path.join(REPO, "packages"), { withFileTypes: true })
        .filter((entry) => entry.isDirectory() && fs.existsSync(path.join(REPO, "packages", entry.name, "package.json")))
        .map((entry) => path.join("packages", entry.name, "package.json")),
    ].sort();
    const dependencyNames = [...new Set(manifests.flatMap((relative) => {
      const value = JSON.parse(fs.readFileSync(path.join(REPO, relative), "utf8"));
      return Object.keys({ ...(value.dependencies ?? {}), ...(value.optionalDependencies ?? {}), ...(value.devDependencies ?? {}) });
    }))].sort();
    const byId = Object.fromEntries(probes.map((row) => [row.id, row]));
    const result = {
      schemaVersion: 1,
      artifactKind: "sagejs-m2-clu-005565-gap-measurement",
      clusterId: "clu-005565",
      target: {
        sagejsCommit: execFileSync("git", ["rev-parse", "HEAD^{commit}"], { cwd: REPO, encoding: "utf8" }).trim(),
        node: process.version,
      },
      host: {
        hostname: os.hostname(),
        machine: os.arch(),
        logicalCpus: os.cpus().length,
        cpuModel: os.cpus()[0].model,
        kernel: os.release(),
      },
      probes,
      sourceScan: {
        roots: ["src", "packages"],
        excludedDirectories: ["node_modules", "dist", "build", "generated", "vendor"],
        fileCount: files.length,
        terms: sourceMatches,
      },
      canonicalPathStatus,
      dependencyScan: { manifestPaths: manifests, dependencyNames },
      resourceObservation: { ...process.resourceUsage(), qualifier: "Node process RUSAGE_SELF only" },
      gates: {
        exactModuleAbsent: byId["exact-module-import"].status === "exception",
        globalClassAbsent: byId["global-graded-resolution-class"].status === "exception",
        selectedWorkflowFailsClosed: byId["selected-constructor-workflow"].status === "exception",
        selectedClassesAbsent: ["class GradedFiniteFreeResolution", "class GradedFiniteFreeResolution_singular", "class FiniteFreeResolution"].every((term) => sourceMatches[term].length === 0),
        gradedResolutionMethodAbsent: sourceMatches["def graded_free_resolution"].length === 0,
        syzygyApiAbsent: sourceMatches["def syzygy_module"].length === 0 && sourceMatches["def syzygies"].length === 0,
        canonicalPrerequisitePathsAbsent: canonicalPathStatus.every((row) => !row.present),
        polynomialIdealAndGroebnerPresent: ["existing-polynomial-ideal", "existing-groebner-basis"].every((id) => byId[id].status === "passed") && sourceMatches["class PolynomialIdeal"].length > 0 && sourceMatches["def groebner_basis"].length > 0,
        exactMatrixProductPresent: byId["existing-matrix-product"].status === "passed",
        forbiddenWholeCasDependencyAbsent: !dependencyNames.some((name) => /(?:^|[-_.])(singular|sage|pari|cypari|maxima|gap)(?:$|[-_.])/i.test(name)),
      },
    };
  const encoded = `${JSON.stringify(result, null, 2)}\n`;
  fs.writeFileSync(OUTPUT, encoded);
  console.log(JSON.stringify({ output: OUTPUT, sha256: sha256(encoded), gates: result.gates }));
  if (!Object.values(result.gates).every(Boolean)) process.exitCode = 2;
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

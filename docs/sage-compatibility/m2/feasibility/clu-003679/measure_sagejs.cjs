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
  return ["ModuleNotFoundError", "ImportError", "NameError", "NotImplementedError", "TypeError", "ValueError"]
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

function implementationFiles() {
  const files = [];
  function visit(relative) {
    const absolute = path.join(REPO, relative);
    for (const entry of fs.readdirSync(absolute, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const child = path.join(relative, entry.name);
      if (entry.isDirectory()) {
        if (!["node_modules", "dist", "build", "generated"].includes(entry.name)) visit(child);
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
  const session = await createSage();
  try {
    const probes = [];
    probes.push(await evaluate(session, "exact-module-import", "from sage.quadratic_forms.ternary import evaluate\nTrue"));
    probes.push(await evaluate(session, "global-TernaryQF", "TernaryQF"));
    probes.push(await evaluate(session, "selected-workflow", "from sage.quadratic_forms.ternary import evaluate\nQ = TernaryQF([1, 2, 3, -1, 0, 0])\nv = (1, -1, 19)\n(Q(v), evaluate(1, 2, 3, -1, 0, 0, v))"));
    probes.push(await evaluate(session, "existing-xgcd", "xgcd(12, 15)"));
    probes.push(await evaluate(session, "existing-inverse-mod", "inverse_mod(3, 4000)"));
    probes.push(await evaluate(session, "existing-matrix-determinant", "matrix(ZZ, 3, 3, [6,1,0,4,1,0,12,0,1]).det()"));

    const files = implementationFiles();
    const terms = [
      "class TernaryQF",
      "def _reduced_ternary_form_eisenstein_with_matrix",
      "def _find_all_ternary_qf_by_level_disc",
      "def _find_p_neighbor_from_vec",
      "def xgcd",
      "def inverse_mod",
    ];
    const sourceMatches = Object.fromEntries(terms.map((term) => [term, []]));
    for (const relative of files) {
      const text = fs.readFileSync(path.join(REPO, relative), "utf8");
      for (const term of terms) if (text.includes(term)) sourceMatches[term].push(relative);
    }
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
      artifactKind: "sagejs-m2-clu-003679-gap-measurement",
      clusterId: "clu-003679",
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
        excludedDirectories: ["node_modules", "dist", "build", "generated"],
        fileCount: files.length,
        terms: sourceMatches,
      },
      dependencyScan: { manifestPaths: manifests, dependencyNames },
      resourceObservation: { ...process.resourceUsage(), qualifier: "Node process RUSAGE_SELF only" },
      gates: {
        exactModuleAbsent: byId["exact-module-import"].status === "exception",
        publicTernaryQFAbsent: byId["global-TernaryQF"].status === "exception",
        selectedWorkflowFailsClosed: byId["selected-workflow"].status === "exception",
        selectedAlgorithmBodiesAbsent: [
          "def _reduced_ternary_form_eisenstein_with_matrix",
          "def _find_all_ternary_qf_by_level_disc",
          "def _find_p_neighbor_from_vec",
        ].every((term) => sourceMatches[term].length === 0),
        selectedValueTypeAbsent: sourceMatches["class TernaryQF"].length === 0,
        arithmeticPrerequisitesPresent: ["existing-xgcd", "existing-inverse-mod", "existing-matrix-determinant"].every((id) => byId[id].status === "passed"),
        arithmeticPrerequisiteSourcesPresent: sourceMatches["def xgcd"].length > 0 && sourceMatches["def inverse_mod"].length > 0,
        forbiddenWholeCasDependencyAbsent: !dependencyNames.some((name) => /(?:^|[-_.])(pari|cypari|sage)(?:$|[-_.])/i.test(name)),
      },
    };
    const encoded = `${JSON.stringify(result, null, 2)}\n`;
    fs.writeFileSync(OUTPUT, encoded);
    console.log(JSON.stringify({ output: OUTPUT, sha256: sha256(encoded), gates: result.gates }));
    if (!Object.values(result.gates).every(Boolean)) process.exitCode = 2;
  } finally {
    await session.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

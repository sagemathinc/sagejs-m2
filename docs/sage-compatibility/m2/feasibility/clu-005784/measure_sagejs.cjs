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
const sha256 = (data) => crypto.createHash("sha256").update(data).digest("hex");

function errorClass(error) {
  const text = String(error?.message ?? error);
  return ["ModuleNotFoundError", "ImportError", "NameError", "NotImplementedError", "TypeError", "ValueError"].find((name) => text.includes(name)) ?? error?.name ?? "Error";
}

async function evaluate(session, id, source) {
  const before = process.resourceUsage();
  const started = process.hrtime.bigint();
  try {
    const answer = await session.evaluate(source);
    const after = process.resourceUsage();
    return { id, sourceSha256: sha256(source), status: "passed", repr: answer.repr, reprSha256: sha256(answer.repr), errorClass: null, wallNanoseconds: Number(process.hrtime.bigint() - started), userCpuMicroseconds: after.userCPUTime - before.userCPUTime, systemCpuMicroseconds: after.systemCPUTime - before.systemCPUTime };
  } catch (error) {
    const after = process.resourceUsage();
    const text = String(error?.message ?? error);
    return { id, sourceSha256: sha256(source), status: "exception", repr: null, reprSha256: null, errorClass: errorClass(error), errorMessageSha256: sha256(text), wallNanoseconds: Number(process.hrtime.bigint() - started), userCpuMicroseconds: after.userCPUTime - before.userCPUTime, systemCpuMicroseconds: after.systemCPUTime - before.systemCPUTime };
  }
}

function implementationFiles() {
  const roots = ["src", "packages"];
  const files = [];
  function visit(relative) {
    const absolute = path.join(REPO, relative);
    for (const entry of fs.readdirSync(absolute, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const child = path.join(relative, entry.name);
      if (entry.isDirectory()) {
        if (!["node_modules", "dist", "build", "generated"].includes(entry.name)) visit(child);
      } else if (/\.(?:py|pyi|ts|tsx|js|cjs|mjs|json)$/.test(entry.name)) {
        files.push(child);
      }
    }
  }
  for (const root of roots) visit(root);
  return files;
}

async function main() {
  const { createSage } = require(path.join(REPO, "dist/tools/kernel.js"));
  const session = await createSage();
  try {
    const probes = [];
    probes.push(await evaluate(session, "exact-module-import", "from sage.lfunctions.pari import lfun_quadratic_form, LFunction\nTrue"));
    probes.push(await evaluate(session, "global-lfun-quadratic-form", "lfun_quadratic_form"));
    probes.push(await evaluate(session, "global-LFunction", "LFunction"));
    probes.push(await evaluate(session, "global-QuadraticForm", "QuadraticForm"));
    probes.push(await evaluate(session, "selected-workflow", "from sage.lfunctions.pari import lfun_quadratic_form, LFunction\nQ = QuadraticForm(ZZ, 2, [2,3,4])\nL = LFunction(lfun_quadratic_form(Q))\nL(3)"));

    const files = implementationFiles();
    const terms = ["lfun_quadratic_form", "class LFunction", "class QuadraticForm"];
    const sourceMatches = Object.fromEntries(terms.map((term) => [term, []]));
    for (const relative of files) {
      const text = fs.readFileSync(path.join(REPO, relative), "utf8");
      for (const term of terms) if (text.includes(term)) sourceMatches[term].push(relative);
    }
    const manifests = ["package.json", ...fs.readdirSync(path.join(REPO, "packages"), { withFileTypes: true }).filter((x) => x.isDirectory() && fs.existsSync(path.join(REPO, "packages", x.name, "package.json"))).map((x) => path.join("packages", x.name, "package.json"))];
    const dependencyNames = [...new Set(manifests.flatMap((relative) => {
      const value = JSON.parse(fs.readFileSync(path.join(REPO, relative), "utf8"));
      return Object.keys({ ...(value.dependencies ?? {}), ...(value.optionalDependencies ?? {}), ...(value.devDependencies ?? {}) });
    }))].sort();
    const result = {
      schemaVersion: 1,
      artifactKind: "sagejs-m2-clu-005784-sagejs-gap-measurement",
      clusterId: "clu-005784",
      target: { sagejsCommit: execFileSync("git", ["rev-parse", "HEAD^{commit}"], { cwd: REPO, encoding: "utf8" }).trim(), node: process.version },
      host: { hostname: os.hostname(), machine: os.arch(), logicalCpus: os.cpus().length, cpuModel: os.cpus()[0].model, kernel: os.release() },
      probes,
      sourceScan: { roots: ["src", "packages"], excludedDirectories: ["node_modules", "dist", "build", "generated"], fileCount: files.length, terms: sourceMatches },
      dependencyScan: { manifestPaths: manifests.sort(), dependencyNames },
      resourceObservation: { ...process.resourceUsage(), qualifier: "Node process RUSAGE_SELF only" },
      gates: {
        exactModuleAbsent: probes.find((x) => x.id === "exact-module-import").status === "exception",
        allRequiredSymbolsAbsent: probes.filter((x) => x.id.startsWith("global-")).every((x) => x.status === "exception"),
        selectedWorkflowFailsClosed: probes.find((x) => x.id === "selected-workflow").status === "exception",
        noImplementationSurfaceFound: Object.values(sourceMatches).every((values) => values.length === 0),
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

main().catch((error) => { console.error(error); process.exitCode = 1; });

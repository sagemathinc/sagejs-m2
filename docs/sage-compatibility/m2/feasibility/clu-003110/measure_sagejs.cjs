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
const OPERATIONS = [
  "BKZ",
  "charpoly",
  "column",
  "decomposition",
  "index_in_saturation",
  "insert_row",
  "integer_valued_polynomials_generators",
  "inverse_of_unit",
  "is_LLL_reduced",
  "is_primitive",
  "minpoly",
  "p_minimal_polynomials",
  "pivots",
  "row",
  "saturation",
  "smith_form",
  "transpose",
].sort();
const EXPECTED_EXISTING = [
  "charpoly",
  "column",
  "insert_row",
  "inverse_of_unit",
  "minpoly",
  "pivots",
  "row",
  "smith_form",
  "transpose",
].sort();
const sha256 = (data) => crypto.createHash("sha256").update(data).digest("hex");

function classify(error) {
  const text = String(error?.message ?? error);
  return ["ModuleNotFoundError", "ImportError", "AttributeError", "NameError", "NotImplementedError", "TypeError", "ValueError"]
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
      errorClass: classify(error),
      errorMessageSha256: sha256(text),
      wallNanoseconds: Number(process.hrtime.bigint() - started),
      userCpuMicroseconds: after.userCPUTime - before.userCPUTime,
      systemCpuMicroseconds: after.systemCPUTime - before.systemCPUTime,
    };
  }
}

async function main() {
  const { createSage } = require(path.join(REPO, "dist/tools/kernel.js"));
  const session = await createSage();
  try {
    const probes = [];
    probes.push(await evaluate(
      session,
      "exact-module-import",
      "from sage.matrix.matrix_integer_dense import Matrix_integer_dense\nMatrix_integer_dense",
    ));
    for (const operation of OPERATIONS) {
      probes.push(await evaluate(
        session,
        `surface-${operation}`,
        `A = matrix(ZZ, 3, 3, range(9))\nhasattr(A, '${operation}')`,
      ));
    }
    const semanticSources = {
      "basic-row-column": "A=matrix(ZZ,3,2,[1,-2,3,4,-1,0]); (A.row(-1),A.column(-1))",
      "insert-row": "A=matrix(ZZ,3,2,[1,-2,3,4,-1,0]); A.insert_row(1,[7,8])",
      transpose: "A=matrix(ZZ,3,2,[1,-2,3,4,-1,0]); A.transpose()",
      "charpoly-minpoly": "A=matrix(ZZ,3,3,range(9)); (A.charpoly(),A.minpoly())",
      pivots: "A=matrix(ZZ,3,3,range(9)); A.pivots()",
      "smith-form": "A=matrix(ZZ,3,3,range(9)); D,U,V=A.smith_form(); (D.diagonal(),U*A*V==D,abs(U.det()),abs(V.det()))",
      "inverse-of-unit": "A=matrix(ZZ,2,[2,1,1,1]); B=A.inverse_of_unit(); (B,A*B==identity_matrix(ZZ,2),B.base_ring())",
    };
    for (const [id, source] of Object.entries(semanticSources)) {
      probes.push(await evaluate(session, `semantic-${id}`, source));
    }
    probes.push(
      await evaluate(
        session,
        "edge-smith-no-transformation",
        "A=matrix(ZZ,3,3,range(9)); A.smith_form(transformation=False)",
      ),
      await evaluate(
        session,
        "edge-inverse-of-unit-parent",
        "A=matrix(ZZ,2,[2,1,1,1]); A.inverse_of_unit().base_ring()",
      ),
    );
    const surfaces = Object.fromEntries(
      OPERATIONS.map((operation) => {
        const probe = probes.find((row) => row.id === `surface-${operation}`);
        return [operation, probe.status === "passed" && probe.repr === "True"];
      }),
    );
    const source = fs.readFileSync(path.join(REPO, "src/baselib/matrix.py"), "utf8");
    const sourceDefinitions = Object.fromEntries(
      OPERATIONS.map((operation) => [
        operation,
        new RegExp(`^\\s+def ${operation.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\(`, "m").test(source),
      ]),
    );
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
    const semanticProbes = probes.filter((row) => row.id.startsWith("semantic-"));
    const smithWithoutTransformation = probes.find((row) => row.id === "edge-smith-no-transformation");
    const inverseParent = probes.find((row) => row.id === "edge-inverse-of-unit-parent");
    const result = {
      schemaVersion: 1,
      artifactKind: "sagejs-m2-clu-003110-sagejs-surface-measurement",
      clusterId: "clu-003110",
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
      operations: OPERATIONS,
      expectedExisting: EXPECTED_EXISTING,
      surfaces,
      sourceDefinitions,
      probes,
      dependencyScan: { manifestPaths: manifests, dependencyNames },
      resourceObservation: process.resourceUsage(),
      gates: {
        exactModuleImportAbsent: probes.find((row) => row.id === "exact-module-import").status === "exception",
        allOperationsAccounted: Object.keys(surfaces).length === 17,
        existingSurfaceExact: JSON.stringify(Object.keys(surfaces).filter((name) => surfaces[name]).sort()) === JSON.stringify(EXPECTED_EXISTING),
        existingSemanticProbesPass: semanticProbes.every((row) => row.status === "passed"),
        knownExistingIncompatibilitiesMeasured:
          smithWithoutTransformation.status === "passed"
          && smithWithoutTransformation.repr.startsWith("(")
          && inverseParent.status === "passed"
          && inverseParent.repr === "Rational Field",
        sourceAndRuntimeAgree: OPERATIONS.every((name) => sourceDefinitions[name] === surfaces[name]),
        selectedSurfaceIncomplete: Object.values(surfaces).some((value) => !value),
        forbiddenWholeCasDependencyAbsent: !dependencyNames.some((name) => /(?:^|[-_.])(pari|singular|gap|maxima|sage)(?:$|[-_.])/i.test(name)),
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

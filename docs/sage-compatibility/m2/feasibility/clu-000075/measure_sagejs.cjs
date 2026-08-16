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
const OPERATION_NAMES = [
  "at",
  "dummy_diff",
  "dummy_integrate",
  "dummy_inverse_laplace",
  "dummy_laplace",
  "dummy_pochhammer",
  "inverse_laplace",
  "laplace",
  "lim",
  "limit",
  "mapped_opts",
  "maxima_options",
  "minpoly",
  "mma_free_limit",
  "nintegral",
  "nintegrate",
  "symbolic_expression_from_maxima_string",
  "symbolic_expression_from_string",
  "symbolic_product",
  "symbolic_sum",
].sort();

const sha256 = (data) => crypto.createHash("sha256").update(data).digest("hex");

function errorClass(error) {
  const text = String(error?.message ?? error);
  for (const kind of [
    "ModuleNotFoundError",
    "ImportError",
    "NameError",
    "NotImplementedError",
    "TypeError",
    "ValueError",
  ]) {
    if (text.includes(kind)) return kind;
  }
  return error?.name ?? "Error";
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

async function main() {
  const { createSage } = require(path.join(REPO, "dist/tools/kernel.js"));
  const session = await createSage();
  try {
    const probes = [];
    probes.push(
      await evaluate(
        session,
        "exact-module-import",
        `from sage.calculus.calculus import ${OPERATION_NAMES.join(", ")}\nTrue`,
      ),
    );
    for (const name of OPERATION_NAMES) {
      probes.push(await evaluate(session, `global-${name}`, name));
    }
    probes.push(
      await evaluate(session, "supported-limit", "limit(sin(2*x)/tan(3*x), x=0)"),
      await evaluate(
        session,
        "supported-laplace-method",
        "t,s=var('t s'); sin(t).laplace(t,s)",
      ),
      await evaluate(
        session,
        "supported-inverse-laplace",
        "t,s=var('t s'); inverse_laplace(1/(s^2+1),s,t)",
      ),
      await evaluate(
        session,
        "supported-numerical-integral",
        "numerical_integral(sin(x),0,pi)",
      ),
      await evaluate(
        session,
        "related-qqbar-minpoly",
        "QQbar(sqrt(2)).minpoly()",
      ),
    );
    const packageJson = JSON.parse(
      fs.readFileSync(path.join(REPO, "package.json"), "utf8"),
    );
    const dependencyNames = Object.keys({
      ...(packageJson.dependencies ?? {}),
      ...(packageJson.optionalDependencies ?? {}),
      ...(packageJson.devDependencies ?? {}),
    }).sort();
    const globals = Object.fromEntries(
      probes
        .filter((row) => row.id.startsWith("global-"))
        .map((row) => [row.id.slice("global-".length), row.status === "passed"]),
    );
    const semantic = Object.fromEntries(
      probes
        .filter((row) => row.id.startsWith("supported-") || row.id.startsWith("related-"))
        .map((row) => [row.id, row.status === "passed"]),
    );
    const result = {
      schemaVersion: 1,
      artifactKind: "sagejs-m2-clu-000075-sagejs-surface-measurement",
      clusterId: "clu-000075",
      target: {
        sagejsCommit: execFileSync("git", ["rev-parse", "HEAD^{commit}"], {
          cwd: REPO,
          encoding: "utf8",
        }).trim(),
        node: process.version,
      },
      host: {
        hostname: os.hostname(),
        machine: os.arch(),
        logicalCpus: os.cpus().length,
        cpuModel: os.cpus()[0].model,
        kernel: os.release(),
      },
      operationNames: OPERATION_NAMES,
      probes,
      resourceObservation: process.resourceUsage(),
      dependencyNames,
      gates: {
        exactPublicModuleAbsent:
          probes.find((row) => row.id === "exact-module-import").status === "exception",
        allOperationsAccounted: Object.keys(globals).length === 20,
        partialExistingSymbolicRoutesMeasured: Object.values(semantic).every(Boolean),
        selectedPublicSurfaceIncomplete: Object.values(globals).some((value) => !value),
        forbiddenWholeCasDependencyAbsent: !dependencyNames.some((name) =>
          /(?:^|[-_.])(maxima|gap|singular|pari)(?:$|[-_.])/i.test(name),
        ),
      },
    };
    const encoded = `${JSON.stringify(result, null, 2)}\n`;
    fs.mkdirSync(path.dirname(OUTPUT), { recursive: true });
    fs.writeFileSync(OUTPUT, encoded);
    console.log(
      JSON.stringify({ output: OUTPUT, sha256: sha256(encoded), gates: result.gates }),
    );
    if (!Object.values(result.gates).every(Boolean)) process.exitCode = 2;
  } finally {
    await session.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

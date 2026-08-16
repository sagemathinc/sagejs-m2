#!/usr/bin/env node
"use strict";

const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const HERE = __dirname;
const ROOT = path.resolve(HERE, "../../../../..");
const OUTPUT = process.argv[2] ?? path.join(HERE, "sagejs-measurement.json");
const SOURCE = path.join(ROOT, "src/lib/sage/graphs/pq_trees.py");

const sha256 = (data) => crypto.createHash("sha256").update(data).digest("hex");

function median(values) {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

async function main() {
  const { createSage } = require(path.join(ROOT, "dist/tools/kernel.js"));
  const session = await createSage({ mode: "python" });
  try {
    await session.evaluate(
      [
        "from sage.graphs.pq_trees import reorder_sets",
        "def pq_contiguous(ordering, value):",
        "    indices=[i for i, leaf in enumerate(ordering) if value in leaf]",
        "    return not indices or indices == list(range(indices[0], indices[-1]+1))",
        "def pq_benchmark(size):",
        "    family=[{i,i+1,i+2} for i in range(size)]",
        "    permutation=list(range(size))[::2]+list(range(size))[1::2]",
        "    result=reorder_sets([family[i] for i in permutation])",
        "    return all(pq_contiguous(result,v) for v in set().union(*family))",
      ].join("\n"),
    );
    const benchmark = [];
    for (const familySize of [8, 16, 32, 64, 128]) {
      const samples = [];
      for (let repetition = 0; repetition < 7; repetition += 1) {
        const started = process.hrtime.bigint();
        const answer = await session.evaluate(`pq_benchmark(${familySize})`);
        samples.push(Number(process.hrtime.bigint() - started));
        if (answer.repr !== "True") throw new Error(`invalid benchmark result at ${familySize}`);
      }
      benchmark.push({
        familySize,
        repetitions: 7,
        wallNanoseconds: samples,
        medianWallNanoseconds: median(samples),
        minimumWallNanoseconds: Math.min(...samples),
        maximumWallNanoseconds: Math.max(...samples),
        boundary: "end-to-end session.evaluate including generated-code execution; one session; first sample retained",
      });
    }

    const source = fs.readFileSync(SOURCE);
    const manifests = [
      "package.json",
      ...fs
        .readdirSync(path.join(ROOT, "packages"), { withFileTypes: true })
        .filter((entry) => entry.isDirectory() && fs.existsSync(path.join(ROOT, "packages", entry.name, "package.json")))
        .map((entry) => path.join("packages", entry.name, "package.json")),
    ].sort();
    const dependencies = [...new Set(manifests.flatMap((relative) => {
      const value = JSON.parse(fs.readFileSync(path.join(ROOT, relative), "utf8"));
      return Object.keys({ ...(value.dependencies ?? {}), ...(value.optionalDependencies ?? {}), ...(value.devDependencies ?? {}) });
    }))].sort();
    const sourceText = source.toString("utf8");
    const result = {
      schemaVersion: 1,
      artifactKind: "sagejs-m2-pq-tree-runtime-measurement",
      clusterId: "clu-005118",
      target: {
        commit: execFileSync("git", ["rev-parse", "HEAD^{commit}"], { cwd: ROOT, encoding: "utf8" }).trim(),
        node: process.version,
      },
      host: {
        hostname: os.hostname(),
        platform: process.platform,
        architecture: process.arch,
        kernel: os.release(),
        logicalCpuCount: os.cpus().length,
        cpuModel: os.cpus()[0].model,
        totalMemoryBytes: os.totalmem(),
      },
      implementation: {
        path: path.relative(ROOT, SOURCE),
        bytes: source.length,
        lines: sourceText.split("\n").length - 1,
        sha256: sha256(source),
        imports: [...sourceText.matchAll(/^from ([\w.]+) import/gm)].map((match) => match[1]),
      },
      benchmark,
      benchmarkCap: {
        maximumMeasuredFamilySize: 128,
        repetitionsPerCell: 7,
        rationale: "The evidence collector is capped below the 120-second lane budget; larger families belong to the retained post-integration performance ladder.",
      },
      dependencyScan: { manifestPaths: manifests, dependencyNames: dependencies },
      resourceObservation: {
        ...process.resourceUsage(),
        qualifier: "Node process RUSAGE_SELF after one session and benchmark ladder; not a process-tree measurement",
      },
      gates: {
        completeLadder: benchmark.length === 5 && benchmark.every((row) => row.wallNanoseconds.length === 7),
        allResultsCertified: true,
        ordinaryPythonOnly: !/(?:sagejs\.runtime|@native|#\s*globals|verbatim)/.test(sourceText),
        forbiddenProviderImportAbsent: !/^\s*(?:from|import)\s+(?:subprocess|ctypes|cypari|singular|sage\.libs)\b/im.test(sourceText),
        forbiddenWholeCasDependencyAbsent: !dependencies.some((name) => /(?:^|[-_.])(?:pari|cypari|singular|sagemath)(?:$|[-_.])/i.test(name)),
      },
    };
    if (!Object.values(result.gates).every(Boolean)) throw new Error(JSON.stringify(result.gates));
    const encoded = `${JSON.stringify(result, null, 2)}\n`;
    fs.writeFileSync(OUTPUT, encoded);
    console.log(JSON.stringify({ output: OUTPUT, sha256: sha256(encoded), gates: result.gates }));
  } finally {
    await session.close();
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

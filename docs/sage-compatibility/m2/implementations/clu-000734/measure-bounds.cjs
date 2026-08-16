#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { resolve } = require("node:path");
const os = require("node:os");

const root = resolve(__dirname, "../../../../..");
const result = spawnSync(process.execPath, [resolve(root, "bin", "sagejs"), "--python"], {
  cwd: root,
  encoding: "utf8",
  input: [
    "import time",
    'R = PowerSeriesRing(QQ, "t", default_prec=20)',
    "t = R.gen()",
    "finite = 1 + t + O(t**8)",
    "before = str(finite)",
    "mutation_failures = 0",
    "start = time.perf_counter()",
    "for trial in range(100):",
    "    try:",
    "        finite._unsafe_mutate(2, 1)",
    "    except AttributeError:",
    "        mutation_failures += 1",
    "mutation_ms = 1000 * (time.perf_counter() - start)",
    "assert mutation_failures == 100 and str(finite) == before",
    "symbolic_order_failures = 0",
    "start = time.perf_counter()",
    "for trial in range(100):",
    "    try:",
    "        finite._symbolic_(SR)",
    "    except NotImplementedError:",
    "        symbolic_order_failures += 1",
    "symbolic_order_ms = 1000 * (time.perf_counter() - start)",
    "assert symbolic_order_failures == 100",
    "exact = R([1, 2, 3, 4, 5])",
    "start = time.perf_counter()",
    "for trial in range(100):",
    "    converted = exact._symbolic_(SR)",
    "symbolic_exact_ms = 1000 * (time.perf_counter() - start)",
    "assert converted == SR(exact.polynomial())",
    "print([mutation_failures, round(mutation_ms, 3), symbolic_order_failures, round(symbolic_order_ms, 3), round(symbolic_exact_ms, 3)])",
  ].join("\n") + "\n",
  timeout: 120_000,
});
if (result.error) throw result.error;
assert.equal(result.status, 0, result.stderr || result.stdout);
assert.equal(result.stderr.trim(), "", result.stderr || result.stdout);
const measurements = JSON.parse(result.stdout.trim().split("\n").at(-1));
console.log(
  JSON.stringify({
    schemaVersion: 1,
    policy: {
      trials: 100,
      mutationExpected: "AttributeError with unchanged immutable value",
      symbolicFiniteExpected: "NotImplementedError preserving the Order gap",
      symbolicExactExpected: "semantic equality with SR(polynomial)",
    },
    runtime: {
      node: process.version,
      platform: process.platform,
      architecture: process.arch,
      cpu: os.cpus()[0]?.model ?? "unknown",
    },
    measurements: {
      mutationFailures: measurements[0],
      mutationMilliseconds: measurements[1],
      symbolicOrderFailures: measurements[2],
      symbolicOrderMilliseconds: measurements[3],
      symbolicExactMilliseconds: measurements[4],
    },
  }),
);

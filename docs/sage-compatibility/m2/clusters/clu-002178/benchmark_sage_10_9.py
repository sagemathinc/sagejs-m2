#!/usr/bin/env python3
"""Measure bounded deterministic Riemann-map workloads on Sage 10.9."""

from __future__ import annotations

import hashlib
import json
import platform
import resource
import statistics
import sys
import time
from cmath import exp

import sage.all
from sage.calculus.riemann import Riemann_Map

SIZES = (8, 16, 32, 64)
REPETITIONS = 5


def main() -> None:
    f = lambda value: exp(1j * value)
    fp = lambda value: 1j * exp(1j * value)
    rows = []
    for size in SIZES:
        samples = []
        errors = []
        for _ in range(REPETITIONS):
            before = time.perf_counter_ns()
            mapping = Riemann_Map([f], [fp], 0, N=size)
            mapped = complex(mapping.riemann_map(.25 + .1j))
            samples.append(time.perf_counter_ns() - before)
            errors.append(abs(mapped - (.25 + .1j)))
        rows.append({"collocationPoints": size, "repetitions": REPETITIONS,
                     "samplesNanoseconds": samples, "minimumNanoseconds": min(samples),
                     "medianNanoseconds": int(statistics.median(samples)),
                     "maximumNanoseconds": max(samples), "maximumIdentityError": max(errors),
                     "invariantPassed": max(errors) < .02})
    out = {"schemaVersion": 1, "authority": {"release": "Sage 10.9",
            "python": platform.python_version(), "host": platform.node(), "machine": platform.machine()},
           "benchmarkScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
           "policy": {"sizes": list(SIZES), "repetitions": REPETITIONS,
                      "workload": "unit-circle construction and one interior evaluation"},
           "rows": rows, "processMaximumRssKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()

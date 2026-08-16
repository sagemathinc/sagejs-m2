#!/usr/bin/env python3
"""Benchmark a bounded Sage 10.9 transitive/permutation-group ladder."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import resource
import statistics
import sys
import time

from sage.all import SymmetricGroup, TransitiveGroups

DEGREES = (4, 8, 10, 12)
REPETITIONS = 7


def stats(samples):
    ordered = sorted(samples)
    median = int(statistics.median(samples))
    return {
        "samplesNanoseconds": samples,
        "minimumNanoseconds": min(samples),
        "medianNanoseconds": median,
        "maximumNanoseconds": max(samples),
        "medianAbsoluteDeviationNanoseconds": int(statistics.median(abs(x - median) for x in samples)),
        "p90Nanoseconds": ordered[(len(ordered) - 1) * 9 // 10],
    }


def main() -> None:
    rows = []
    for degree in DEGREES:
        count_samples = []
        order_samples = []
        expected_count = None
        expected_order = None
        for _ in range(REPETITIONS):
            groups = TransitiveGroups(degree)
            before = time.perf_counter_ns()
            count = int(groups.cardinality())
            count_samples.append(time.perf_counter_ns() - before)
            before = time.perf_counter_ns()
            order = int(SymmetricGroup(degree).order())
            order_samples.append(time.perf_counter_ns() - before)
            expected_count = count
            expected_order = order
        rows.append(
            {
                "degree": degree,
                "transitiveGroupCount": expected_count,
                "symmetricGroupOrder": expected_order,
                "countTiming": stats(count_samples),
                "orderTiming": stats(order_samples),
                "invariantsPassed": expected_count > 0 and expected_order == math.factorial(degree),
            }
        )
    out = {
        "schemaVersion": 1,
        "authority": {"release": "Sage 10.9", "python": platform.python_version()},
        "benchmarkScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
        "host": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
        },
        "policy": {
            "degrees": list(DEGREES),
            "repetitions": REPETITIONS,
            "boundaries": ["first per-degree parent/provider access followed by six cache-hit cardinality calls", "first per-degree SymmetricGroup/order access followed by six cache-hit calls"],
            "coldWarmPolicy": "sample zero is the first access for that degree in this process; samples one through six measure the documented cached path",
            "timeoutSecondsPerProcess": 120,
            "memoryLimitGiB": 16,
            "extrapolation": "none beyond degree 12",
        },
        "peakResidentSetKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "rows": rows,
    }
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()

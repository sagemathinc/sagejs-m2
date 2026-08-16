#!/usr/bin/env python3
"""Representative warm benchmarks for the pinned Sage Puiseux surface."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import statistics
import time

from sage.all import QQ, PuiseuxSeriesRing


def benchmark(callable_, samples: int) -> dict:
    durations = []
    output = None
    callable_()  # warmup
    for _sample in range(samples):
        start = time.perf_counter_ns()
        candidate = callable_()
        durations.append(time.perf_counter_ns() - start)
        if output is None:
            output = candidate
        elif output != candidate:
            raise RuntimeError("benchmark output changed between samples")
    return {
        "samples": samples,
        "wallNanoseconds": durations,
        "medianWallNanoseconds": int(statistics.median(durations)),
        "outputSha256": hashlib.sha256(output.encode()).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument("--parent-iterations", type=int, default=20000)
    parser.add_argument("--arithmetic-iterations", type=int, default=1000)
    args = parser.parse_args()
    ring = PuiseuxSeriesRing(QQ, "y")
    y = ring.gen()

    def parent_surface() -> str:
        for _index in range(args.parent_iterations):
            ring.gen()
            ring.gens()
            ring.ngens()
            ring.default_prec()
            ring.is_sparse()
            ring.is_dense()
            ring.is_field()
            ring.laurent_series_ring()
        return repr(ring) + "|" + repr(ring.gen())

    def rational_arithmetic() -> str:
        answer = ring(0)
        for _index in range(args.arithmetic_iterations):
            answer = y ** (QQ(1) / 2) + y ** (QQ(1) / 3)
            answer *= y ** (-QQ(1) / 5) + y ** (QQ(2) / 7)
            answer = answer.add_bigoh(QQ(3) / 2)
        return repr(answer)

    def denominator_ladder() -> str:
        answer = ring(0)
        for denominator in [2, 3, 5, 7, 11]:
            answer += y ** (QQ(1) / denominator)
        return repr(answer) + "|" + str(answer.ramification_index())

    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-puiseux-benchmark",
        "clusterId": "clu-004868",
        "host": {
            "node": platform.node(),
            "platform": platform.platform(),
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
        "policy": {
            "warmupRuns": 1,
            "measuredRuns": args.samples,
            "parentIterations": args.parent_iterations,
            "arithmeticIterations": args.arithmetic_iterations,
            "denominators": [2, 3, 5, 7, 11],
        },
        "results": {
            "parentSurface": benchmark(parent_surface, args.samples),
            "rationalArithmetic": benchmark(rational_arithmetic, args.samples),
            "denominatorLadder": benchmark(denominator_ladder, args.samples),
        },
    }
    receipt["host"]["maxRssKilobytes"] = resource.getrusage(
        resource.RUSAGE_SELF
    ).ru_maxrss
    print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

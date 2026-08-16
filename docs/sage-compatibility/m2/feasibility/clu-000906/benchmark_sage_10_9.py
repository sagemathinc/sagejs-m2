#!/usr/bin/env python3
"""Benchmark bounded linear-code operations on Sage 10.9."""

from __future__ import annotations

import json
import resource
import statistics
import sys
import time
from pathlib import Path

from sage.all import GF, codes


def measure(callable_, repetitions: int) -> dict[str, object]:
    samples, result = [], None
    for _ in range(repetitions):
        start = time.perf_counter_ns(); result = callable_(); samples.append(time.perf_counter_ns() - start)
    return {"samplesNanoseconds": samples, "medianNanoseconds": int(statistics.median(samples)), "result": repr(result)}


def main() -> int:
    output = Path(sys.argv[1]); rows = []
    for redundancy in (2, 3, 4, 5):
        code = codes.HammingCode(GF(2), redundancy)
        size = int(code.length())
        rows.append({"family": "weight-distribution", "size": size, **measure(code.weight_distribution, 3)})
        rows.append({"family": "minimum-distance", "size": size, **measure(code.minimum_distance, 3)})
        rows.append({"family": "puncture", "size": size, **measure(lambda c=code: int(c.punctured({0}).length()), 3)})
        rows.append({"family": "automorphism", "size": size, **measure(lambda c=code: int(c.permutation_automorphism_group().order()), 1)})
    payload = {"schemaVersion": 1, "artifactKind": "sagejs-m2-sage-10.9-benchmark", "clusterId": "clu-000906", "target": {"version": "10.9", "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"}, "ladders": rows, "peakRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "policy": {"timeoutSeconds": 120, "maximumLength": 31, "deterministic": True}}
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n"); return 0


if __name__ == "__main__": raise SystemExit(main())

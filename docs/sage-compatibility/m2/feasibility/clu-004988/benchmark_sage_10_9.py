#!/usr/bin/env python3
"""Benchmark deterministic bounded lazy-species ladders on Sage 10.9."""

from __future__ import annotations

import json
import resource
import statistics
import sys
import time
from pathlib import Path

from sage.all import QQ
from sage.rings.lazy_species import LazyCombinatorialSpecies


def measure(callable_, repetitions: int) -> dict[str, object]:
    samples = []
    digest = None
    for _ in range(repetitions):
        start = time.perf_counter_ns()
        value = callable_()
        samples.append(time.perf_counter_ns() - start)
        digest = repr(value)
    return {"samplesNanoseconds": samples, "medianNanoseconds": int(statistics.median(samples)), "result": digest}


def main() -> int:
    output = Path(sys.argv[1])
    ring = LazyCombinatorialSpecies(QQ, "X")
    x = ring._first_ngens(1)[0]
    sets = ring.Sets()
    ladders = []
    for degree in (4, 8, 12, 16):
        ladders.append({"family": "set-series", "size": degree, **measure(lambda d=degree: sets.generating_series()[:d], 5)})
    for degree in (4, 6, 8, 10):
        ladders.append({"family": "reversion", "size": degree, **measure(lambda d=degree: (x + x * x).revert()[:d], 3)})
    for size in (3, 4, 5, 6):
        ladders.append({"family": "cycle-structures", "size": size, **measure(lambda n=size: len(list(ring.Cycles().structures(range(n)))), 3)})
    for size in (2, 3, 4, 5):
        ladders.append({"family": "graph-isotypes", "size": size, **measure(lambda n=size: len(list(ring.Graphs().isotypes(n))), 3 if size < 5 else 1)})
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-benchmark",
        "clusterId": "clu-004988",
        "target": {"version": "10.9", "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},
        "ladders": ladders,
        "peakRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "policy": {"timeoutSeconds": 120, "maximumDegree": 16, "maximumStructureSize": 6, "deterministic": True},
    }
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Bounded initialized-process Sage 10.9 benchmark for clu-000409."""

from __future__ import annotations

import hashlib
import json
import platform
import resource
import statistics
import sys
import time
from pathlib import Path

from sage.all import Qp, QQ

HERE = Path.cwd()
SCRIPT = HERE / "benchmark_sage_10_9.py"
rows = []
for prime in (3, 5, 7):
    for precision in (20, 50, 100, 200):
        parent = Qp(prime, precision)
        value = parent(QQ(prime**4 * 17) / 11)
        timings = []
        invariants = []
        for _sample in range(5):
            start = time.perf_counter_ns()
            valuation = value.valuation()
            reconstructed = parent(QQ(3) / 7).rational_reconstruction()
            root = parent(4).square_root()
            timings.append(time.perf_counter_ns() - start)
            invariants.append(valuation == 4 and reconstructed == QQ(3) / 7 and root**2 == parent(4))
        rows.append(
            {
                "prime": prime,
                "precision": precision,
                "samplesNanoseconds": timings,
                "medianNanoseconds": int(statistics.median(timings)),
                "maxNanoseconds": max(timings),
                "invariantsPassed": all(invariants),
            }
        )
artifact = {
    "schemaVersion": 1,
    "sageVersion": "10.9",
    "benchmarkScriptSha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
    "policy": {
        "primes": [3, 5, 7],
        "precisions": [20, 50, 100, 200],
        "repetitions": 5,
        "workload": "valuation, rational reconstruction, and square root on already-constructed parents",
        "coldWarm": "sample zero is the first selected method sequence for each already-constructed parent; samples one through four reuse method/runtime state",
        "noExtrapolation": "No claim beyond precision 200 or these primes/input families.",
    },
    "rows": rows,
    "peakResidentSetKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    "platform": platform.platform(),
}
Path(sys.argv[1]).write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")

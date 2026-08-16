#!/usr/bin/env python3
"""Measure bounded Sage 10.9 Lee-Brickell decoding ladders."""

from __future__ import annotations

import json
import hashlib
import platform
import statistics
import sys
import time

from sage.all import GF, LinearCode, random_matrix, set_random_seed, vector
from sage.coding.information_set_decoder import LeeBrickellISDAlgorithm

SIZES = ((16, 8), (32, 16), (64, 32))
REPETITIONS = 7


def percentile(samples: list[int], numerator: int, denominator: int) -> int:
    return sorted(samples)[(len(samples) - 1) * numerator // denominator]


def main() -> None:
    rows = []
    for n, k in SIZES:
        set_random_seed(2001000 + n)
        code = LinearCode(
            random_matrix(GF(2), k, n, algorithm="echelonizable", rank=k)
        )
        generator = code.generator_matrix()
        message = vector(GF(2), [(i * 5 + 1) % 2 for i in range(k)])
        expected = message * generator
        received = vector(GF(2), expected)
        received[n - 1] += 1
        samples = []
        for repetition in range(REPETITIONS):
            set_random_seed(200100000 + n * 100 + repetition)
            algorithm = LeeBrickellISDAlgorithm(code, (0, 1), search_size=1)
            before = time.perf_counter_ns()
            decoded = algorithm.decode(received)
            samples.append(time.perf_counter_ns() - before)
            if decoded not in code or (received - decoded).hamming_weight() > 1:
                raise RuntimeError("decoder invariant failed")
        rows.append(
            {
                "length": n,
                "dimension": k,
                "repetitions": REPETITIONS,
                "samplesNanoseconds": samples,
                "minimumNanoseconds": min(samples),
                "medianNanoseconds": int(statistics.median(samples)),
                "p90Nanoseconds": percentile(samples, 9, 10),
                "maximumNanoseconds": max(samples),
                "invariantsPassed": True,
            }
        )
    json.dump(
        {
            "schemaVersion": 1,
            "authority": {"release": "Sage 10.9", "python": platform.python_version()},
            "benchmarkScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "policy": {
                "sizes": [list(size) for size in SIZES],
                "repetitions": REPETITIONS,
                "fieldOrder": 2,
                "errors": 1,
                "searchSize": 1,
                "seededPerRepetition": True,
            },
            "rows": rows,
        },
        sys.stdout,
        indent=2,
        sort_keys=True,
    )
    print()


if __name__ == "__main__":
    main()

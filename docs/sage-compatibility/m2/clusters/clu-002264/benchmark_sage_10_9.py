#!/usr/bin/env python3
"""Measured size ladder for indexed free-group operations in Sage 10.9."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import statistics
import time
from pathlib import Path
from typing import Any, Callable

import sage.all  # noqa: F401
from sage.categories.groups import Groups


SIZES = (100, 1_000, 10_000, 100_000)
WARMUPS = 2
REPETITIONS = 7


def hash_value(value: Any) -> str:
    return hashlib.sha256(repr(value).encode()).hexdigest()


def measure(call: Callable[[], Any]) -> tuple[list[int], Any]:
    for _ in range(WARMUPS):
        call()
    samples = []
    result = None
    for _ in range(REPETITIONS):
        started = time.perf_counter_ns()
        result = call()
        samples.append(time.perf_counter_ns() - started)
    return samples, result


def capture() -> dict[str, Any]:
    free = Groups().free(index_set=(0, 1, 2), prefix="F")
    abelian = Groups().Commutative().free(index_set=(0, 1, 2), prefix="A")
    a, b, c = free.gens()
    x, y, z = abelian.gens()
    rows = []
    for size in SIZES:
        free_word = a**size * b**size * b**-size * c**-size
        abelian_word = x**size * y**-size * z**size
        workloads: list[tuple[str, Callable[[], Any], Callable[[Any], bool]]] = [
            (
                "free-boundary-reduction",
                lambda word=free_word: word * (c**size * a**-size),
                lambda result: result == free.one(),
            ),
            (
                "free-word-expansion",
                lambda word=free_word: word.to_word_list(),
                lambda result: len(result) == 2 * size,
            ),
            (
                "abelian-power-and-inverse",
                lambda word=abelian_word: word**3 * word**-3,
                lambda result: result == abelian.one(),
            ),
        ]
        for name, workload, invariant in workloads:
            samples, result = measure(workload)
            if not invariant(result):
                raise AssertionError(f"failed invariant: {name} size={size}")
            median = int(statistics.median(samples))
            deviations = [abs(value - median) for value in samples]
            rows.append(
                {
                    "workload": name,
                    "size": size,
                    "samplesNanoseconds": samples,
                    "medianNanoseconds": median,
                    "madNanoseconds": int(statistics.median(deviations)),
                    "resultSha256": hash_value(result),
                    "invariantPassed": True,
                }
            )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-benchmark-receipt",
        "clusterId": "clu-002264",
        "target": {"sageVersion": "10.9", "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},
        "policy": {
            "sizes": list(SIZES),
            "warmups": WARMUPS,
            "repetitions": REPETITIONS,
            "timing": "perf_counter_ns around operation only after exact invariant setup",
            "claim": "feasibility resource ladder; no Sage.js performance claim",
        },
        "host": {
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "rows": rows,
        "resources": {
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("benchmark-sage-10.9.json"))
    args = parser.parse_args()
    args.output.write_text(json.dumps(capture(), indent=2, sort_keys=True) + "\n")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

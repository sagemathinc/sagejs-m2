#!/usr/bin/env python3
"""Measure an invariant-first Sage 10.9 coalgebra-category ladder."""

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
from sage.categories.coalgebras import Coalgebras
from sage.rings.rational_field import QQ


SIZES = (100, 1_000, 10_000, 100_000)
WARMUPS = 2
REPETITIONS = 7


def measured(call: Callable[[], Any]) -> tuple[list[int], Any]:
    for _ in range(WARMUPS):
        call()
    result = None
    samples = []
    for _ in range(REPETITIONS):
        started = time.perf_counter_ns()
        result = call()
        samples.append(time.perf_counter_ns() - started)
    return samples, result


def digest(value: Any) -> str:
    return hashlib.sha256(repr(value).encode()).hexdigest()


def capture() -> dict[str, Any]:
    category = Coalgebras(QQ)
    rows = []
    for size in SIZES:
        workloads: list[tuple[str, Callable[[], Any], Callable[[Any], bool]]] = [
            (
                "canonical-root-construction",
                lambda n=size: [Coalgebras(QQ) for _ in range(n)],
                lambda result: len(result) == size and all(value is category for value in result),
            ),
            (
                "cached-axiom-refinement",
                lambda n=size: [category.Cocommutative() for _ in range(n)],
                lambda result: len(result) == size
                and all(value is result[0] for value in result),
            ),
            (
                "super-category-resolution",
                lambda n=size: [category.super_categories() for _ in range(n)],
                lambda result: len(result) == size
                and all(len(value) == 1 and value[0].base_ring() is QQ for value in result),
            ),
        ]
        for workload, call, invariant in workloads:
            samples, result = measured(call)
            if not invariant(result):
                raise AssertionError(f"failed invariant {workload} size={size}")
            median = int(statistics.median(samples))
            rows.append(
                {
                    "workload": workload,
                    "size": size,
                    "samplesNanoseconds": samples,
                    "medianNanoseconds": median,
                    "madNanoseconds": int(
                        statistics.median(abs(value - median) for value in samples)
                    ),
                    "resultSha256": digest(result),
                    "invariantPassed": True,
                }
            )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-benchmark-receipt",
        "clusterId": "clu-001160",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        },
        "policy": {
            "sizes": list(SIZES),
            "warmups": WARMUPS,
            "repetitions": REPETITIONS,
            "timing": "perf_counter_ns around operation batch after invariant setup",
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

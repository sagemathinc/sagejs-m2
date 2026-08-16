#!/usr/bin/env python3
"""Benchmark the matching Arrow construction ladder in the Sage 10.9 oracle."""

from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import time
from pathlib import Path


def cpu_model() -> str:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    import sage.all  # noqa: F401 - initialize the canonical Sage session
    import sage.version
    from sage.plot.arrow import arrow

    if sage.version.version != "10.9":
        raise RuntimeError(f"expected Sage 10.9, found {sage.version.version}")

    def arrow_batch(size: int):
        return [arrow((i, i + 1), (i + 2, i + 3), width=2) for i in range(size)]

    sizes = [1, 10, 100, 1000]
    repetitions = 7
    if len(arrow_batch(10)) != 10:
        raise RuntimeError("Sage Arrow benchmark warmup failed")
    measurements = []
    for size in sizes:
        samples = []
        for _ in range(repetitions):
            started = time.perf_counter_ns()
            result = len(arrow_batch(size))
            elapsed = time.perf_counter_ns() - started
            if result != size:
                raise RuntimeError(f"unexpected Sage Arrow result at size {size}")
            samples.append(elapsed)
        measurements.append(
            {
                "size": size,
                "repetitions": repetitions,
                "nanoseconds": samples,
                "minimumNanoseconds": min(samples),
                "medianNanoseconds": statistics.median(samples),
                "maximumNanoseconds": max(samples),
            }
        )
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-arrow-benchmark",
        "clusterId": "clu-000876",
        "runtime": "sage-10.9-oracle",
        "host": {
            "platform": platform.system().lower(),
            "architecture": platform.machine(),
            "python": platform.python_version(),
            "cpuModel": cpu_model(),
            "logicalCpus": os.cpu_count(),
        },
        "policy": {
            "sizes": sizes,
            "repetitions": repetitions,
            "warmup": "one size-10 call after defining the function",
            "timingBoundary": "in-process construction and len, excluding import",
            "statistic": "minimum/median/maximum wall nanoseconds",
        },
        "measurements": measurements,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_name(f".{args.output.name}.tmp")
    temporary.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    temporary.replace(args.output)
    print(f"Sage 10.9 Arrow benchmark written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

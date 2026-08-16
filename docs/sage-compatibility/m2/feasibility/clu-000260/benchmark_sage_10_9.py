#!/usr/bin/env python3
"""Measure representative Sage 10.9 Expression workload ladders."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import resource
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

from sage.all import gamma, sin, var
from sage.version import version as sage_version


x, y = var("x y")


def elementary(size: int) -> Any:
    return sum((x + k).arcsin() + (x + k).log() + (x + k).tanh() for k in range(1, size + 1))


def rational(size: int) -> Any:
    return sum(1 / (x + k) for k in range(1, size + 1)).rational_simplify()


def normal_forms(size: int) -> Any:
    return sum(gamma(x + k + 1) / gamma(x + k) for k in range(size)).gamma_normalize()


def polynomial_bridge(size: int) -> Any:
    return (x**size + y).resultant(x + y, x)


def numerical(size: int) -> Any:
    return sin(size * x).nintegrate(x, 0, 1)


WORKLOADS: list[tuple[str, list[int], Callable[[int], Any]]] = [
    ("elementary-construction", [4, 16, 64, 128], elementary),
    ("rational-normalization", [2, 4, 8, 12], rational),
    ("gamma-normalization", [2, 8, 24, 48], normal_forms),
    ("polynomial-resultant", [2, 8, 16, 32], polynomial_bridge),
    ("numerical-integration", [1, 16, 64, 256], numerical),
]


def canonical(value: Any) -> dict[str, Any]:
    text = repr(value)
    kind = type(value)
    return {
        "type": f"{kind.__module__}.{kind.__qualname__}",
        "repr": text,
        "reprSha256": hashlib.sha256(text.encode()).hexdigest(),
        "reprBytes": len(text.encode()),
    }


def measure(name: str, sizes: list[int], make: Callable[[int], Any]) -> list[dict[str, Any]]:
    rows = []
    for size in sizes:
        samples = []
        observed = None
        for iteration in range(6):
            wall0 = time.perf_counter_ns()
            cpu0 = time.process_time_ns()
            value = make(size)
            wall = time.perf_counter_ns() - wall0
            cpu = time.process_time_ns() - cpu0
            current = canonical(value)
            if observed is not None and current != observed:
                raise RuntimeError((name, size, "nondeterministic result"))
            observed = current
            if iteration:
                samples.append({"wallNanoseconds": wall, "cpuNanoseconds": cpu})
        walls = [sample["wallNanoseconds"] for sample in samples]
        cpus = [sample["cpuNanoseconds"] for sample in samples]
        wall_median = statistics.median(walls)
        rows.append(
            {
                "workload": name,
                "inputSize": size,
                "samples": samples,
                "medianWallNanoseconds": int(wall_median),
                "medianCpuNanoseconds": int(statistics.median(cpus)),
                "madWallNanoseconds": int(statistics.median(abs(item - wall_median) for item in walls)),
                "result": observed,
                "determinismInvariantPassed": True,
            }
        )
    return rows


def main() -> int:
    rows = []
    for name, sizes, make in WORKLOADS:
        rows += measure(name, sizes, make)
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-benchmark-receipt",
        "clusterId": "clu-000260",
        "target": {
            "sageVersion": sage_version,
            "pythonVersion": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "logicalCpuCount": os.cpu_count(),
        },
        "policy": {
            "warmups": 1,
            "repetitions": 5,
            "timing": "perf_counter_ns and process_time_ns around one serial operation; runtime startup excluded",
            "outputCheck": "exact Python type and repr digest stable across all repetitions",
            "claim": "bounded-feasibility resource baseline only; no Sage.js performance claim",
        },
        "rows": rows,
        "resources": {"maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
    }
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("benchmark-sage-10.9.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

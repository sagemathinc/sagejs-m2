#!/usr/bin/env python3
"""Small end-to-end Sage 10.9 calibration benchmark for clu-003110."""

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

from sage import all as sage


def digest(value: Any) -> str:
    return hashlib.sha256(repr(value).encode()).hexdigest()


def transpose() -> Any:
    entries = [((index * 17 + 3) % 101) - 50 for index in range(64 * 96)]
    return sage.matrix(sage.ZZ, 64, 96, entries).transpose().list()


def charpoly() -> Any:
    entries = [((index * 37 + 11) % 101) - 50 for index in range(16 * 16)]
    return sage.matrix(sage.ZZ, 16, 16, entries).charpoly(algorithm="flint").list()


def smith() -> Any:
    entries = [((index * 29 + 7) % 43) - 21 for index in range(10 * 12)]
    matrix = sage.matrix(sage.ZZ, 10, 12, entries)
    diagonal, left, right = matrix.smith_form()
    return {
        "diagonal": [int(value) for value in diagonal.diagonal()],
        "certificate": left * matrix * right == diagonal,
    }


def inverse_unit() -> Any:
    entries = [
        1 if row == column or column == row + 1 else 0
        for row in range(16)
        for column in range(16)
    ]
    inverse = sage.matrix(sage.ZZ, 16, 16, entries).inverse_of_unit()
    return {"entries": [int(value) for value in inverse.list()], "parent": repr(inverse.base_ring())}


CASES: dict[str, Callable[[], Any]] = {
    "transpose-64x96": transpose,
    "charpoly-16x16": charpoly,
    "smith-10x12": smith,
    "inverse-unit-16x16": inverse_unit,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for case_id, function in CASES.items():
        function()
        samples = []
        output = None
        for _ in range(7):
            started = time.perf_counter_ns()
            output = function()
            samples.append(time.perf_counter_ns() - started)
        rows.append(
            {
                "caseId": case_id,
                "warmupRuns": 1,
                "measuredRuns": 7,
                "wallNanoseconds": samples,
                "medianWallNanoseconds": int(statistics.median(samples)),
                "outputSha256": digest(output),
            }
        )
    usage = resource.getrusage(resource.RUSAGE_SELF)
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-clu-003110-sage-benchmark",
        "clusterId": "clu-003110",
        "target": {"sageVersion": "10.9", "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},
        "host": {
            "hostname": platform.node(),
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
        },
        "policy": {
            "scope": "end-to-end construction plus one public operation",
            "performanceClaim": "calibration-only; no Sage.js speed ratio is inferred",
        },
        "results": rows,
        "maxRssKilobytes": usage.ru_maxrss,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

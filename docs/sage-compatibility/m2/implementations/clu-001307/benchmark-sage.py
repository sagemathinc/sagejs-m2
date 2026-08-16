#!/usr/bin/env python3
"""Benchmark the exact Sage 10.9 plot-misc grid path in-process."""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from pathlib import Path

from sage.all import sin, var
from sage.plot.misc import setup_for_eval_on_grid


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    x = var("x")
    results = []
    for samples in (10, 100, 1000, 10000):
        timings = []
        checksum = 0.0
        for _repeat in range(7):
            started = time.perf_counter_ns()
            function, ranges = setup_for_eval_on_grid(
                sin(x) + x**2,
                [(x, -1, 1)],
                plot_points=samples,
            )
            xmin, _xmax, step = ranges[0]
            checksum = sum(function(xmin + index * step) for index in range(samples))
            timings.append(time.perf_counter_ns() - started)
        results.append(
            {
                "samples": samples,
                "nanoseconds": timings,
                "medianNanoseconds": int(statistics.median(timings)),
                "checksum": checksum,
            }
        )
    document = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-benchmark",
        "clusterId": "clu-001307",
        "implementation": "Sage 10.9 direct in-process",
        "timingBoundary": "setup_for_eval_on_grid plus all numeric calls",
        "python": platform.python_version(),
        "results": results,
    }
    args.output.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()

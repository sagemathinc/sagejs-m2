#!/usr/bin/env python3
"""Measure deterministic Sage 10.9 graph-generator size ladders."""

from __future__ import annotations

import hashlib
import json
import platform
import resource
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

import sage.all
from sage.graphs.generators.chessboard import ChessboardGraphGenerator
from sage.graphs.generators.classical_geometries import AhrensSzekeresGeneralizedQuadrangleGraph
from sage.graphs.generators.families import AztecDiamondGraph, BubbleSortGraph
from sage.graphs.generators.trees import BalancedTree


def measure(name: str, sizes: list[Any], make: Callable[[Any], Any]) -> list[dict[str, Any]]:
    rows = []
    for size in sizes:
        samples = []
        observed = None
        for iteration in range(6):
            started = time.perf_counter_ns()
            value = make(size)
            elapsed = time.perf_counter_ns() - started
            graph = value[0] if isinstance(value, tuple) else value
            current = {
                "order": int(graph.order()),
                "size": int(graph.size()),
                "degreeSum": sum(int(degree) for degree in graph.degree()),
            }
            if current["degreeSum"] != 2 * current["size"]:
                raise RuntimeError((name, size, current))
            if observed is not None and current != observed:
                raise RuntimeError((name, size, "nondeterministic result"))
            observed = current
            if iteration:
                samples.append(elapsed)
        rows.append(
            {
                "workload": name,
                "input": size,
                "samplesNanoseconds": samples,
                "medianNanoseconds": int(statistics.median(samples)),
                "madNanoseconds": int(statistics.median(abs(item - statistics.median(samples)) for item in samples)),
                "result": observed,
                "resultSha256": hashlib.sha256(json.dumps(observed, sort_keys=True).encode()).hexdigest(),
                "invariantPassed": True,
            }
        )
    return rows


def main() -> int:
    rows = []
    rows += measure("aztec-diamond", [4, 8, 16, 32], AztecDiamondGraph)
    rows += measure("balanced-binary-tree", [5, 8, 10, 12], lambda height: BalancedTree(2, height))
    rows += measure("chessboard-all-moves", [4, 8, 12, 16], lambda side: ChessboardGraphGenerator([side, side]))
    rows += measure("bubble-sort", [3, 4, 5, 6], BubbleSortGraph)
    rows += measure("ahrens-szekeres", [3, 5, 7, 9], AhrensSzekeresGeneralizedQuadrangleGraph)
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-benchmark-receipt",
        "clusterId": "clu-005817",
        "target": {"sageVersion": sage.all.version(), "python": platform.python_version()},
        "policy": {
            "warmups": 1,
            "repetitions": 5,
            "timing": "perf_counter_ns around construction; order/size/handshake checked before acceptance",
            "claim": "bounded feasibility and resource planning; no Sage.js performance claim",
        },
        "rows": rows,
        "resources": {"maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
    }
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("benchmark-sage-10.9.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

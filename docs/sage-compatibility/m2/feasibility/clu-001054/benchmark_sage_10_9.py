#!/usr/bin/env python3
"""Measure deterministic Sage 10.9 ribbon-graph size ladders."""

from __future__ import annotations

import json
import platform
import resource
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

import sage.all
from sage.geometry.ribbon_graph import bipartite_ribbon_graph, make_ribbon


def facts(graph: Any) -> dict[str, int]:
    return {
        "darts": sum(len(cycle) for cycle in graph.rho().cycle_tuples()),
        "edges": len(graph.rho().cycle_tuples()),
        "mu": int(graph.mu()),
        "genus": int(graph.genus()),
        "boundaries": int(graph.number_boundaries()),
    }


def measure(name: str, sizes: list[int], operation: Callable[[int], Any]) -> list[dict[str, Any]]:
    output = []
    for size in sizes:
        samples = []
        expected = None
        for iteration in range(8):
            started = time.perf_counter_ns()
            graph = operation(size)
            elapsed = time.perf_counter_ns() - started
            current = facts(graph)
            if expected is not None and current != expected:
                raise RuntimeError((name, size, "nondeterministic"))
            if current["mu"] != 2 * current["genus"] + current["boundaries"] - 1:
                raise RuntimeError((name, size, current))
            expected = current
            if iteration:
                samples.append(elapsed)
        median = statistics.median(samples)
        output.append({"workload": name, "input": size, "samplesNanoseconds": samples, "medianNanoseconds": int(median), "madNanoseconds": int(statistics.median(abs(value - median) for value in samples)), "result": expected, "invariantPassed": True})
    return output


def main() -> int:
    rows = []
    rows += measure("make-ribbon-genus", [1, 10, 50, 100], lambda size: make_ribbon(size, 4))
    rows += measure("bipartite-square", [2, 5, 10, 20], lambda size: bipartite_ribbon_graph(sage.all.Integer(size), sage.all.Integer(size + 1)))
    rows += measure("reduction", [1, 10, 30, 60], lambda size: make_ribbon(size, 5).reduced())
    rows += measure("genericization", [1, 5, 10, 20], lambda size: make_ribbon(size, 4).make_generic())
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-benchmark-receipt",
        "clusterId": "clu-001054",
        "target": {"sageVersion": sage.all.version(), "python": platform.python_version()},
        "policy": {"warmups": 1, "repetitions": 7, "timing": "perf_counter_ns around construction/transformation with topology invariant checked", "claim": "feasibility resource ladder; no Sage.js performance claim"},
        "rows": rows,
        "resources": {"maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
    }
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("benchmark-sage-10.9.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Capture deterministic bounded Sage 10.9 abvar resource ladders."""

from __future__ import annotations

import hashlib
import json
import resource
import sys
import time
from pathlib import Path

from sage.all import J0


def measure(family: str, level: int, action) -> dict[str, object]:
    wall_start = time.perf_counter_ns()
    cpu_start = time.process_time_ns()
    value = action()
    cpu = time.process_time_ns() - cpu_start
    wall = time.perf_counter_ns() - wall_start
    text = repr(value)
    return {
        "family": family,
        "level": level,
        "wallNanoseconds": wall,
        "cpuNanoseconds": cpu,
        "peakRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "resultType": type(value).__name__,
        "resultSha256": hashlib.sha256(text.encode()).hexdigest(),
        "resultPreview": text[:240],
    }


def main() -> int:
    output = Path(sys.argv[1])
    ladders = []
    for level in (11, 14, 15, 20):
        variety = J0(level)
        actions = {
            "cuspidal-lattice": lambda v=variety: v.cuspidal_subgroup().lattice(),
            "rational-cusp-lattice": lambda v=variety: (
                v.rational_cusp_subgroup().lattice()
            ),
            "rational-cuspidal-lattice": lambda v=variety: (
                v.rational_cuspidal_subgroup().lattice()
            ),
            "ambient-cuspidal-subgroup": lambda v=variety: (
                v._ambient_cuspidal_subgroup()
            ),
        }
        for family, action in actions.items():
            ladders.append(measure(family, level, action))
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-bounded-resource-ladders",
        "clusterId": "clu-000050",
        "target": {
            "version": "10.9",
            "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        },
        "policy": {
            "levels": [11, 14, 15, 20],
            "families": [
                "ambient-cuspidal-subgroup",
                "cuspidal-lattice",
                "rational-cusp-lattice",
                "rational-cuspidal-lattice",
            ],
            "maximumLevel": 20,
            "timeoutSeconds": 180,
            "sampleCountPerCell": 1,
            "determinism": "fixed levels, isolated fresh Sage state, exact result hashes",
        },
        "ladders": ladders,
    }
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

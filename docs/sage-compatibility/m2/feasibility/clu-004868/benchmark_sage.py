#!/usr/bin/env python3
"""Wrap the shared Puiseux workload in a pinned Sage resource receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import statistics
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--python", type=Path, required=True)
    args = parser.parse_args()
    workload = HERE / "benchmark_workload.py"
    completed = subprocess.run(
        [str(args.python), str(workload)],
        check=True,
        text=True,
        capture_output=True,
        timeout=300,
    )
    measured = json.loads(completed.stdout)
    results = {}
    for name, row in measured["results"].items():
        answer = row["answer"]
        durations = row["wallNanoseconds"]
        results[name] = {
            "samples": len(durations),
            "wallNanoseconds": durations,
            "medianWallNanoseconds": int(statistics.median(durations)),
            "answer": answer,
            "outputSha256": hashlib.sha256(answer.encode()).hexdigest(),
        }
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-puiseux-benchmark",
        "clusterId": "clu-004868",
        "host": {
            "node": platform.node(),
            "platform": platform.platform(),
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        },
        "inputs": {
            "runner": {
                "path": Path(__file__).name,
                "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            },
            "workload": {
                "path": workload.name,
                "sha256": hashlib.sha256(workload.read_bytes()).hexdigest(),
            },
        },
        "policy": measured["policy"],
        "results": results,
    }
    print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

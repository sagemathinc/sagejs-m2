#!/usr/bin/env python3
"""Run fresh Sage.js baseline processes for ``clu-000777``."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import resource
import subprocess
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent


def receipt(path: Path, root: Path | None = None) -> dict[str, object]:
    data = path.read_bytes()
    return {
        "path": (path.relative_to(root).as_posix() if root else path.name),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sagejs", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "sagejs-baseline.json")
    args = parser.parse_args()
    if args.repetitions < 5:
        raise SystemExit("at least five repetitions are required")
    repo = args.repo_root.resolve()
    probe = HERE / "probe_sagejs.py"
    runs = []
    for repetition in range(args.repetitions):
        started = time.perf_counter_ns()
        process = subprocess.run(
            [str(args.sagejs.resolve()), str(probe)],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=120,
        )
        elapsed = time.perf_counter_ns() - started
        if process.returncode != 0:
            raise RuntimeError(
                f"Sage.js probe failed ({process.returncode}): {process.stderr}"
            )
        value = ast.literal_eval(process.stdout.strip())
        runs.append(
            {
                "repetition": repetition,
                "elapsedNanoseconds": elapsed,
                "result": value,
                "resultSha256": hashlib.sha256(
                    json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                "stderrBytes": len(process.stderr.encode()),
                "stderrSha256": hashlib.sha256(process.stderr.encode()).hexdigest(),
                "maxChildRssKilobytes": resource.getrusage(
                    resource.RUSAGE_CHILDREN
                ).ru_maxrss,
            }
        )
    source_paths = [
        repo / "src/baselib/matrix.py",
        repo / "src/baselib/polynomial.py",
        repo / "test/matrix.py",
        repo / "test/polynomial.py",
        repo / "test/public-matrix-vector.cjs",
        repo / "test/public-polynomial-structural.cjs",
    ]
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-matrix-polynomial-dense-sagejs-baseline",
        "clusterId": "clu-000777",
        "execution": {
            "processIsolation": "fresh Sage.js process per repetition",
            "repetitions": args.repetitions,
            "timeoutSeconds": 120,
            "host": {
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "logicalCpus": os.cpu_count(),
            },
        },
        "probe": receipt(probe),
        "sourceReceipts": [receipt(path, repo) for path in source_paths],
        "runs": runs,
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

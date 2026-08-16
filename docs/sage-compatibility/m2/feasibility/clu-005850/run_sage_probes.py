#!/usr/bin/env python3
"""Run five fresh Sage 10.9 processes for ``clu-005850``."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent


def receipt(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    return {
        "path": path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-python", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "sage-10.9.json")
    args = parser.parse_args()
    if args.repetitions < 5:
        raise SystemExit("at least five repetitions are required")
    runs = []
    for repetition in range(args.repetitions):
        process = subprocess.run(
            [str(args.sage_python.resolve()), str(HERE / "probe_case.py")],
            capture_output=True,
            text=True,
            check=True,
            timeout=180,
        )
        run = json.loads(process.stdout)
        run["repetition"] = repetition
        run["stderrBytes"] = len(process.stderr.encode())
        run["stderrSha256"] = hashlib.sha256(process.stderr.encode()).hexdigest()
        runs.append(run)
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-generic-polynomial-contract-sage-oracle",
        "clusterId": "clu-005850",
        "execution": {
            "processIsolation": "fresh Sage process per repetition",
            "repetitions": args.repetitions,
            "timeoutSeconds": 180,
            "controllerPython": platform.python_version(),
            "host": {
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "logicalCpus": os.cpu_count(),
            },
        },
        "probe": receipt(HERE / "probe_case.py"),
        "runs": runs,
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

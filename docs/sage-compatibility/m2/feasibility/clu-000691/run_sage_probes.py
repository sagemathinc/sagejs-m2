#!/usr/bin/env python3
"""Run isolated Sage 10.9 randstate probes and write a bound receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-python", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "sage-10.9.json")
    options = parser.parse_args()
    if options.repetitions < 5:
        raise SystemExit("at least five fresh-process repetitions are required")
    probe = HERE / "probe_case.py"
    runs = []
    for repetition in range(options.repetitions):
        process = subprocess.run(
            [str(options.sage_python.resolve()), str(probe.resolve())],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
        )
        run = json.loads(process.stdout)
        run["repetition"] = repetition
        run["stderrBytes"] = len(process.stderr.encode())
        run["stderrSha256"] = hashlib.sha256(process.stderr.encode()).hexdigest()
        runs.append(run)
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-randstate-sage-10.9-oracle",
        "clusterId": "clu-000691",
        "execution": {
            "freshProcessPerRepetition": True,
            "repetitions": options.repetitions,
            "timeoutSeconds": 300,
        },
        "probe": {
            "path": "probe_case.py",
            "bytes": probe.stat().st_size,
            "sha256": hashlib.sha256(probe.read_bytes()).hexdigest(),
        },
        "runs": runs,
    }
    options.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()

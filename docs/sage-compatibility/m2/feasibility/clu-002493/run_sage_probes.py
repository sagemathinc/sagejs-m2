#!/usr/bin/env python3
"""Run five fresh Sage 10.9 processes for the complete designs surface."""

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
    environment = os.environ.copy()
    environment["M2_SCOPE_PATH"] = str((HERE / "scope.json").resolve())
    for repetition in range(args.repetitions):
        process = subprocess.run(
            [str(args.sage_python.resolve()), str(HERE / "probe_case.py")],
            check=True,
            capture_output=True,
            text=True,
            timeout=300,
            env=environment,
        )
        run = json.loads(process.stdout)
        run["repetition"] = repetition
        run["stderrBytes"] = len(process.stderr.encode())
        run["stderrSha256"] = hashlib.sha256(process.stderr.encode()).hexdigest()
        runs.append(run)
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-designs-sage-oracle",
        "clusterId": "clu-002493",
        "execution": {
            "processIsolation": "fresh Sage process per repetition",
            "repetitions": args.repetitions,
            "timeoutSeconds": 300,
            "controllerPython": platform.python_version(),
            "host": {
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "logicalCpus": os.cpu_count(),
            },
        },
        "scope": receipt(HERE / "scope.json"),
        "probe": receipt(HERE / "probe_case.py"),
        "sourceAuthority": receipt(HERE / "source-authority.json"),
        "runs": runs,
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

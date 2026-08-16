#!/usr/bin/env python3
"""Run isolated standard/full Cremona probes and write one deterministic receipt."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-python", required=True, type=Path)
    parser.add_argument("--mini-share", required=True, type=Path)
    parser.add_argument("--full-share", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--output", type=Path, default=HERE / "sage-10.9.json")
    options = parser.parse_args()
    if options.repetitions < 3:
        raise SystemExit("at least three repetitions are required")

    runs = []
    for mode, share in (
        ("standard-mini-data", options.mini_share),
        ("full-optional-data", options.full_share),
    ):
        for repetition in range(options.repetitions):
            environment = dict(os.environ)
            environment["SAGE_SHARE"] = str(share.resolve())
            process = subprocess.run(
                [str(options.sage_python.resolve()), str(HERE / "probe_case.py")],
                check=True,
                capture_output=True,
                text=True,
                env=environment,
                timeout=120,
            )
            run = json.loads(process.stdout)
            if run["mode"] != mode:
                raise RuntimeError(f"expected {mode}, observed {run['mode']}")
            run["repetition"] = repetition
            run["stderrBytes"] = len(process.stderr.encode())
            run["stderrSha256"] = hashlib.sha256(process.stderr.encode()).hexdigest()
            runs.append(run)

    output = {
        "artifactKind": "sagejs-m2-cremona-sage-10.9-oracle",
        "schemaVersion": 1,
        "clusterId": "clu-000577",
        "execution": {
            "processIsolation": "fresh Sage process per mode and repetition",
            "repetitionsPerMode": options.repetitions,
            "timeoutSeconds": 120,
            "controllerPython": platform.python_version(),
            "host": {
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "logicalCpus": os.cpu_count(),
            },
        },
        "probe": {
            "path": "probe_case.py",
            "bytes": (HERE / "probe_case.py").stat().st_size,
            "sha256": sha256(HERE / "probe_case.py"),
        },
        "runs": runs,
    }
    options.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()

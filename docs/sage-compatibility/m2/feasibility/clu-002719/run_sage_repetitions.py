#!/usr/bin/env python3
"""Repeat the exact eight-case Sage oracle in fresh processes."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def semantic_view(value: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {key: row[key] for key in ("operationId", "case", "outcome")}
        for row in value["cases"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-python", type=Path, default=Path("/opt/cocalc-webdev-python/bin/python"))
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--temp-root", type=Path, default=Path("/home/user/tmp"))
    parser.add_argument("--output", type=Path, default=HERE / "sage-repetitions.json")
    args = parser.parse_args()
    if args.repetitions < 5:
        raise SystemExit("at least five repetitions are required")
    expected = json.loads((HERE / "sage-oracle.json").read_text())
    expected_semantics = semantic_view(expected)
    args.temp_root.mkdir(parents=True, exist_ok=True)
    runs = []
    with tempfile.TemporaryDirectory(prefix="clu-002719-repeat-", dir=args.temp_root) as name:
        temporary = Path(name)
        for repetition in range(args.repetitions):
            output = temporary / f"oracle-{repetition}.json"
            started = time.perf_counter_ns()
            process = subprocess.run(
                [str(args.sage_python), str(HERE / "capture_sage.py"), "--output", str(output)],
                capture_output=True,
                text=True,
                timeout=180,
            )
            elapsed = time.perf_counter_ns() - started
            if process.returncode:
                raise RuntimeError(process.stderr[-4000:])
            observed = json.loads(output.read_text())
            semantics = semantic_view(observed)
            if semantics != expected_semantics:
                raise RuntimeError(f"semantic drift in repetition {repetition}")
            runs.append(
                {
                    "repetition": repetition,
                    "wallNanoseconds": elapsed,
                    "caseWallNanoseconds": {
                        row["operationId"]: row["wallNanoseconds"] for row in observed["cases"]
                    },
                    "caseCpuNanoseconds": {
                        row["operationId"]: row["cpuNanoseconds"] for row in observed["cases"]
                    },
                    "maxChildRssKilobytes": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                    "semanticSha256": hashlib.sha256(
                        json.dumps(semantics, sort_keys=True, separators=(",", ":")).encode()
                    ).hexdigest(),
                    "stderrBytes": len(process.stderr.encode()),
                    "stderrSha256": hashlib.sha256(process.stderr.encode()).hexdigest(),
                }
            )
    value = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-resource-and-repeatability-receipt",
        "clusterId": "clu-002719",
        "runtime": expected["runtime"],
        "execution": {
            "processIsolation": "fresh Sage process per repetition",
            "repetitions": args.repetitions,
            "controllerPlatform": platform.platform(),
        },
        "inputs": {
            "captureScriptSha256": sha256(HERE / "capture_sage.py"),
            "oracleSha256": sha256(HERE / "sage-oracle.json"),
        },
        "runs": runs,
        "gates": {
            "fiveFreshRuns": len(runs) == 5,
            "allSemanticHashesStable": len({row["semanticSha256"] for row in runs}) == 1,
            "allProcessesClean": all(row["stderrBytes"] == 0 for row in runs),
        },
    }
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

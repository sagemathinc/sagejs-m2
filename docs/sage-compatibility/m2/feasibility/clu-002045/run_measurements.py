#!/usr/bin/env python3
"""Run capped, isolated Sage 10.9 probes for ``clu-002045``."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import time
from pathlib import Path


CASES = (
    "factory-and-class",
    "field-properties",
    "construction-and-middle",
    "generator-and-element",
    "constants",
    "scientific-notation",
    "random-elements",
    "rectangular-semantics",
    "precision-enclosures",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args()

    here = Path(__file__).resolve().parent
    probe = here / "probe_sage.py"
    python = args.sage_prefix.resolve() / "bin/python"
    if not python.is_file():
        raise SystemExit(f"missing Sage Python: {python}")

    results = []
    for case_id in CASES:
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        started = time.perf_counter_ns()
        completed = subprocess.run(
            [str(python), str(probe), case_id],
            text=True,
            capture_output=True,
            timeout=args.timeout,
            check=False,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        elapsed = time.perf_counter_ns() - started
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        if completed.returncode != 0:
            raise RuntimeError(
                f"probe {case_id} failed ({completed.returncode}): {completed.stderr}"
            )
        try:
            probe_result = json.loads(completed.stdout)
        except json.JSONDecodeError as error:
            raise RuntimeError(f"invalid probe output for {case_id}") from error
        results.append(
            {
                "caseId": case_id,
                "status": "passed",
                "wallNanoseconds": elapsed,
                "userCpuNanoseconds": int(
                    (after.ru_utime - before.ru_utime) * 1_000_000_000
                ),
                "systemCpuNanoseconds": int(
                    (after.ru_stime - before.ru_stime) * 1_000_000_000
                ),
                "maxRssKilobytes": probe_result["resource"]["maxRssKilobytes"],
                "stdoutBytes": len(completed.stdout.encode()),
                "stdoutSha256": hashlib.sha256(completed.stdout.encode()).hexdigest(),
                "stderrBytes": len(completed.stderr.encode()),
                "stderrSha256": hashlib.sha256(completed.stderr.encode()).hexdigest(),
                "observation": probe_result["observation"],
            }
        )

    sage_version = subprocess.run(
        [str(args.sage_prefix / "bin/sage"), "--version"],
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-oracle-measurement",
        "clusterId": "clu-002045",
        "authority": "pinned Sage 10.9 offline oracle on Linux x86-64",
        "environment": {
            "hostname": platform.node(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
            "sageVersion": sage_version,
            "sagePrefix": "$SAGE_PREFIX",
            "python": subprocess.run(
                [str(python), "--version"],
                text=True,
                capture_output=True,
                check=True,
            ).stdout.strip(),
        },
        "policy": {
            "processIsolation": "one fresh Sage Python process per case",
            "hardTimeoutSeconds": args.timeout,
            "pythonHashSeed": 0,
        },
        "inputs": {
            "runnerPath": "run_measurements.py",
            "runnerSha256": sha256(Path(__file__)),
            "probePath": "probe_sage.py",
            "probeSha256": sha256(probe),
        },
        "summary": {
            "cases": len(results),
            "passed": sum(row["status"] == "passed" for row in results),
            "totalWallNanoseconds": sum(row["wallNanoseconds"] for row in results),
            "peakRssKilobytes": max(row["maxRssKilobytes"] for row in results),
        },
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

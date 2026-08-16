#!/usr/bin/env python3
"""Run capped, isolated Sage 10.9 probes for every selected operation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import time
from pathlib import Path
from typing import Any


CASES = (
    ("basic", 30),
    ("canonical", 90),
    ("lattice", 120),
    ("saturation", 90),
    ("units-and-primitive", 30),
    ("decomposition", 90),
    ("integer-valued", 180),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo_root.resolve()
    sage_prefix = args.sage_prefix.resolve()
    probe = Path(__file__).with_name("probe_case.py").resolve()
    results: list[dict[str, Any]] = []
    for case_id, cap_seconds in CASES:
        started = time.monotonic_ns()
        process = subprocess.run(
            [str(sage_prefix / "bin/python"), str(probe), "--case", case_id],
            cwd=repo,
            env={**os.environ, "PYTHONHASHSEED": "0"},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=cap_seconds,
            check=False,
        )
        if process.returncode != 0:
            raise RuntimeError(
                f"{case_id} failed ({process.returncode}): "
                + process.stderr.decode(errors="replace")[-2000:]
            )
        lines = process.stdout.decode().splitlines()
        if len(lines) != 1:
            raise RuntimeError(f"{case_id}: expected one JSON line, found {len(lines)}")
        results.append(
            {
                "caseId": case_id,
                "capSeconds": cap_seconds,
                "status": "passed",
                "processWallNanoseconds": time.monotonic_ns() - started,
                "stdoutSha256": sha256(process.stdout),
                "stderrSha256": sha256(process.stderr),
                "stderrBytes": len(process.stderr),
                "observation": json.loads(lines[0]),
            }
        )
        print(f"{case_id}: passed", flush=True)
    operations = sorted(
        operation
        for result in results
        for operation in result["observation"]["operations"]
    )
    if len(operations) != 17 or len(set(operations)) != 17:
        raise RuntimeError(f"operation execution frame is not exact: {operations}")
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-semantic-receipt",
        "clusterId": "clu-003110",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo, "rev-parse", "HEAD^{commit}"),
        },
        "host": {
            "hostname": platform.node(),
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "execution": {
            "processIsolation": "one-sage-process-per-case",
            "externalHardCaps": True,
            "pythonHashSeed": 0,
        },
        "inputs": {
            "runnerSha256": sha256(Path(__file__).read_bytes()),
            "probeSha256": sha256(probe.read_bytes()),
        },
        "operations": operations,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

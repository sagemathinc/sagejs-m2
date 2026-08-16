#!/usr/bin/env python3
"""Capture isolated pinned Sage 10.9 evidence for ``clu-003390``."""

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


HERE = Path(__file__).resolve().parent
CASES = {
    "selected-workflow": 120,
    "algebraic-invariants": 120,
    "error-contract": 60,
    "source-analysis": 60,
    "benchmark": 300,
}
SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SOURCE_SHA256 = "b3e3df2a75a127df98f322b3bb8d4e5b209ec48316c6566cdb75007f91ebabdd"


def sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-repo", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=HERE / "sage-10.9-oracle.json")
    args = parser.parse_args()
    sage_repo = args.sage_repo.resolve()
    sage_python = args.sage_prefix.resolve() / "bin/python"
    source = sage_repo / "src/sage/rings/lazy_species.py"
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD^{commit}"], cwd=sage_repo, text=True
    ).strip()
    if commit != SAGE_COMMIT:
        raise RuntimeError(f"Sage commit mismatch: {commit}")
    if sha256(source.read_bytes()) != SOURCE_SHA256:
        raise RuntimeError("Sage source hash mismatch")

    results = []
    for case_id, timeout_seconds in CASES.items():
        started = time.monotonic_ns()
        process = subprocess.run(
            [str(sage_python), str(HERE / "probe_sage_10_9.py"), "--case", case_id],
            cwd=sage_repo,
            env={**os.environ, "PYTHONHASHSEED": "0"},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
        )
        if process.returncode != 0:
            raise RuntimeError(
                f"{case_id} failed ({process.returncode}): "
                + process.stderr.decode(errors="replace")[-4000:]
            )
        lines = process.stdout.decode().splitlines()
        if len(lines) != 1:
            raise RuntimeError(f"{case_id} emitted {len(lines)} stdout lines")
        results.append(
            {
                "caseId": case_id,
                "status": "passed",
                "capSeconds": timeout_seconds,
                "isolatedWallNanoseconds": time.monotonic_ns() - started,
                "stdoutSha256": sha256(process.stdout),
                "stderrBytes": len(process.stderr),
                "stderrSha256": sha256(process.stderr),
                "result": json.loads(lines[0]),
            }
        )
        print(f"{case_id}: passed", flush=True)

    output: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-oracle",
        "clusterId": "clu-003390",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": SAGE_COMMIT,
            "sourcePath": "src/sage/rings/lazy_species.py",
            "sourceSha256": SOURCE_SHA256,
        },
        "host": {
            "hostname": platform.node(),
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "execution": {
            "processIsolation": "one fresh Sage process per semantic group",
            "pythonHashSeed": 0,
            "externalHardCaps": True,
            "probeSha256": sha256((HERE / "probe_sage_10_9.py").read_bytes()),
        },
        "results": results,
        "gates": {
            "pinnedCommit": commit == SAGE_COMMIT,
            "pinnedSource": sha256(source.read_bytes()) == SOURCE_SHA256,
            "allCasesPassed": all(row["status"] == "passed" for row in results),
            "allCasesIsolated": len(results) == len(CASES),
        },
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

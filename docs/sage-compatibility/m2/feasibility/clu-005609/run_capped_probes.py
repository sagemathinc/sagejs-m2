#!/usr/bin/env python3
"""Run the cluster probes as isolated, externally capped Sage processes."""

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
    ("representative-baseline", 30),
    ("normalize-number-field", 30),
    ("factory-prime", 60),
    ("factory-valuation", 60),
    ("factory-ideal", 90),
    ("null-profile-control", 30),
    ("boundary-profile-sample", 30),
    ("boundary-profile-full", 15),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=repo, text=True, encoding="utf-8"
    ).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo_root = args.repo_root.resolve()
    sage_prefix = args.sage_prefix.resolve()
    probe = Path(__file__).with_name("probe_case.py").resolve()
    sage_python = sage_prefix / "bin/python"
    results = []
    for case_id, timeout_seconds in CASES:
        command = [
            str(sage_python),
            str(probe),
            "--case",
            case_id,
            "--repo-root",
            str(repo_root),
            "--sage-prefix",
            str(sage_prefix),
        ]
        started = time.monotonic_ns()
        try:
            process = subprocess.run(
                command,
                cwd=repo_root,
                env={**os.environ, "PYTHONHASHSEED": "0"},
                text=True,
                encoding="utf-8",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds,
                check=False,
            )
            stdout = process.stdout.encode()
            stderr = process.stderr.encode()
            result = {
                "caseId": case_id,
                "capSeconds": timeout_seconds,
                "status": "passed" if process.returncode == 0 else "failed",
                "returnCode": process.returncode,
                "wallNanoseconds": time.monotonic_ns() - started,
                "stdoutSha256": sha256(stdout),
                "stderrSha256": sha256(stderr),
                "stderrBytes": len(stderr),
                "observation": None,
            }
            if process.returncode == 0:
                lines = process.stdout.splitlines()
                if len(lines) != 1:
                    raise RuntimeError(f"{case_id} emitted {len(lines)} stdout lines")
                result["observation"] = json.loads(lines[0])
            else:
                result["stderrTail"] = process.stderr[-2000:]
        except subprocess.TimeoutExpired as error:
            stdout = error.stdout or b""
            stderr = error.stderr or b""
            if isinstance(stdout, str):
                stdout = stdout.encode()
            if isinstance(stderr, str):
                stderr = stderr.encode()
            result = {
                "caseId": case_id,
                "capSeconds": timeout_seconds,
                "status": "hard-timeout",
                "returnCode": None,
                "wallNanoseconds": time.monotonic_ns() - started,
                "stdoutSha256": sha256(stdout),
                "stderrSha256": sha256(stderr),
                "stderrBytes": len(stderr),
                "observation": None,
            }
        results.append(result)
        print(f"{case_id}: {result['status']}", flush=True)

    operation_frame = Path(__file__).with_name("operation-frame.json")
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-receipt",
        "clusterId": "clu-005609",
        "dispositionCandidate": "bounded-feasibility-prerequisites-required",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo_root, "rev-parse", "HEAD^{commit}"),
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
            "operationFrameSha256": sha256(operation_frame.read_bytes()),
        },
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(canonical({"output": str(args.output), "results": len(results)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

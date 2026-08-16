#!/usr/bin/env python3
"""Capture isolated Sage semantics, benchmarks, doctests, and resource bounds."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
import time
from pathlib import Path
from typing import Any


CASES = (
    ("primitive-arithmetic", 30),
    ("reduction", 30),
    ("zero-enumeration", 30),
    ("form-enumeration", 30),
    ("p-neighbor", 30),
    ("benchmark", 120),
)
SOURCE_SHA256 = "31827088a588a05d4c67e2667d53172fc25c4ea6b241c7476f2d2badf787e564"


def sha256(path_or_bytes: Path | bytes) -> str:
    digest = hashlib.sha256()
    if isinstance(path_or_bytes, bytes):
        digest.update(path_or_bytes)
    else:
        digest.update(path_or_bytes.read_bytes())
    return digest.hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=repo, text=True, encoding="utf-8"
    ).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--sage-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo_root.resolve()
    prefix = args.sage_prefix.resolve()
    source = args.sage_source.resolve()
    sage_python = prefix / "bin/python"
    probe = Path(__file__).with_name("probe_case.py").resolve()
    if sha256(source) != SOURCE_SHA256:
        raise RuntimeError("pinned Sage source hash mismatch")

    results: list[dict[str, Any]] = []
    for case_id, cap_seconds in CASES:
        started = time.monotonic_ns()
        process = subprocess.run(
            [str(sage_python), str(probe), "--case", case_id],
            cwd=repo,
            env={**os.environ, "PYTHONHASHSEED": "0"},
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=cap_seconds,
            check=False,
        )
        if process.returncode != 0:
            raise RuntimeError(
                f"probe {case_id} exited {process.returncode}: "
                + process.stderr.decode(errors="replace")[-4000:]
            )
        lines = process.stdout.decode().splitlines()
        if len(lines) != 1:
            raise RuntimeError(f"probe {case_id} emitted {len(lines)} stdout lines")
        results.append(
            {
                "caseId": case_id,
                "capSeconds": cap_seconds,
                "status": "passed",
                "isolatedWallNanoseconds": time.monotonic_ns() - started,
                "stdoutSha256": sha256(process.stdout),
                "stderrSha256": sha256(process.stderr),
                "stderrBytes": len(process.stderr),
                "observation": json.loads(lines[0]),
            }
        )
        print(f"{case_id}: passed", flush=True)

    doctest_started = time.monotonic_ns()
    doctest = subprocess.run(
        [
            str(sage_python),
            "-m",
            "sage.doctest",
            "--long",
            "--warn-long",
            "5",
            "--random-seed",
            "20260816",
            str(source),
        ],
        cwd=source.parent,
        env={**os.environ, "PYTHONHASHSEED": "0"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    output = (doctest.stdout + doctest.stderr).decode(errors="replace")
    match = re.search(r"\[(\d+) tests, ([0-9.]+)s wall\]", output)
    if doctest.returncode != 0 or match is None or int(match.group(1)) != 111:
        raise RuntimeError(f"doctest gate failed ({doctest.returncode}):\n{output[-4000:]}")

    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-measurement",
        "clusterId": "clu-003679",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sageSourcePath": "src/sage/quadratic_forms/ternary.pyx",
            "sageSourceSha256": SOURCE_SHA256,
            "sagejsCommit": git(repo, "rev-parse", "HEAD^{commit}"),
        },
        "host": {
            "hostname": platform.node(),
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "execution": {
            "processIsolation": "one-sage-process-per-semantic-group",
            "externalHardCaps": True,
            "pythonHashSeed": 0,
            "fixedRandomSeed": 20260816,
        },
        "inputs": {
            "runnerSha256": sha256(Path(__file__)),
            "probeSha256": sha256(probe),
            "scopeSha256": sha256(Path(__file__).with_name("scope.json")),
        },
        "results": results,
        "doctest": {
            "status": "passed",
            "tests": int(match.group(1)),
            "reportedWallSeconds": float(match.group(2)),
            "isolatedWallNanoseconds": time.monotonic_ns() - doctest_started,
            "stdoutSha256": sha256(doctest.stdout),
            "stderrSha256": sha256(doctest.stderr),
            "randomSeed": 20260816,
            "command": "python -m sage.doctest --long --warn-long 5 --random-seed 20260816 <pinned-source>",
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

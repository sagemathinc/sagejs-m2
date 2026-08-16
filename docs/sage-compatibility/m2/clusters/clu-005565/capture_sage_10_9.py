#!/usr/bin/env python3
"""Capture pinned Sage 10.9 semantics and the deterministic benchmark ladder."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any


SEMANTIC_CASES = (
    "twisted-minimal",
    "twisted-shreyer",
    "twisted-standard",
    "twisted-heuristic",
    "complete-intersection",
    "multigraded",
    "boundaries",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_case(python: Path, probe: Path, case_id: str, cwd: Path) -> dict[str, Any]:
    completed = subprocess.run(
        [str(python), str(probe), "--case", case_id],
        cwd=cwd,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=300,
        check=True,
    )
    if completed.stderr:
        raise RuntimeError(f"unexpected stderr for {case_id}: {completed.stderr[-4000:]}")
    return json.loads(completed.stdout)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--oracle-output", type=Path, required=True)
    parser.add_argument("--benchmark-output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo_root.resolve()
    prefix = args.sage_prefix.resolve()
    python = prefix / "bin/python"
    probe = Path(__file__).with_name("probe_case.py").resolve()
    source = prefix / "lib/python3.12/site-packages/sage/homology/graded_resolution.py"
    if sha256(source) != "d9db6d799fda6f87a13b52d3b4f6450d602869d5addfc075698ea394db99e7ce":
        raise RuntimeError("pinned Sage graded-resolution source digest mismatch")

    started = time.monotonic_ns()
    cases = [run_case(python, probe, case_id, repo) for case_id in SEMANTIC_CASES]
    oracle = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-semantic-oracle",
        "clusterId": "clu-005565",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sourcePath": "src/sage/homology/graded_resolution.py",
            "sourceSha256": sha256(source),
        },
        "inputs": {
            "probeSha256": sha256(probe),
            "captureSha256": sha256(Path(__file__)),
            "scopeSha256": sha256(Path(__file__).with_name("scope.json")),
        },
        "execution": {
            "isolation": "one Sage 10.9 process per semantic case",
            "timeoutSecondsPerCase": 300,
            "elapsedNanoseconds": time.monotonic_ns() - started,
        },
        "cases": cases,
    }
    args.oracle_output.parent.mkdir(parents=True, exist_ok=True)
    args.oracle_output.write_text(json.dumps(oracle, indent=2, sort_keys=True) + "\n")

    benchmark_case = run_case(python, probe, "benchmark", repo)
    benchmark = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-benchmark",
        "clusterId": "clu-005565",
        "target": oracle["target"],
        "inputs": oracle["inputs"],
        "case": benchmark_case,
    }
    args.benchmark_output.parent.mkdir(parents=True, exist_ok=True)
    args.benchmark_output.write_text(
        json.dumps(benchmark, indent=2, sort_keys=True) + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

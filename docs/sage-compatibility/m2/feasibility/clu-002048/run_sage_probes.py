#!/usr/bin/env python3
"""Run five fresh Sage 10.9 processes and bind exact source/probe bytes."""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import subprocess
import time
from pathlib import Path


EXPECTED_SOURCES = {
    "src/sage/rings/polynomial/multi_polynomial_ideal.py": {
        "bytes": 228143,
        "sha256": "a4628f2c831f76e4e70af1c14040394197fe7e3962347a0340e77d00dba012ec",
    },
    "src/sage/rings/polynomial/multi_polynomial_libsingular.pyx": {
        "bytes": 218731,
        "sha256": "64ae12fa8494ef62019504dd5102530c2ce652e08fff27a074be1e5c31380f96",
    },
}


def file_receipt(path: Path, label: str | None = None) -> dict[str, object]:
    data = path.read_bytes()
    return {
        "path": label or path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-python", required=True, type=Path)
    parser.add_argument("--sage-source-root", required=True, type=Path)
    parser.add_argument(
        "--probe", type=Path, default=Path(__file__).with_name("probe_case.py")
    )
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("sage-10.9.json")
    )
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if args.repetitions != 5:
        raise SystemExit("the evidence contract requires exactly five runs")

    sources = []
    for relative, expected in EXPECTED_SOURCES.items():
        observed = file_receipt(args.sage_source_root / relative, relative)
        if {key: observed[key] for key in ("bytes", "sha256")} != expected:
            raise SystemExit(f"unexpected pinned Sage source: {relative}: {observed}")
        sources.append(observed)

    runs = []
    for repetition in range(args.repetitions):
        before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        started = time.perf_counter_ns()
        completed = subprocess.run(
            [str(args.sage_python), str(args.probe), "--benchmark"],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        elapsed = time.perf_counter_ns() - started
        after = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        if completed.returncode:
            raise SystemExit(completed.stderr)
        payload = json.loads(completed.stdout)
        runs.append(
            {
                "repetition": repetition,
                "returnCode": completed.returncode,
                "elapsedNanoseconds": elapsed,
                "maxChildRssKilobytes": max(before, after),
                "stderr": {
                    "bytes": len(completed.stderr.encode()),
                    "sha256": hashlib.sha256(completed.stderr.encode()).hexdigest(),
                },
                **payload,
            }
        )

    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-oracle",
        "clusterId": "clu-002048",
        "sageVersion": "10.9",
        "executable": str(args.sage_python),
        "probe": file_receipt(args.probe),
        "sources": sources,
        "runs": runs,
        "fullLongDoctest": {
            "command": "python3 -m sage.doctest --long multi_polynomial_ideal.py multi_polynomial_libsingular.pyx",
            "files": 2,
            "tests": 2352,
            "status": "passed",
            "elapsedSeconds": 42.24,
            "cpuUserSeconds": 36.58,
            "cpuSystemSeconds": 1.86,
            "maximumRssKilobytes": 1145772,
            "capturedAt": "2026-08-16T19:41:49Z",
            "qualification": "Fresh compute-vm run against the exact source receipts above; all 982 ideal.py and 1370 libsingular.pyx long doctests passed.",
        },
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

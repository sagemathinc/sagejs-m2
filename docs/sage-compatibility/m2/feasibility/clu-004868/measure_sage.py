#!/usr/bin/env python3
"""Run isolated pinned-Sage probes and retain timing/resource receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import statistics
import subprocess
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_once(python: Path, case: str) -> tuple[dict, int, int, int]:
    usage_before = resource.getrusage(resource.RUSAGE_CHILDREN)
    start = time.perf_counter_ns()
    completed = subprocess.run(
        [str(python), str(HERE / "probe_case.py")],
        check=False,
        text=True,
        capture_output=True,
        timeout=60,
        env={**os.environ, "SAGEJS_PUISEUX_CASE": case},
    )
    wall = time.perf_counter_ns() - start
    usage_after = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = int(
        (
            usage_after.ru_utime
            + usage_after.ru_stime
            - usage_before.ru_utime
            - usage_before.ru_stime
        )
        * 1_000_000_000
    )
    if completed.returncode != 0:
        raise RuntimeError(f"{case} failed: {completed.stderr}")
    output = json.loads(completed.stdout)
    peak = max(usage_before.ru_maxrss, usage_after.ru_maxrss)
    return output, wall, cpu, int(peak)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    python = args.sage_prefix / "bin/python"
    case_contract = json.loads((HERE / "semantic-cases.json").read_text())
    cases = [row["caseId"] for row in case_contract["cases"]]
    results = []
    for case in cases:
        samples = [run_once(python, case) for _ in range(args.runs)]
        outputs = [row[0] for row in samples]
        if any(output != outputs[0] for output in outputs[1:]):
            raise RuntimeError(f"nondeterministic semantic output for {case}")
        results.append(
            {
                "caseId": case,
                "status": "passed",
                "semanticOutput": outputs[0],
                "samples": args.runs,
                "wallNanoseconds": [row[1] for row in samples],
                "medianWallNanoseconds": int(statistics.median(row[1] for row in samples)),
                "cpuNanoseconds": [row[2] for row in samples],
                "maxRssKilobytes": max(row[3] for row in samples),
            }
        )
    source = args.sage_prefix / "lib/python3.12/site-packages/sage/rings/puiseux_series_ring.py"
    element = args.sage_prefix / "lib/python3.12/site-packages/sage/rings/puiseux_series_ring_element.pyx"
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-semantic-measurement",
        "clusterId": "clu-004868",
        "sageVersion": subprocess.check_output(
            [str(python), "-c", "from sage.all import version; print(version())"],
            text=True,
        ).strip(),
        "host": {
            "node": platform.node(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
        },
        "policy": {"processIsolation": "one fresh process per sample", "runs": args.runs, "timeoutSeconds": 60},
        "inputs": {
            "runner": {"path": "measure_sage.py", "sha256": sha256(Path(__file__))},
            "probe": {"path": "probe_case.py", "sha256": sha256(HERE / "probe_case.py")},
            "caseContract": {
                "path": "semantic-cases.json",
                "sha256": sha256(HERE / "semantic-cases.json"),
            },
            "sageParentSource": {"bytes": source.stat().st_size, "sha256": sha256(source)},
            "sageElementSource": {"bytes": element.stat().st_size, "sha256": sha256(element)},
        },
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()

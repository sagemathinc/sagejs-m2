#!/usr/bin/env python3
"""Run the Sage.js prerequisite observation in five fresh processes."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import resource
import subprocess
import time
from pathlib import Path


HERE = Path(__file__).resolve().parent


def receipt(path: Path, root: Path | None = None) -> dict[str, object]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix() if root else path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sagejs", type=Path, required=True)
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "sagejs-baseline.json")
    args = parser.parse_args()
    if args.repetitions < 5:
        raise SystemExit("at least five repetitions are required")
    repo = args.repo_root.resolve()
    scope = json.loads((HERE / "scope.json").read_text())
    expanded = HERE / ".probe-sagejs-expanded.py"
    expanded.write_text(
        "SELECTED_PUBLIC_NAMES = " + repr(scope["selectedPublicNames"]) + "\n" + (HERE / "probe_sagejs.py").read_text()
    )
    runs = []
    try:
        for repetition in range(args.repetitions):
            start = time.perf_counter_ns()
            process = subprocess.run(
                [str(args.sagejs.resolve()), str(expanded)],
                cwd=repo,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if process.returncode:
                raise RuntimeError(process.stderr)
            value = ast.literal_eval(process.stdout.strip())
            runs.append(
                {
                    "repetition": repetition,
                    "elapsedNanoseconds": time.perf_counter_ns() - start,
                    "maxChildRssKilobytes": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                    "result": value,
                    "resultSha256": hashlib.sha256(
                        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
                    ).hexdigest(),
                    "stderrBytes": len(process.stderr.encode()),
                    "stderrSha256": hashlib.sha256(process.stderr.encode()).hexdigest(),
                }
            )
    finally:
        expanded.unlink(missing_ok=True)
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-number-field-prerequisite-baseline",
        "clusterId": "clu-002719",
        "execution": {
            "processIsolation": "fresh Sage.js process per repetition",
            "repetitions": args.repetitions,
            "host": {
                "system": platform.system(),
                "release": platform.release(),
                "machine": platform.machine(),
                "logicalCpus": os.cpu_count(),
            },
            "sagejsCommit": subprocess.check_output(
                ["git", "rev-parse", "HEAD^{commit}"], cwd=repo, text=True
            ).strip(),
        },
        "probe": receipt(HERE / "probe_sagejs.py"),
        "scope": receipt(HERE / "scope.json"),
        "sourceReceipts": [receipt(repo / "src/baselib/number_fields.py", repo)],
        "runs": runs,
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

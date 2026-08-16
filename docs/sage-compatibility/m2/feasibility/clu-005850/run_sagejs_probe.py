#!/usr/bin/env python3
"""Run five fresh Sage.js baseline processes for ``clu-005850``."""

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
    parser.add_argument("--scope", type=Path, default=HERE / "scope.json")
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--output", type=Path, default=HERE / "sagejs-baseline.json")
    args = parser.parse_args()
    if args.repetitions < 5:
        raise SystemExit("at least five repetitions are required")
    repo = args.repo_root.resolve()
    scope = json.loads(args.scope.read_text())
    probe_source = (HERE / "probe_sagejs.py").read_text()
    probe_source = (
        "SELECTED_PUBLIC_NAMES = "
        + repr(scope["selectedPublicNames"])
        + "\n"
        + probe_source
    )
    temporary_probe = HERE / ".probe-sagejs-expanded.py"
    temporary_probe.write_text(probe_source)
    try:
        runs = []
        for repetition in range(args.repetitions):
            started = time.perf_counter_ns()
            process = subprocess.run(
                [str(args.sagejs.resolve()), str(temporary_probe)],
                cwd=repo,
                capture_output=True,
                text=True,
                timeout=120,
            )
            elapsed = time.perf_counter_ns() - started
            if process.returncode != 0:
                raise RuntimeError(process.stderr)
            value = ast.literal_eval(process.stdout.strip())
            runs.append(
                {
                    "repetition": repetition,
                    "elapsedNanoseconds": elapsed,
                    "maxChildRssKilobytes": resource.getrusage(
                        resource.RUSAGE_CHILDREN
                    ).ru_maxrss,
                    "result": value,
                    "resultSha256": hashlib.sha256(
                        json.dumps(
                            value, sort_keys=True, separators=(",", ":")
                        ).encode()
                    ).hexdigest(),
                    "stderrBytes": len(process.stderr.encode()),
                    "stderrSha256": hashlib.sha256(process.stderr.encode()).hexdigest(),
                }
            )
    finally:
        temporary_probe.unlink(missing_ok=True)
    sources = [repo / "src/baselib/polynomial.py"]
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-generic-polynomial-sagejs-baseline",
        "clusterId": "clu-005850",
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
            "nativeAddon": receipt(
                repo / "packages/flint/build/Release/sagejs_flint.node", repo
            ),
        },
        "probe": receipt(HERE / "probe_sagejs.py"),
        "scope": receipt(args.scope),
        "sourceReceipts": [receipt(path, repo) for path in sources],
        "runs": runs,
    }
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

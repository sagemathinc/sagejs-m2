#!/usr/bin/env python3
"""Capture fresh pinned Sage import semantics and compute-vm resources."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
DEFAULT_PYTHON = Path("/opt/cocalc-webdev-python/bin/python")
DEFAULT_PREFIX = Path("/opt/cocalc-webdev-python")
ASSESSMENTS = (
    REPO
    / "docs/sage-compatibility/m2/generated/assessments/pilot-cluster-assessments.jsonl.gz"
)
PROVIDERS = {
    "gap": "libgap*.so*",
    "pari": "libpari*.so*",
    "singular": "libSingular*.so*",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_message(message: str) -> str:
    message = re.sub(r"/[^ :\n]+", "$PATH", message)
    return " ".join(message.split())


def worker() -> int:
    result: dict[str, Any] = {}
    try:
        from sage.env import SAGE_VERSION

        result["sageVersion"] = SAGE_VERSION
        from sage.all import Integer  # noqa: F401

        try:
            import sage.tests.benchmark as benchmark

            result["outcome"] = {
                "status": "returned",
                "module": benchmark.__name__,
                "path": str(Path(benchmark.__file__).resolve()),
            }
        except BaseException as error:
            result["outcome"] = {
                "status": "raised",
                "exceptionClass": f"{type(error).__module__}.{type(error).__name__}",
                "message": normalize_message(str(error)),
            }
    except BaseException as error:
        result["outcome"] = {
            "status": "bootstrap-raised",
            "exceptionClass": f"{type(error).__module__}.{type(error).__name__}",
            "message": normalize_message(str(error)),
        }
    print(json.dumps(result, sort_keys=True))
    return 0


def read_prior_assessment() -> dict[str, Any]:
    with gzip.open(ASSESSMENTS, "rt") as stream:
        return next(json.loads(line) for line in stream if "clu-000756" in line)


def provider_resources(prefix: Path) -> dict[str, Any]:
    site_packages = sorted((prefix / "lib").glob("python*/site-packages"))
    wheel_libs = site_packages[0] / "sagelite.libs"
    result = {}
    for provider, pattern in PROVIDERS.items():
        matches = sorted(wheel_libs.glob(pattern))
        result[provider] = [
            {
                "name": path.name,
                "bytes": path.stat().st_size,
                "sha256": digest(path.read_bytes()),
            }
            for path in matches
        ]
    return result


def run_once(python: Path, temp_root: Path, index: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix=f"clu-000756-{index}-", dir=temp_root) as name:
        started = time.monotonic_ns()
        process = subprocess.run(
            [str(python), str(Path(__file__).resolve()), "--worker"],
            text=True,
            capture_output=True,
            timeout=60,
            env={**os.environ, "PYTHONHASHSEED": "0"},
        )
        elapsed = time.monotonic_ns() - started
        if process.returncode:
            raise RuntimeError(process.stderr[-4000:])
        outcome = json.loads(process.stdout)
        semantic = json.dumps(outcome, sort_keys=True, separators=(",", ":")).encode()
        return {
            "index": index,
            "elapsedNanoseconds": elapsed,
            "maxChildRssKilobytes": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "semanticSha256": digest(semantic),
            "result": outcome,
            "stderrSha256": digest(process.stderr.encode()),
        }


def capture(python: Path, prefix: Path, temp_root: Path) -> dict[str, Any]:
    temp_root.mkdir(parents=True, exist_ok=True)
    runs = [run_once(python, temp_root, index) for index in range(1, 6)]
    prior = read_prior_assessment()
    executable_names = (
        "gp",
        "gap",
        "Singular",
        "maxima",
        "M2",
        "magma",
        "maple",
        "math",
        "wolframscript",
    )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-import-oracle",
        "clusterId": "clu-000756",
        "runtime": {
            "python": str(python),
            "prefix": str(prefix),
            "pythonVersion": subprocess.check_output(
                [str(python), "--version"], text=True, stderr=subprocess.STDOUT
            ).strip(),
        },
        "runs": runs,
        "computeVmResources": {
            "providerLibraries": provider_resources(prefix),
            "externalExecutables": {
                name: shutil.which(name) for name in executable_names
            },
        },
        "priorFrozenImportWorkflow": {
            "workflowId": prior["workflowId"],
            "workflowStatus": prior["workflowStatus"],
            "workflowWallNanoseconds": prior["workflowWallNanoseconds"],
            "statementComparisons": prior["statementComparisons"],
            "nativeCallsByProvider": prior["nativeCallsByProvider"],
            "processExecEvents": prior["processExecEvents"],
            "qualification": "The frozen pilot measured import success in its then-provisioned Sage environment. The five fresh runs bind the current compute-vm package state and fail during Maxima library initialization; neither observation is promoted to all-method provider coverage.",
        },
        "gates": {
            "fiveFreshProcesses": len(runs) == 5,
            "stableSemantics": len({row["semanticSha256"] for row in runs}) == 1,
            "exactRuntimeSourceVersion": all(
                row["result"].get("sageVersion") == "10.9.post1" for row in runs
            ),
            "stableMaximaImportFailure": all(
                row["result"]["outcome"].get("status") == "raised"
                and row["result"]["outcome"].get("exceptionClass")
                == "builtins.ImportError"
                and "Maxima library mode is unavailable"
                in row["result"]["outcome"].get("message", "")
                for row in runs
            ),
            "priorImportWorkflowPassed": prior["workflowStatus"] == "passed",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--sage-python", type=Path, default=DEFAULT_PYTHON)
    parser.add_argument("--sage-prefix", type=Path, default=DEFAULT_PREFIX)
    parser.add_argument("--temp-root", type=Path, default=Path("/home/user/tmp"))
    parser.add_argument("--output", type=Path, default=HERE / "sage-import-oracle.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.worker:
        return worker()
    value = capture(args.sage_python, args.sage_prefix, args.temp_root)
    encoded = json.dumps(value, indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale generated file: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

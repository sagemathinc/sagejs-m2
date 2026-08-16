#!/usr/bin/env python3
"""Capture the exact current Sage.js randstate gap and conflicting RNG surface."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def receipt(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def run(source: str) -> dict[str, object]:
    process = subprocess.run(
        ["node", "bin/sagejs", "--sage"],
        cwd=ROOT,
        input=source,
        text=True,
        capture_output=True,
        timeout=60,
    )
    return {
        "exitCode": process.returncode,
        "stdout": process.stdout,
        "stderr": process.stderr,
    }


def generate() -> dict[str, object]:
    builtins = ROOT / "src/baselib/builtins.py"
    random_module = ROOT / "src/lib/random.py"
    random_test = ROOT / "test/random-module.cjs"
    public_sparse_test = ROOT / "test/public-sparse-random.cjs"
    seeded = run(
        "set_random_seed(0)\n"
        "print([random() for _ in range(6)])\n"
        "set_random_seed(31)\n"
        "print(random())\n"
    )
    module_import = run(
        "try:\n"
        "    import sage.misc.randstate\n"
        "except Exception as error:\n"
        "    print(type(error).__name__, str(error))\n"
    )
    if seeded["exitCode"] != 0 or module_import["exitCode"] != 0:
        raise RuntimeError("Sage.js baseline process failed unexpectedly")
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-randstate-current-baseline",
        "clusterId": "clu-000691",
        "observations": {
            "sageMiscRandstateModulePresent": False,
            "randstateClassPresent": False,
            "currentRandstatePresent": False,
            "initialSeedPresent": False,
            "providerSynchronizationPresent": False,
            "contextStateStackPresent": False,
            "publicSetRandomSeedPresent": True,
            "publicRandomPresent": True,
            "publicRandomReturnsBinary64": True,
            "sageOracleRandomReturns31BitInteger": True,
            "currentPublicRandomStreamConflictsWithSage109": True,
        },
        "seededRuntime": seeded,
        "missingModuleRuntime": module_import,
        "receipts": [
            receipt(builtins),
            receipt(random_module),
            receipt(random_test),
            receipt(public_sparse_test),
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    rendered = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    path = HERE / "sagejs-baseline.json"
    if options.check:
        if path.read_text() != rendered:
            raise SystemExit("sagejs-baseline.json is stale")
        return
    path.write_text(rendered)


if __name__ == "__main__":
    main()

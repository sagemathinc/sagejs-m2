#!/usr/bin/env python3
"""Capture the bounded compute-host and disk receipt for clu-005565."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path


def tree_bytes(path: Path) -> int:
    completed = subprocess.run(
        ["du", "-sb", str(path)],
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        check=True,
    )
    return int(completed.stdout.split()[0])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--sage-source", type=Path, required=True)
    parser.add_argument("--sagejs-source", type=Path, required=True)
    parser.add_argument("--evidence-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    disk = shutil.disk_usage(args.evidence_root)
    memory_bytes = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    cpu_model = "unknown"
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            cpu_model = line.split(":", 1)[1].strip()
            break
    paths = {
        "sagePrefix": args.sage_prefix.resolve(),
        "sageSource": args.sage_source.resolve(),
        "sagejsSource": args.sagejs_source.resolve(),
        "evidenceRoot": args.evidence_root.resolve(),
    }
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-compute-host-resource-receipt",
        "clusterId": "clu-005565",
        "host": {
            "hostname": platform.node(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "cpuModel": cpu_model,
            "logicalCpus": os.cpu_count(),
            "memoryBytes": memory_bytes,
        },
        "persistentVolume": {
            "path": str(args.evidence_root.resolve()),
            "totalBytes": disk.total,
            "usedBytes": disk.used,
            "freeBytes": disk.free,
        },
        "treeBytes": {name: tree_bytes(path) for name, path in paths.items()},
        "reproductionEnvelope": {
            "minimumFreeDiskBytes": tree_bytes(paths["sagePrefix"])
            + tree_bytes(paths["sageSource"])
            + 2 * tree_bytes(paths["sagejsSource"])
            + 2_000_000_000,
            "minimumRamBytes": 4_294_967_296,
            "recommendedLogicalCpus": 8,
            "qualification": "The measured probes are low-memory and mostly single-process; the recommendation leaves space for the pinned Sage install, two Sage.js worktrees/builds, native interposer scratch, and generated receipts. The 60-core/235-GiB VM is convenient but not required to reproduce this cluster evidence.",
        },
        "collectorSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

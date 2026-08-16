#!/usr/bin/env python3
"""Capture bounded compute-host resource observations."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
from pathlib import Path


def tree_bytes(root: Path):
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--sage-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    memory = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        key, value = line.split(":", 1)
        if key in {"MemTotal", "MemAvailable"}:
            memory[key] = int(value.strip().split()[0]) * 1024
    disk = shutil.disk_usage(args.output.parent)
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-super-tableau-host-resources",
        "clusterId": "clu-003774",
        "host": {"hostname": platform.node(), "platform": platform.platform(), "logicalCpuCount": os.cpu_count()},
        "memoryBytes": memory,
        "persistentVolume": {"path": str(args.output.parent), "totalBytes": disk.total, "freeBytes": disk.free},
        "sourceTrees": {"sagePrefixBytes": tree_bytes(args.sage_prefix), "sageSourceBytes": tree_bytes(args.sage_source)},
        "reproductionEnvelope": {"minimumFreeDiskBytes": 10_000_000_000, "minimumRamBytes": 2_147_483_648, "recommendedCpuCount": 4, "qualification": "The finite oracle and size-12 benchmark require far less than the capture host; values are conservative reproducibility caps."},
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()

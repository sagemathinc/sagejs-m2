#!/usr/bin/env python3
"""Capture compute-vm platform and provider-free implementation policy."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def memory_bytes() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemTotal:"):
            return int(line.split()[1]) * 1024
    raise RuntimeError("MemTotal missing")


artifact = {
    "schemaVersion": 1,
    "scriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    "observation": {
        "host": platform.node(),
        "os": platform.platform(),
        "architecture": platform.machine(),
        "logicalCpuCount": os.cpu_count(),
        "memoryBytes": memory_bytes(),
        "freeDiskBytes": shutil.disk_usage(".").free,
        "sageRelease": subprocess.check_output([sys.argv[1], "--version"], text=True).strip(),
    },
    "evidenceCoverage": {"linuxX64": "measured", "linuxArm64": "not-run", "windowsX64": "not-run", "macosArm64": "not-run"},
    "implementationPolicy": {
        "padicLayer": "ordinary CPython-parseable Sage.js-owned algorithms over public Integer/QQ boundaries",
        "externalRuntimeDependencies": [],
        "externalProviderFallbacks": [],
        "rawGmpApiDependencies": [],
        "linuxX64": "required",
        "linuxArm64": "required",
        "windowsX64": "required",
        "macosArm64": "required",
        "unimplementedCapability": "deterministic Sage.js capability error without provider probing, process launch, download, or fallback",
    },
}
Path(sys.argv[2]).write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")

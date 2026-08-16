#!/usr/bin/env python3
"""Capture the bounded compute-vm platform and resource envelope."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess


def memory_bytes() -> int:
    values = {}
    for line in open("/proc/meminfo", encoding="utf-8"):
        key, value = line.split(":", 1)
        values[key] = int(value.strip().split()[0]) * 1024
    return values["MemTotal"]


out = {
    "schemaVersion": 1,
    "scriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
    "observation": {
        "host": platform.node(),
        "os": platform.platform(),
        "architecture": platform.machine(),
        "cpuModel": next(line.split(":", 1)[1].strip() for line in open("/proc/cpuinfo", encoding="utf-8") if line.startswith("model name")),
        "logicalCpuCount": os.cpu_count(),
        "memoryBytes": memory_bytes(),
        "freeDiskBytes": shutil.disk_usage(".").free,
        "sageRelease": subprocess.check_output(["/home/user/opt/sage-10.9/bin/sage", "-c", "import sage; print(sage.version.version)"], text=True).strip(),
    },
    "evidenceCoverage": {"linuxX64": "measured", "linuxArm64": "not-run", "windowsX64": "not-run", "macosArm64": "not-run"},
    "implementationPolicy": {
        "implementationAuthority": "Sage.js-owned ordinary-Python algorithms and deterministic repository-owned data; otherwise deterministic capability failure",
        "externalRuntimeDependencies": [],
        "externalProviderFallbacks": [],
        "externalDistributionDependencies": [],
        "linuxX64": "required",
        "linuxArm64": "required",
        "windowsX64": "required",
        "macosArm64": "required",
        "nativeDependenciesAddedByThisEvidence": [],
    },
}
print(json.dumps(out, indent=2, sort_keys=True))

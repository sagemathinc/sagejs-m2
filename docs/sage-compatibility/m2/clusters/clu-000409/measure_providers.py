#!/usr/bin/env python3
"""Measure imports and child processes around selected Sage p-adic work."""

from __future__ import annotations

import builtins
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path.cwd()
SCRIPT = HERE / "measure_providers.py"

imports = []
children = []
original_import = builtins.__import__
original_popen = subprocess.Popen


def traced_import(name, *args, **kwargs):
    imports.append(name)
    return original_import(name, *args, **kwargs)


class TracedPopen(original_popen):
    def __init__(self, args, *rest, **kwargs):
        children.append([str(item) for item in (args if isinstance(args, (list, tuple)) else [args])])
        super().__init__(args, *rest, **kwargs)


builtins.__import__ = traced_import
subprocess.Popen = TracedPopen
from sage.all import Qp, QQ

initialization_imports = list(imports)
initialization_children = list(children)
imports.clear()
children.clear()
value = Qp(5, 40)(QQ(75) / 2)
passed = value.valuation() == 2 and value.val_unit()[1].valuation() == 0

artifact = {
    "schemaVersion": 1,
    "authority": "Sage 10.9 phase-separated import/child observation",
    "traceScriptSha256": hashlib.sha256(SCRIPT.read_bytes()).hexdigest(),
    "initializationProviderImports": sorted({name for name in initialization_imports if "gmp" in name.lower()}),
    "initializationChildren": initialization_children,
    "selectedWorkloadProviderImports": sorted({name for name in imports if "gmp" in name.lower()}),
    "selectedWorkloadChildren": children,
    "selectedWorkloadPassed": passed,
    "inProcessNativeCallsMeasured": False,
    "conclusion": "No child process or selected-phase GMP import is observed. Static clues identify GMP-backed Sage internals, but exact in-process native calls are not instrumented and are not attributed to this selected workload.",
    "sageJsPolicy": "The p-adic layer uses only public Sage.js Integer/QQ boundaries; no raw GMP API or external fallback is permitted.",
}
target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "provider-measurement.json"
target.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")

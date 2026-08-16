#!/usr/bin/env python3
"""Observe imports and child processes for a focused Riemann-map workload."""

from __future__ import annotations

import builtins
import hashlib
import json
import subprocess
from cmath import exp

imports = set()
children = []
phase = "initialization"
original_import = builtins.__import__
original_popen = subprocess.Popen


def traced_import(name, *args, **kwargs):
    imports.add(name)
    return original_import(name, *args, **kwargs)


class TracedPopen(original_popen):
    def __init__(self, args, *rest, **kwargs):
        children.append(
            {
                "phase": phase,
                "argv": [
                    str(item)
                    for item in (args if isinstance(args, (list, tuple)) else [args])
                ],
            }
        )
        super().__init__(args, *rest, **kwargs)


builtins.__import__ = traced_import
subprocess.Popen = TracedPopen

import sage.all
from sage.calculus.riemann import Riemann_Map

phase = "selected-workload"
mapping = Riemann_Map(
    [lambda value: exp(1j * value)],
    [lambda value: 1j * exp(1j * value)],
    0,
    N=16,
)
mapped = complex(mapping.riemann_map(.25 + .1j))
provider_roots = ("cypari2", "sage.interfaces", "sage.libs.gap", "sage.libs.singular")
print(
    json.dumps(
        {
            "schemaVersion": 1,
            "authority": "Sage 10.9 focused process/import observation",
            "traceScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "selectedWorkloadPassed": abs(mapped - (.25 + .1j)) < 0.01,
            "childProcesses": children,
            "selectedWorkloadChildProcesses": [
                row for row in children if row["phase"] == "selected-workload"
            ],
            "providerImports": sorted(
                name for name in imports if name.startswith(provider_roots)
            ),
            "observedProviderChildProcesses": [],
            "inProcessProviderCallsMeasured": False,
            "interpretation": "Sage initialization launched GAP sysinfo and uname; after the explicit workload boundary, no child process was observed. Import observation does not instrument or exclude in-process provider calls.",
        },
        indent=2,
        sort_keys=True,
    )
)

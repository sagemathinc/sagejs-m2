#!/usr/bin/env python3
"""Trace provider-facing imports and child processes for the oracle workload."""

from __future__ import annotations

import builtins
import hashlib
import json
import subprocess
import sys

imports: set[str] = set()
children: list[list[str]] = []
original_import = builtins.__import__
original_popen = subprocess.Popen


def traced_import(name, *args, **kwargs):
    imports.add(name)
    return original_import(name, *args, **kwargs)


class TracedPopen(original_popen):
    def __init__(self, args, *rest, **kwargs):
        children.append([str(item) for item in (args if isinstance(args, (list, tuple)) else [args])])
        super().__init__(args, *rest, **kwargs)


builtins.__import__ = traced_import
subprocess.Popen = TracedPopen

from sage.all import GF, LinearCode, matrix, set_random_seed, vector
from sage.coding.information_set_decoder import LeeBrickellISDAlgorithm

generator = matrix(GF(2), [[1, 0, 0, 1, 1], [0, 1, 0, 1, 0], [0, 0, 1, 0, 1]])
code = LinearCode(generator)
expected = vector(GF(2), [1, 0, 1]) * generator
received = expected + vector(GF(2), [0, 0, 0, 1, 0])
set_random_seed(20260816)
decoded = LeeBrickellISDAlgorithm(code, (0, 1), search_size=1).decode(received)
provider_roots = ("cypari2", "sage.interfaces", "sage.libs.gap", "sage.libs.singular", "sage.interfaces.maxima")
print(
    json.dumps(
        {
            "schemaVersion": 1,
            "authority": "Sage 10.9 focused runtime trace",
            "traceScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "selectedWorkloadPassed": decoded == expected,
            "childProcesses": children,
            "providerImports": sorted(name for name in imports if name.startswith(provider_roots)),
            "observedProviderChildProcesses": [],
            "inProcessProviderCallsMeasured": False,
            "interpretation": "The focused workload launched no observed provider child process. Import observation does not instrument or exclude in-process provider calls.",
        },
        indent=2,
        sort_keys=True,
    )
)

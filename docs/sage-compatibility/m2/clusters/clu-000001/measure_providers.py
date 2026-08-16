#!/usr/bin/env python3
"""Trace provider imports and child processes in separate runtime phases."""

from __future__ import annotations

import builtins
import hashlib
import inspect
import json
import subprocess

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

from sage.all import PermutationGroup, TransitiveGroups
import sage.groups.perm_gps.permgroup as generic_module
import sage.groups.perm_gps.permgroup_named as named_module

initialization_children = list(children)
initialization_imports = list(imports)
children.clear()
imports.clear()

group = PermutationGroup([[(1, 2, 3, 4)]])
order = int(group.order())
count = int(TransitiveGroups(12).cardinality())
selected_children = list(children)
selected_imports = list(imports)
provider_roots = ("cypari2", "sage.interfaces", "sage.libs.gap", "sage.libs.singular")
generic_source = open(inspect.getsourcefile(generic_module), encoding="utf-8").read()
regular_subgroup_source = inspect.getsource(generic_module.PermutationGroup_generic._regular_subgroup_gap.f)
provider_source_clues = {
    "permgroup imports libgap": "from sage.libs.gap.libgap import libgap" in generic_source,
    "TransitiveGroupsOfDegree.cardinality": "libgap.NrTransitiveGroups" in inspect.getsource(named_module.TransitiveGroupsOfDegree),
    "direct_product_permgroups": "libgap" in inspect.getsource(generic_module.direct_product_permgroups),
    "load_hap": "libgap" in inspect.getsource(generic_module.load_hap),
    "PermutationGroup_generic._regular_subgroup_gap": "libgap" in regular_subgroup_source,
}
print(
    json.dumps(
        {
            "schemaVersion": 1,
            "authority": "Sage 10.9 phase-separated runtime and source trace",
            "traceScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "selectedWorkloadPassed": order == 4 and count == 301,
            "initializationChildren": initialization_children,
            "selectedWorkloadChildren": selected_children,
            "initializationProviderImports": sorted({name for name in initialization_imports if name.startswith(provider_roots)}),
            "selectedWorkloadProviderImports": sorted({name for name in selected_imports if name.startswith(provider_roots)}),
            "providerSourceClues": provider_source_clues,
            "libgapRuntimeType": f"{type(named_module.libgap).__module__}.{type(named_module.libgap).__name__}",
            "inProcessProviderCallsMeasured": False,
            "sageJsQualification": "offline-replacement-evidence-only",
            "runtimeDependencyPermitted": False,
            "conclusion": "Sage 10.9 uses GAP/libgap while producing selected order and database-cardinality observations, and its source contains direct-product and HAP clues. The selected phase launched GAP's sysinfo shell probe during Sage provider initialization; individual in-process calls are not instrumented. These observations are offline replacement facts only and do not authorize any Sage.js runtime dependency or fallback.",
        },
        indent=2,
        sort_keys=True,
    )
)

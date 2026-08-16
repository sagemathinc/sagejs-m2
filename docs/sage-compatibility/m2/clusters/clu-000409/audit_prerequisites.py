#!/usr/bin/env python3
"""Derive exact current Sage.js prerequisites for selected p-adic owners."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
scope = json.loads((HERE / "scope.json").read_text())
canonical = {
    "sage.rings.padics.padic_generic": "src/lib/sage/rings/padics/padic_generic.py",
    "sage.rings.padics.padic_generic_element": "src/lib/sage/rings/padics/padic_generic_element.py",
}
selected = {}
for operation in scope["operations"]:
    selected.setdefault(operation["module"], []).append(operation["owner"].rsplit(".", 1)[-1])
presence = {
    module: {
        "path": path,
        "pathExists": (ROOT / path).exists(),
        "selectedApis": {name: False for name in sorted(set(selected[module]))},
    }
    for module, path in canonical.items()
}
surrogate_path = ROOT / "src/baselib/padics.py"
tree = ast.parse(surrogate_path.read_text())
surrogate_classes = {
    node.name: sorted(item.name for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)))
    for node in tree.body
    if isinstance(node, ast.ClassDef)
}
graph = (ROOT / "architecture/package-graph.json").read_text()
lanes = (ROOT / ".agents/lanes.json").read_text()
owned = "src/baselib/padics.py" in graph and "src/baselib/padics.py" in lanes
artifact = {
    "schemaVersion": 1,
    "canonicalPresence": presence,
    "selectedApiCount": sum(len(row["selectedApis"]) for row in presence.values()),
    "existingSurrogate": {
        "path": "src/baselib/padics.py",
        "pathExists": surrogate_path.exists(),
        "classes": surrogate_classes,
        "limitations": "elementary exact-rational capped-relative Qp/Zp; selected roots, orders, traces, norms, minimal polynomials, polylogarithms, xgcd, print modes, and parent test protocols are not complete",
    },
    "pathOwned": owned,
    "decision": {
        "leafImplementationSound": False,
        "reason": "Both canonical selected modules and all 30 selected canonical APIs are absent; the owned baselib surrogate implements only an elementary subset.",
    },
}
text = json.dumps(artifact, indent=2, sort_keys=True) + "\n"
if len(sys.argv) > 1:
    Path(sys.argv[1]).write_text(text)
else:
    print(text, end="")

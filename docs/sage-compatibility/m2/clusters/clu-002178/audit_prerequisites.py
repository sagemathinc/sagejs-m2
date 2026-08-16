#!/usr/bin/env python3
"""Derive whether clu-002178 is a sound portable leaf in Sage.js."""

from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[5]
required = [
    "src/lib/sage/calculus/riemann.py",
    "src/lib/sage/calculus/interpolation.py",
    "src/lib/sage/calculus/integration.py",
    "src/lib/sage/plot/complex_plot.py",
    "src/lib/sage/plot/graphics.py",
]
present = [path for path in required if (REPO / path).exists()]
source = "\n".join(path.read_text(errors="ignore") for path in (REPO / "src").rglob("*.py"))
symbols = {name: name in source for name in ("Riemann_Map", "ComplexPlot", "numerical_integral", "spline")}
graph = (REPO / "architecture/package-graph.json").read_text()
lanes = (REPO / ".agents/lanes.json").read_text()
package_owned = "src/lib/sage/calculus/riemann" in graph
lane_owned = "src/lib/sage/calculus/riemann" in lanes
leaf_sound = len(present) == len(required) and all(symbols.values()) and package_owned and lane_owned
print(json.dumps({"schemaVersion": 1, "requiredCanonicalPaths": required,
                  "presentRequiredCanonicalPaths": present,
                  "missingRequiredCanonicalPaths": [path for path in required if path not in present],
                  "requiredFoundationSymbols": symbols,
                  "packageGraphOwnsRiemann": package_owned, "laneRegistryOwnsRiemann": lane_owned,
                  "availableArrayFoundation": (REPO / "src/baselib/containers.py").exists(),
                  "decision": {"leafImplementationSound": leaf_sound,
                               "reason": "ready" if leaf_sound else "The selected Cython/Numpy surface requires absent numerical integration, spline, plotting, canonical calculus publication, and a reviewed portable dense-array contract."}},
                 indent=2, sort_keys=True))

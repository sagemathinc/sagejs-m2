#!/usr/bin/env python3
"""Audit whether clu-002001 is a sound leaf in the current Sage.js graph."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]

required = [
    "src/lib/sage/coding/information_set_decoder.py",
    "src/lib/sage/coding/decoder.py",
    "src/lib/sage/coding/linear_code.py",
    "src/lib/sage/coding/__init__.py",
]
symbols = {
    "Decoder": "class Decoder",
    "LinearCode": "class LinearCode",
    "DecodingError": "class DecodingError",
}
source_text = "\n".join(
    path.read_text(errors="ignore")
    for path in (ROOT / "src").rglob("*.py")
    if path.is_file()
)
package_graph = json.loads((ROOT / "architecture/package-graph.json").read_text())
serialized_graph = json.dumps(package_graph)
present = [path for path in required if (ROOT / path).exists()]
foundation = {name: needle in source_text for name, needle in symbols.items()}
package_owned = "src/lib/sage/coding" in serialized_graph
lane_owned = "src/lib/sage/coding" in (ROOT / ".agents/lanes.json").read_text()
leaf_sound = len(present) == len(required) and all(foundation.values()) and package_owned and lane_owned
print(
    json.dumps(
        {
            "schemaVersion": 1,
            "requiredCanonicalPaths": required,
            "presentRequiredCanonicalPaths": present,
            "missingRequiredCanonicalPaths": [path for path in required if path not in present],
            "requiredFoundationSymbols": foundation,
            "packageGraphOwnsSageCoding": package_owned,
            "laneRegistryOwnsSageCoding": lane_owned,
            "availableMatrixFoundation": (ROOT / "src/baselib/matrix.py").exists(),
            "availableFiniteFieldFoundation": (ROOT / "src/baselib/finite_fields.py").exists(),
            "decision": {
                "leafImplementationSound": leaf_sound,
                "reason": "ready" if leaf_sound else "The decoder algorithm depends on absent linear-code parents, decoder protocol, ambient vector/code membership semantics, and an unowned sage.coding package boundary.",
            },
        },
        indent=2,
        sort_keys=True,
    )
)

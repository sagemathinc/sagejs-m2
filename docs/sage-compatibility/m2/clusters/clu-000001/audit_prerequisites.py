#!/usr/bin/env python3
"""Derive the currently absent selected permutation-group prerequisites."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
paths = [
    "src/lib/sage/groups/perm_gps/permgroup.py",
    "src/lib/sage/groups/perm_gps/permgroup_named.py",
    "src/lib/sage/groups/perm_gps/permgroup_element.py",
    "src/lib/sage/groups/perm_gps/algorithms.py",
    "src/lib/sage/groups/perm_gps/transitive_group_data.py",
]
present = [path for path in paths if (ROOT / path).exists()]
graph = (ROOT / "architecture/package-graph.json").read_text()
lanes = (ROOT / ".agents/lanes.json").read_text()
owned = "src/lib/sage/groups/perm_gps" in graph and "src/lib/sage/groups/perm_gps" in lanes
print(
    json.dumps(
        {
            "schemaVersion": 1,
            "requiredPaths": paths,
            "presentPaths": present,
            "missingPaths": [path for path in paths if path not in present],
            "permutationGroupsOwned": owned,
            "decision": {
                "leafImplementationSound": len(present) == len(paths) and owned,
                "reason": "ready" if len(present) == len(paths) and owned else "Permutation elements, group parents/actions, Sage.js-owned algorithms/catalog data, and package ownership are absent.",
            },
        },
        indent=2,
        sort_keys=True,
    )
)

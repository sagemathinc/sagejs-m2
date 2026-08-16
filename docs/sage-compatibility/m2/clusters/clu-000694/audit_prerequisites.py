#!/usr/bin/env python3
"""Derive current topology prerequisites."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[5]
paths=["src/lib/sage/topology/moment_angle_complex.py","src/lib/sage/topology/simplicial_complex.py","src/lib/sage/topology/cubical_complex.py","src/lib/sage/homology/homology_group.py"]
present=[p for p in paths if (ROOT/p).exists()]; graph=(ROOT/"architecture/package-graph.json").read_text(); lanes=(ROOT/".agents/lanes.json").read_text(); owned="src/lib/sage/topology" in graph and "src/lib/sage/topology" in lanes
print(json.dumps({"schemaVersion":1,"requiredPaths":paths,"presentPaths":present,"missingPaths":[p for p in paths if p not in present],"topologyOwned":owned,"decision":{"leafImplementationSound":len(present)==len(paths) and owned,"reason":"ready" if len(present)==len(paths) and owned else "Simplicial, cubical, homology, and owned topology foundations are absent."}},indent=2,sort_keys=True))

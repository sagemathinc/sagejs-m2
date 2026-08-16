#!/usr/bin/env python3
"""Capture the complete selected Sage 10.9 ribbon-graph semantics."""

from __future__ import annotations

import ctypes
import hashlib
import inspect
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path
from typing import Any

import sage.all
from sage.geometry.ribbon_graph import RibbonGraph, bipartite_ribbon_graph, make_ribbon
from sage.groups.perm_gps.constructor import PermutationGroupElement


def trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def facts(graph: RibbonGraph) -> dict[str, Any]:
    return {
        "repr": repr(graph),
        "sigma": repr(graph.sigma()),
        "rho": repr(graph.rho()),
        "mu": int(graph.mu()),
        "genus": int(graph.genus()),
        "numberBoundaries": int(graph.number_boundaries()),
        "boundary": graph.boundary(),
        "homologyBasis": graph.homology_basis(),
    }


def main() -> int:
    started = time.perf_counter_ns()
    trace_token()
    sigma = PermutationGroupElement("(1,2,3)(4,5,6)(7,8,9)(10,11,12)(13,14,15)(16,17,18,19)")
    rho = PermutationGroupElement("(1,16)(2,13)(3,10)(4,17)(5,14)(6,11)(7,18)(8,15)(9,12)(19,20)")
    base = RibbonGraph(sigma, rho)
    contracted = base.contract_edge(9)
    extruded = base.extrude_edge(0, 0, 2)
    reduced = base.reduced()
    generic = make_ribbon(1, 3).make_generic()
    nonnormalized = RibbonGraph(
        PermutationGroupElement("(5,10,12)(30,34,78)"),
        PermutationGroupElement("(5,30)(10,34)(12,78)"),
    )
    normalized = nonnormalized.normalize()
    constructed = make_ribbon(3, 4)
    bipartite = bipartite_ribbon_graph(sage.all.Integer(4), sage.all.Integer(7))
    cases = {
        "RibbonGraph": {**facts(base), "uniqueConstruction": base is RibbonGraph(sigma, rho)},
        "sigma": repr(base.sigma()),
        "rho": repr(base.rho()),
        "mu": int(base.mu()),
        "genus": int(base.genus()),
        "number_boundaries": int(base.number_boundaries()),
        "boundary": base.boundary(),
        "homology_basis": base.homology_basis(),
        "contract_edge": facts(contracted),
        "extrude_edge": facts(extruded),
        "reduced": facts(reduced),
        "make_generic": facts(generic),
        "normalize": facts(normalized),
        "make_ribbon": facts(constructed),
        "bipartite_ribbon_graph": facts(bipartite),
    }
    selected = [
        RibbonGraph,
        RibbonGraph.boundary,
        RibbonGraph.contract_edge,
        RibbonGraph.extrude_edge,
        RibbonGraph.genus,
        RibbonGraph.homology_basis,
        RibbonGraph.make_generic,
        RibbonGraph.mu,
        RibbonGraph.normalize,
        RibbonGraph.number_boundaries,
        RibbonGraph.reduced,
        RibbonGraph.rho,
        RibbonGraph.sigma,
        bipartite_ribbon_graph,
        make_ribbon,
    ]
    surface = {}
    for value in selected:
        name = value.__name__
        try:
            signature = str(inspect.signature(value))
            source = inspect.getsource(value)
        except (TypeError, ValueError, OSError):
            signature = "cached-method-descriptor"
            source = ""
        surface[name] = {
            "module": getattr(value, "__module__", "sage.geometry.ribbon_graph"),
            "qualname": getattr(value, "__qualname__", f"RibbonGraph.{name}"),
            "signature": signature,
            "sourceLines": len(source.splitlines()),
            "sourceSha256": hashlib.sha256(source.encode()).hexdigest(),
        }
    invariants = {
        "all15OperationsCovered": len(surface) == len(cases) == 15,
        "uniqueConstruction": cases["RibbonGraph"]["uniqueConstruction"],
        "eulerFormula": base.mu() == 2 * base.genus() + base.number_boundaries() - 1,
        "reductionPreservesTopology": (reduced.genus(), reduced.number_boundaries()) == (base.genus(), base.number_boundaries()),
        "contractionPreservesTopology": (contracted.genus(), contracted.number_boundaries()) == (base.genus(), base.number_boundaries()),
        "extrusionPreservesTopology": (extruded.genus(), extruded.number_boundaries()) == (base.genus(), base.number_boundaries()),
        "genericPreservesRequestedTopology": (generic.genus(), generic.number_boundaries()) == (1, 3),
        "normalizationPreservesTopology": (normalized.genus(), normalized.number_boundaries()) == (nonnormalized.genus(), nonnormalized.number_boundaries()),
        "homologyRankEqualsMu": len(base.homology_basis()) == base.mu(),
        "bipartiteFormula": bipartite.number_boundaries() == 1 and bipartite.genus() == 9,
    }
    if not all(invariants.values()):
        raise RuntimeError(invariants)
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-oracle",
        "clusterId": "clu-001054",
        "target": {"sageVersion": sage.all.version(), "python": platform.python_version()},
        "source": {"path": "src/sage/geometry/ribbon_graph.py", "sha256": "c5ea2523d1232148e5674835df6dfc2ef1755b71ae1516564e941753a0e0847e"},
        "surface": surface,
        "cases": cases,
        "caseDigest": digest(cases),
        "invariants": invariants,
        "telemetry": {"wallNanoseconds": time.perf_counter_ns() - started, "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
    }
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("sage-10.9-oracle.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

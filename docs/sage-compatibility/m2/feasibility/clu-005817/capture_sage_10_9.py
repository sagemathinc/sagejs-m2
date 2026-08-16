#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 graph-generator semantics for ``clu-005817``."""

from __future__ import annotations

import hashlib
import inspect
import json
import ctypes
import os
import platform
import resource
import sys
import time
from pathlib import Path
from typing import Any

import sage.all
from sage.combinat.binary_tree import BinaryTrees
from sage.graphs.generators.basic import BullGraph, ButterflyGraph
from sage.graphs.generators.chessboard import BishopGraph, ChessboardGraphGenerator
from sage.graphs.generators.classical_geometries import (
    AffineOrthogonalPolarGraph,
    AhrensSzekeresGeneralizedQuadrangleGraph,
)
from sage.graphs.generators.families import (
    AztecDiamondGraph,
    BarbellGraph,
    BiwheelGraph,
    BubbleSortGraph,
    CaiFurerImmermanGraph,
    chang_graphs,
)
from sage.graphs.generators.random import blossoming_contour
from sage.graphs.generators.smallgraphs import (
    Balaban10Cage,
    Balaban11Cage,
    BidiakisCube,
    BiggsSmithGraph,
    BlanusaFirstSnarkGraph,
    BlanusaSecondSnarkGraph,
    BrinkmannGraph,
    BrouwerHaemersGraph,
    BuckyBall,
    CameronGraph,
    Cell120,
    Cell600,
)
from sage.graphs.generators.trees import BalancedTree, Caterpillar
from sage.graphs.generators.world_map import AfricaMap


def digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode()).hexdigest()


def trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def graph_case(graph: Any) -> dict[str, Any]:
    vertices = sorted((repr(v) for v in graph.vertex_iterator()))
    edges = sorted(
        (min(repr(u), repr(v)), max(repr(u), repr(v)), repr(label))
        for u, v, label in graph.edge_iterator(labels=True)
    )
    degrees = sorted(int(value) for value in graph.degree())
    return {
        "order": int(graph.order()),
        "size": int(graph.size()),
        "degreeSequence": degrees,
        "connected": bool(graph.is_connected()),
        "components": int(graph.connected_components_number()),
        "loops": bool(graph.has_loops()),
        "multipleEdges": bool(graph.has_multiple_edges()),
        "vertexDigest": digest(vertices),
        "edgeDigest": digest(edges),
        "name": graph.name(),
    }


def source_info(function: Any) -> dict[str, Any]:
    try:
        source = inspect.getsource(function)
        globals_used = sorted(inspect.getclosurevars(function).globals)
    except (OSError, TypeError):
        source = ""
        globals_used = []
    return {
        "sourceLines": len(source.splitlines()),
        "sourceSha256": hashlib.sha256(source.encode()).hexdigest(),
        "referencedGlobals": globals_used,
    }


def main() -> int:
    started = time.perf_counter_ns()
    trace_token()
    constructors = {
        "AffineOrthogonalPolarGraph": lambda: AffineOrthogonalPolarGraph(4, 3, "+"),
        "AfricaMap": lambda: AfricaMap(),
        "AhrensSzekeresGeneralizedQuadrangleGraph": lambda: AhrensSzekeresGeneralizedQuadrangleGraph(3),
        "AztecDiamondGraph": lambda: AztecDiamondGraph(4),
        "Balaban10Cage": Balaban10Cage,
        "Balaban11Cage": Balaban11Cage,
        "BalancedTree": lambda: BalancedTree(3, 4),
        "BarbellGraph": lambda: BarbellGraph(5, 3),
        "BidiakisCube": BidiakisCube,
        "BiggsSmithGraph": BiggsSmithGraph,
        "BishopGraph": lambda: BishopGraph([4, 5]),
        "BiwheelGraph": lambda: BiwheelGraph(9),
        "BlanusaFirstSnarkGraph": BlanusaFirstSnarkGraph,
        "BlanusaSecondSnarkGraph": BlanusaSecondSnarkGraph,
        "BrinkmannGraph": BrinkmannGraph,
        "BrouwerHaemersGraph": BrouwerHaemersGraph,
        "BuckyBall": BuckyBall,
        "BubbleSortGraph": lambda: BubbleSortGraph(5),
        "BullGraph": BullGraph,
        "ButterflyGraph": ButterflyGraph,
        "CameronGraph": CameronGraph,
        "Caterpillar": lambda: Caterpillar([2, 0, 3, 1]),
        "Cell120": Cell120,
        "Cell600": Cell600,
    }
    cases = {name: graph_case(make()) for name, make in constructors.items()}
    cfi_graph, cfi_partition = CaiFurerImmermanGraph(BullGraph(), twisted=True)
    cases["CaiFurerImmermanGraph"] = {
        **graph_case(cfi_graph),
        "partitionBlockSizes": sorted(len(block) for block in cfi_partition),
        "partitionDigest": digest([[repr(value) for value in block] for block in cfi_partition]),
    }
    chess_graph, chess_positions = ChessboardGraphGenerator([4, 5])
    cases["ChessboardGraphGenerator"] = {
        **graph_case(chess_graph),
        "positionCount": len(chess_positions),
        "positionDigest": digest(chess_positions),
    }
    changes = chang_graphs()
    cases["chang_graphs"] = {
        "count": len(changes),
        "graphs": [graph_case(graph) for graph in changes],
        "pairwiseNonisomorphic": all(
            not changes[i].is_isomorphic(changes[j])
            for i in range(len(changes))
            for j in range(i)
        ),
    }
    tree = BinaryTrees(4).an_element()
    contour = blossoming_contour(tree, shift=7, seed=20260816)
    cases["blossoming_contour"] = {
        "length": len(contour),
        "word": contour,
        "buds": contour.count(("x",)),
        "leaves": contour.count(("xb",)),
        "digest": digest(contour),
    }
    names = {
        "basic": [BullGraph, ButterflyGraph],
        "chessboard": [BishopGraph, ChessboardGraphGenerator],
        "classical_geometries": [AffineOrthogonalPolarGraph, AhrensSzekeresGeneralizedQuadrangleGraph],
        "families": [AztecDiamondGraph, BalancedTree, BarbellGraph, BiwheelGraph, BubbleSortGraph, CaiFurerImmermanGraph, chang_graphs],
        "random": [blossoming_contour],
        "smallgraphs": [Balaban10Cage, Balaban11Cage, BidiakisCube, BiggsSmithGraph, BlanusaFirstSnarkGraph, BlanusaSecondSnarkGraph, BrinkmannGraph, BrouwerHaemersGraph, BuckyBall, CameronGraph, Cell120, Cell600],
        "trees": [Caterpillar],
        "world_map": [AfricaMap],
    }
    surface = {
        function.__name__: {
            "module": function.__module__,
            "qualname": function.__qualname__,
            "signature": str(inspect.signature(function)),
            **source_info(function),
        }
        for functions in names.values()
        for function in functions
    }
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-oracle",
        "clusterId": "clu-005817",
        "target": {"sageVersion": sage.all.version(), "python": platform.python_version()},
        "surface": surface,
        "cases": cases,
        "invariants": {
            "all28SymbolsCovered": len(surface) == len(cases) == 28,
            "all27GraphResultsSimple": all(
                not row.get("loops", False) and not row.get("multipleEdges", False)
                for key, row in cases.items()
                if key not in {"chang_graphs", "blossoming_contour"}
            ) and all(not row["loops"] and not row["multipleEdges"] for row in cases["chang_graphs"]["graphs"]),
            "allGraphResultsNonempty": all(
                row.get("order", 1) > 0
                for key, row in cases.items()
                if key not in {"chang_graphs", "blossoming_contour"}
            ) and all(row["order"] > 0 for row in cases["chang_graphs"]["graphs"]),
            "changGraphsDistinct": cases["chang_graphs"]["pairwiseNonisomorphic"],
            "contourCounts": cases["blossoming_contour"]["buds"] == 3
            and cases["blossoming_contour"]["leaves"] == 5,
        },
        "telemetry": {
            "wallNanoseconds": time.perf_counter_ns() - started,
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    }
    if not all(result["invariants"].values()):
        raise RuntimeError(result["invariants"])
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("sage-10.9-oracle.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True, default=str) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

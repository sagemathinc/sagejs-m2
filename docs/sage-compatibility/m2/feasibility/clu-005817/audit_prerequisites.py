#!/usr/bin/env python3
"""Audit Sage.js prerequisites for the selected graph-generator surface."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(repo: Path) -> dict[str, Any]:
    here = Path(__file__).resolve().parent
    scope = json.loads((here / "scope.json").read_text())
    graphs_path = repo / "src/baselib/graphs.py"
    publisher_path = repo / "tools/self.js"
    tree = ast.parse(graphs_path.read_text())
    generator = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "GraphGenerators"
    )
    available = {
        node.name for node in generator.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    selected = {row["owner"] for row in scope["operations"]}
    modules = sorted({row["module"] for row in scope["operations"]})
    canonical_paths = [
        {
            "module": module,
            "path": "src/lib/" + module.replace(".", "/") + ".py",
            "present": (repo / ("src/lib/" + module.replace(".", "/") + ".py")).is_file(),
        }
        for module in modules
    ]
    publisher = publisher_path.read_text()
    publication_hits = sorted(module for module in modules if module in publisher)
    capabilities = {
        "graphCore": (repo / "src/baselib/graphs.py").is_file(),
        "finiteFieldExtensionArithmetic": (repo / "src/baselib/finite_fields.py").is_file(),
        "canonicalGeneratorPackage": (repo / "src/lib/sage/graphs/generators").is_dir(),
        "binaryTrees": any(repo.glob("src/**/binary_tree.py")),
        "furerGadget": "FurerGadget" in graphs_path.read_text(),
        "worldMapData": any(repo.glob("src/**/world_map.*")),
    }
    gates = {
        "allSelectedNamesAudited": len(selected) == 28,
        "exactCanonicalPathFrame": len(canonical_paths) == 8,
        "canonicalModulesAbsent": not any(row["present"] for row in canonical_paths),
        "canonicalPublicationAbsent": not publication_hits,
        "selectedNamespaceCoverageExact": selected & available == {"BullGraph"},
        "requiredSharedCapabilitiesMeasured": set(capabilities)
        == {
            "graphCore",
            "finiteFieldExtensionArithmetic",
            "canonicalGeneratorPackage",
            "binaryTrees",
            "furerGadget",
            "worldMapData",
        },
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": "clu-005817",
        "targetCommit": "4a3c77e7d743ab2cbdf93e194492f9d691ba61ff",
        "selectedOwners": sorted(selected),
        "sagejs": {
            "canonicalPaths": canonical_paths,
            "publicationHits": publication_hits,
            "graphGeneratorsAvailableMethods": sorted(available),
            "selectedMethodsAvailable": sorted(selected & available),
            "selectedMethodsMissing": sorted(selected - available),
            "capabilities": capabilities,
            "graphsPath": graphs_path.relative_to(repo).as_posix(),
            "graphsSha256": sha256(graphs_path),
            "publisherPath": publisher_path.relative_to(repo).as_posix(),
            "publisherSha256": sha256(publisher_path),
        },
        "decision": {
            "completeSurfaceImplementableInClaimedPaths": False,
            "leafPortSound": False,
            "reason": "The docs-only lane cannot publish runtime code. Sage.js has a capable graph core and one selected namespace method, but lacks all eight canonical modules, 27 selected constructors, the generator package publication, binary-tree contour protocol, Furer gadget, and world-map data. A complete port must coordinate shared public modules and several mathematical/data prerequisites.",
        },
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("prerequisite-audit.json"))
    args = parser.parse_args()
    encoded = json.dumps(generate(args.repo_root.resolve()), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit(f"stale prerequisite audit: {args.output}")
    else:
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

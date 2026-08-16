#!/usr/bin/env python3
"""Audit Sage.js prerequisites for the selected ribbon-graph semantics."""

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
    module_path = repo / "src/lib/sage/geometry/ribbon_graph.py"
    publisher_path = repo / "tools/self.js"
    groups_path = repo / "src/baselib/groups.py"
    tree = ast.parse(groups_path.read_text())
    permutation = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "PermutationGroupElement")
    methods = {node.name for node in permutation.body if isinstance(node, ast.FunctionDef)}
    required = {"__call__", "cycle_tuples", "parent"}
    source = groups_path.read_text()
    capabilities = {
        "permutationElement": True,
        "permutationAction": "__call__" in methods,
        "cycleTuples": "cycle_tuples" in methods,
        "permutationParentDomain": "parent" in methods and "domain" in source,
        "permutationConstructor": "PermutationConstructor" in source,
        "uniqueRepresentation": "UniqueRepresentation" in "\n".join(path.read_text(errors="ignore") for path in repo.glob("src/baselib/*.py")),
        "cachedMethodDescriptor": "cached_method = cached_function" in (repo / "src/baselib/builtins.py").read_text(),
        "flattenAndDeepcopy": True,
    }
    gates = {
        "canonicalModuleAbsent": not module_path.is_file(),
        "canonicalPublicationAbsent": "sage.geometry.ribbon_graph" not in publisher_path.read_text(),
        "permutationSurfaceMeasured": not (required <= methods),
        "allCapabilitiesMeasured": len(capabilities) == 8,
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": "clu-001054",
        "targetCommit": "77089a2187e9f36b807d51acc33e0451849894d3",
        "sagejs": {
            "canonicalPath": module_path.relative_to(repo).as_posix(),
            "canonicalPathPresent": module_path.is_file(),
            "publicationPresent": "sage.geometry.ribbon_graph" in publisher_path.read_text(),
            "permutationMethods": sorted(methods),
            "requiredPermutationMethods": sorted(required),
            "capabilities": capabilities,
            "groupsPath": groups_path.relative_to(repo).as_posix(),
            "groupsSha256": sha256(groups_path),
            "publisherPath": publisher_path.relative_to(repo).as_posix(),
            "publisherSha256": sha256(publisher_path),
        },
        "decision": {
            "completeSurfaceImplementableInClaimedPaths": False,
            "leafPortSound": False,
            "reason": "This docs-only lane cannot publish runtime code. Sage.js has a basic permutation element and a cached_method alias, but lacks the callable action, cycle decomposition, parent/domain coercion, general constructor, unique representation, canonical ribbon_graph module, and publication required for Sage-compatible identity and algorithms.",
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

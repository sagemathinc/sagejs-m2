#!/usr/bin/env python3
"""Audit Sage.js prerequisites for the selected Expression method surface."""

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
    observation = json.loads((here / "sagejs-prerequisite-observation.json").read_text())
    symbolic_path = repo / "src/baselib/symbolic.py"
    publisher_path = repo / "tools/self.js"
    package_path = repo / "package.json"
    tree = ast.parse(symbolic_path.read_text())
    expression = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Expression"
    )
    methods = {
        node.name for node in expression.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    globals_ = {
        node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    selected = {row["publicName"].rsplit(".", 1)[-1] for row in scope["operations"]}
    same_name_methods = selected & methods
    nearby_globals = selected & globals_
    canonical_path = repo / "src/lib/sage/symbolic/expression.py"
    publisher = publisher_path.read_text()
    dependencies = json.loads(package_path.read_text())["dependencies"]
    capabilities = {
        "symbolicExpressionCore": symbolic_path.is_file(),
        "cortexComputeEnginePinned": dependencies.get("@cortex-js/compute-engine") == "0.98.0",
        "canonicalExpressionModule": canonical_path.is_file(),
        "nativePynacGinacBinding": any(repo.glob("src/**/*pynac*")) or any(repo.glob("src/**/*ginac*")),
        "maximaProcessAdapter": "class MaximaInterface" in symbolic_path.read_text(),
    }
    gates = {
        "allSelectedNamesAudited": len(selected) == 27,
        "canonicalPathAbsent": not canonical_path.is_file(),
        "canonicalPublicationAbsent": "sage.symbolic.expression" not in publisher,
        "sameNameMethodPresenceBound": same_name_methods == {"simplify"},
        "sameNameMethodSemanticMismatchBound": observation["method"] == "simplify"
        and observation["exactSemanticMatch"] is False
        and observation["sageOutcome"]["repr"] == "cos(x)^2 + sin(x)^2"
        and observation["sageJsOutcome"]["repr"] == "1",
        "nearbyGlobalCoverageBound": nearby_globals == {"log", "solve", "tanh"},
        "requiredCapabilitiesMeasured": set(capabilities)
        == {
            "symbolicExpressionCore",
            "cortexComputeEnginePinned",
            "canonicalExpressionModule",
            "nativePynacGinacBinding",
            "maximaProcessAdapter",
        },
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": "clu-000260",
        "targetBaseCommit": "b5629189bf2082d955358fdb7ff551cabad96176",
        "selectedMethods": sorted(selected),
        "sagejs": {
            "canonicalPath": canonical_path.relative_to(repo).as_posix(),
            "canonicalPathPresent": canonical_path.is_file(),
            "publicationPresent": "sage.symbolic.expression" in publisher,
            "expressionMethods": sorted(methods),
            "sameNameSelectedMethods": sorted(same_name_methods),
            "sameNameMethodSemanticObservation": observation,
            "missingSelectedMethods": sorted(selected - methods),
            "nearbySameNameGlobals": sorted(nearby_globals),
            "nearbyNamesAreNotMethodCompatibility": True,
            "capabilities": capabilities,
            "symbolicPath": symbolic_path.relative_to(repo).as_posix(),
            "symbolicSha256": sha256(symbolic_path),
            "publisherPath": publisher_path.relative_to(repo).as_posix(),
            "publisherSha256": sha256(publisher_path),
            "packagePath": package_path.relative_to(repo).as_posix(),
            "packageSha256": sha256(package_path),
        },
        "decision": {
            "completeSurfaceImplementableInClaimedPaths": False,
            "leafPortSound": False,
            "reason": "The docs-only lane cannot publish runtime code. At the base commit, Sage.js has a capable Cortex-backed Expression core and simplify is the only same-name selected method, but the pinned selected case produces 1 instead of Sage 10.9's cos(x)^2 + sin(x)^2; exact semantic compatibility is contradicted, not established. Same-name global log, solve, and tanh entry points are not Sage Expression method compatibility. The canonical module, publication boundary, all 27 exact semantic contracts, Pynac/GiNaC-compatible normalization semantics, polynomial bridges, solver/integration/plot adapters, and cross-platform provider decisions remain prerequisites.",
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

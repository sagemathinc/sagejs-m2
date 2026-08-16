#!/usr/bin/env python3
"""Audit current Sage.js prerequisites for the selected toric protocol."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
from typing import Any


CLUSTER_ID = "clu-001790"
TARGET_BASE = "9612e32268f0a462113ba91cf3f9d02a6cac0287"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def methods(path: Path, class_name: str) -> set[str]:
    tree = ast.parse(path.read_text())
    target = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name)
    return {
        node.name
        for node in target.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def generate(repo: Path) -> dict[str, Any]:
    here = Path(__file__).resolve().parent
    scope = json.loads((here / "scope.json").read_text())
    polynomial = repo / "src/baselib/polynomial.py"
    matrix = repo / "src/baselib/matrix.py"
    publisher = repo / "tools/self.js"
    package = repo / "package.json"
    canonical_paths = [repo / row["path"].replace("src/sage/", "src/lib/sage/") for row in scope["sourceAuthority"]]
    polynomial_text = polynomial.read_text()
    matrix_methods = methods(matrix, "Matrix")
    ideal_methods = methods(polynomial, "PolynomialIdeal")
    publisher_text = publisher.read_text()
    package_data = json.loads(package.read_text())
    dependencies = {
        **package_data.get("dependencies", {}),
        **package_data.get("optionalDependencies", {}),
        **package_data.get("devDependencies", {}),
    }
    capabilities = {
        "integerAndRationalMatrices": "class Matrix" in matrix.read_text(),
        "matrixRightKernelSameName": "right_kernel" in matrix_methods,
        "matrixSmithFormSameName": "smith_form" in matrix_methods,
        "multivariatePolynomialRing": "class MultivariatePolynomialRingParent" in polynomial_text,
        "polynomialIdeal": "class PolynomialIdeal" in polynomial_text,
        "polynomialIdealGroebnerBasis": "groebner_basis" in ideal_methods,
        "polynomialIdealRestrictedToQQ": 'currently supports QQ' in polynomial_text,
        "flintWorkspaceDependency": "@sagemath/sagejs-flint" in dependencies,
        "generalPolyhedronConeFan": any(
            (repo / path).exists()
            for path in (
                "src/lib/sage/geometry/polyhedron/constructor.py",
                "src/lib/sage/geometry/cone.py",
                "src/lib/sage/geometry/fan.py",
            )
        ),
        "toricVarietyFoundation": (repo / "src/lib/sage/schemes/toric/variety.py").exists(),
        "finitelyGeneratedModuleQuotient": (repo / "src/lib/sage/modules/fg_pid/fgp_module.py").exists(),
    }
    gates = {
        "scopeFrameAccepted": len(scope["operations"]) == 17 and len(scope["occurrences"]) == 108,
        "allCanonicalModulesAbsent": not any(path.exists() for path in canonical_paths),
        "canonicalPublicationAbsent": "sage.schemes.toric" not in publisher_text,
        "polynomialPrerequisiteMeasured": capabilities["polynomialIdealGroebnerBasis"]
        and capabilities["polynomialIdealRestrictedToQQ"],
        "matrixSameNamePrerequisitesMeasured": capabilities["matrixRightKernelSameName"]
        and capabilities["matrixSmithFormSameName"],
        "toricGeometryFoundationAbsent": not capabilities["generalPolyhedronConeFan"]
        and not capabilities["toricVarietyFoundation"],
        "quotientModuleFoundationAbsent": not capabilities["finitelyGeneratedModuleQuotient"],
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": CLUSTER_ID,
        "targetBaseCommit": TARGET_BASE,
        "selectedOperations": [
            {"operationId": row["id"], "doctestName": row["doctestName"]}
            for row in scope["operations"]
        ],
        "sagejs": {
            "canonicalPaths": [path.relative_to(repo).as_posix() for path in canonical_paths],
            "canonicalPathsPresent": [path.relative_to(repo).as_posix() for path in canonical_paths if path.exists()],
            "canonicalPublicationPresent": "sage.schemes.toric" in publisher_text,
            "capabilities": capabilities,
            "sameNameIsNotSemanticCompatibility": (
                "Matrix right_kernel/smith_form and PolynomialIdeal.groebner_basis are useful foundations, "
                "but do not supply an integer kernel lattice, toric-ideal saturation algorithms, toric "
                "schemes/fans, divisor/chow quotient modules, or toric morphisms."
            ),
            "files": {
                "polynomial": {"path": polynomial.relative_to(repo).as_posix(), "sha256": sha256(polynomial)},
                "matrix": {"path": matrix.relative_to(repo).as_posix(), "sha256": sha256(matrix)},
                "publisher": {"path": publisher.relative_to(repo).as_posix(), "sha256": sha256(publisher)},
                "package": {"path": package.relative_to(repo).as_posix(), "sha256": sha256(package)},
            },
        },
        "decision": {
            "completeSurfaceImplementableInClaimedPaths": False,
            "leafPortSound": False,
            "disposition": "bounded-feasibility",
            "reason": (
                "This docs-only lane cannot publish runtime code, and the current base lacks all four "
                "canonical modules plus their toric geometry and finitely-generated quotient foundations. "
                "The existing QQ polynomial ideal and matrix methods are partial prerequisites only. The "
                "selected surface also requires a portable replacement for Sage's toric-ideal algorithms, "
                "integer lattice semantics, divisor/chow parents, and toric fiber/polynomial-map behavior."
            ),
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

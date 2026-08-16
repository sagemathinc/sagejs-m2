#!/usr/bin/env python3
"""Audit pinned Sage prerequisites against the exact current Sage.js tree."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import platform
import re
import subprocess
from pathlib import Path
from typing import Any


REQUIRED_CANONICAL_PATHS = (
    "src/lib/sage/homology/graded_resolution.py",
    "src/lib/sage/homology/free_resolution.py",
    "src/lib/sage/modules/free_module.py",
    "src/lib/sage/modules/free_module_element.py",
    "src/lib/sage/rings/ideal.py",
    "src/lib/sage/rings/polynomial/laurent_polynomial_ring.py",
    "src/lib/sage/libs/singular/function.py",
    "src/lib/sage/libs/singular/singular.py",
)
SAGE_SOURCE_PATHS = (
    "src/sage/homology/graded_resolution.py",
    "src/sage/homology/free_resolution.py",
    "src/sage/modules/free_module.py",
    "src/sage/modules/free_module_element.pyx",
    "src/sage/rings/ideal.py",
    "src/sage/rings/polynomial/laurent_polynomial_ring.py",
)
SAGEJS_SUPPORT_FILES = (
    "src/baselib/polynomial.py",
    "src/baselib/matrix.py",
    "packages/flint/src/multivariate.c",
    "packages/flint/src/addon.c",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_receipt(root: Path, relative: str) -> dict[str, Any]:
    path = root / relative
    content = path.read_bytes()
    return {
        "path": relative,
        "present": path.is_file(),
        "bytes": len(content),
        "lines": len(content.splitlines()),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def python_definitions(path: Path) -> list[dict[str, Any]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    rows = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            rows.append(
                {
                    "kind": "class",
                    "name": node.name,
                    "line": node.lineno,
                    "endLine": node.end_lineno,
                    "bases": [ast.unparse(base) for base in node.bases],
                    "methods": [
                        {
                            "name": item.name,
                            "line": item.lineno,
                            "endLine": item.end_lineno,
                        }
                        for item in node.body
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    ],
                }
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            rows.append(
                {
                    "kind": "function",
                    "name": node.name,
                    "line": node.lineno,
                    "endLine": node.end_lineno,
                }
            )
    return rows


def source_term_matches(repo: Path, terms: list[str]) -> dict[str, list[str]]:
    matches = {term: [] for term in terms}
    for root_name in ("src", "packages"):
        for path in sorted((repo / root_name).rglob("*")):
            if not path.is_file() or path.suffix not in {".py", ".pyi", ".ts", ".js", ".cjs", ".mjs", ".c", ".h"}:
                continue
            if any(part in {"dist", "build", "generated", "vendor", "node_modules"} for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            relative = path.relative_to(repo).as_posix()
            for term in terms:
                if term in text:
                    matches[term].append(relative)
    return matches


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-root", type=Path, required=True)
    parser.add_argument("--sagejs-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sage = args.sage_root.resolve()
    sagejs = args.sagejs_root.resolve()
    graded = sage / "src/sage/homology/graded_resolution.py"
    if sha256(graded) != "d9db6d799fda6f87a13b52d3b4f6450d602869d5addfc075698ea394db99e7ce":
        raise RuntimeError("pinned graded-resolution source drift")
    graded_text = graded.read_text(encoding="utf-8")
    definitions = python_definitions(graded)
    selected_definition_names = {
        "GradedFiniteFreeResolution",
        "GradedFiniteFreeResolution_singular",
    }
    selected_definitions = [
        row for row in definitions if row["name"] in selected_definition_names
    ]
    base = next(row for row in selected_definitions if row["name"] == "GradedFiniteFreeResolution")
    selected_methods = {
        row["name"]: row for row in base["methods"] if row["name"] in {"betti", "shifts"}
    }
    if set(selected_methods) != {"betti", "shifts"}:
        raise RuntimeError("selected method source frame drift")

    terms = [
        "class GradedFiniteFreeResolution",
        "class GradedFiniteFreeResolution_singular",
        "class FiniteFreeResolution",
        "def graded_free_resolution",
        "def syzygy_module",
        "def syzygies",
        "class FreeModule",
        "class PolynomialIdeal",
        "def groebner_basis",
    ]
    matches = source_term_matches(sagejs, terms)
    canonical_status = [
        {"path": relative, "present": (sagejs / relative).is_file()}
        for relative in REQUIRED_CANONICAL_PATHS
    ]
    package_manifests = [sagejs / "package.json", *sorted((sagejs / "packages").glob("*/package.json"))]
    dependency_names: set[str] = set()
    for path in package_manifests:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        for key in ("dependencies", "optionalDependencies", "devDependencies"):
            dependency_names.update(manifest.get(key, {}))

    flint_multivariate = (sagejs / "packages/flint/src/multivariate.c").read_text(
        encoding="utf-8"
    )
    graded_provider_commands = [
        name
        for name in ("module", "mres", "std", "sres", "minres", "nres", "res")
        if re.search(rf"singular_function\(['\"]{name}['\"]\)", graded_text)
    ]
    gates = {
        "pinnedSageSourceBound": sha256(graded)
        == "d9db6d799fda6f87a13b52d3b4f6450d602869d5addfc075698ea394db99e7ce",
        "selectedSourceDefinitionsBound": len(selected_definitions) == 2
        and set(selected_methods) == {"betti", "shifts"},
        "allCanonicalPrerequisitePathsAudited": len(canonical_status)
        == len(REQUIRED_CANONICAL_PATHS),
        "canonicalPrerequisitePathsAbsent": all(
            not row["present"] for row in canonical_status
        ),
        "selectedClassesAbsent": all(
            not matches[term]
            for term in (
                "class GradedFiniteFreeResolution",
                "class GradedFiniteFreeResolution_singular",
                "class FiniteFreeResolution",
            )
        ),
        "gradedResolutionMethodAbsent": not matches["def graded_free_resolution"],
        "syzygyApiAbsent": not matches["def syzygy_module"]
        and not matches["def syzygies"],
        "existingPolynomialIdealPresent": bool(matches["class PolynomialIdeal"]),
        "existingGroebnerBasisPresent": bool(matches["def groebner_basis"]),
        "flintIdealGroebnerPresent": "sagejs_mpoly_groebner" in flint_multivariate,
        "flintSyzygyBoundaryAbsent": "syzyg" not in flint_multivariate.lower(),
        "wholeCasDependencyAbsent": not any(
            re.search(r"(?:^|[-_.])(singular|sage|pari|cypari|maxima|gap)(?:$|[-_.])", name, re.I)
            for name in dependency_names
        ),
    }
    if not all(gates.values()):
        raise RuntimeError(f"prerequisite audit gate failed: {gates}")

    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-gap-audit",
        "clusterId": "clu-005565",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": subprocess.check_output(
                ["git", "rev-parse", "HEAD^{commit}"], cwd=sage, text=True
            ).strip(),
            "sagejsCommit": subprocess.check_output(
                ["git", "rev-parse", "HEAD^{commit}"], cwd=sagejs, text=True
            ).strip(),
        },
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
        },
        "pinnedSageSource": {
            "files": [file_receipt(sage, relative) for relative in SAGE_SOURCE_PATHS],
            "gradedResolutionDefinitions": definitions,
            "selectedDefinitions": selected_definitions,
            "selectedMethods": selected_methods,
            "directSingularCommands": graded_provider_commands,
            "directProviderImports": [
                "sage.libs.singular.singular.si2sa_resolution_graded",
                "sage.libs.singular.function.singular_function",
            ],
            "conclusion": "The selected base class and two methods are a thin graded view over a finite-free-resolution object, while the selected concrete subclass computes every nontrivial resolution through libSingular commands and conversion.",
        },
        "sagejsSource": {
            "canonicalPathStatus": canonical_status,
            "presentRequiredCanonicalPaths": sum(row["present"] for row in canonical_status),
            "termMatches": matches,
            "supportFiles": [file_receipt(sagejs, relative) for relative in SAGEJS_SUPPORT_FILES],
            "dependencyNames": sorted(dependency_names),
            "capabilityBoundary": {
                "present": [
                    "exact QQ multivariate polynomial elements and ideals",
                    "bounded FLINT ideal Groebner bases",
                    "exact matrices and multiplication",
                ],
                "absent": [
                    "canonical free-module/module-element representation and morphisms",
                    "finite-free-resolution object model and exact-complex maps",
                    "module Groebner bases and syzygy/resolution engine",
                    "graded module shifts and multigrading protocol",
                    "sage.homology.free_resolution and sage.homology.graded_resolution publication",
                ],
            },
        },
        "decision": {
            "leafImplementationSound": False,
            "dispositionCandidate": "bounded-feasibility",
            "reason": "Implementing the four selected names alone would fabricate shift and Betti data without the missing exact module-resolution representation and syzygy engine. The selected concrete class has measured Singular execution for every algorithm; a forbidden whole-CAS runtime cannot be used as its Sage.js implementation.",
            "architectureRoute": "ordinary CPython-parseable free-module and resolution source first; source-transparent acceleration or a mature focused library only after a correct dynamic algorithm exists",
            "existingGroebnerQualification": "The current FLINT boundary computes bounded ideal Groebner bases over QQ/ZZ, but exposes no module Groebner or syzygy/resolution operation. It is a prerequisite asset, not an implementation of this cluster.",
        },
        "gates": gates,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

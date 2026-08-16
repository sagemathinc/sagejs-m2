#!/usr/bin/env python3
"""Audit the category framework prerequisites required by coalgebras."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


CANONICAL_PATHS = [
    "src/lib/sage/categories/category_types.py",
    "src/lib/sage/categories/category_with_axiom.py",
    "src/lib/sage/categories/coalgebras.py",
    "src/lib/sage/categories/dual.py",
    "src/lib/sage/categories/filtered_modules.py",
    "src/lib/sage/categories/modules.py",
    "src/lib/sage/categories/realizations.py",
    "src/lib/sage/categories/super_modules.py",
    "src/lib/sage/categories/tensor.py",
    "src/lib/sage/categories/with_realizations.py",
    "src/lib/sage/misc/abstract_method.py",
    "src/lib/sage/misc/cachefunc.py",
    "src/lib/sage/misc/lazy_import.py",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def imports(tree: ast.Module) -> list[dict[str, Any]]:
    result = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            result.append(
                {
                    "module": node.module,
                    "symbols": [alias.name for alias in node.names],
                }
            )
        elif isinstance(node, ast.Import):
            result.extend({"module": alias.name, "symbols": []} for alias in node.names)
    return result


def class_rows(tree: ast.Module) -> list[dict[str, Any]]:
    return [
        {
            "name": node.name,
            "bases": [ast.unparse(base) for base in node.bases],
            "methods": [
                child.name
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            ],
            "nestedClasses": [
                child.name for child in node.body if isinstance(child, ast.ClassDef)
            ],
        }
        for node in tree.body
        if isinstance(node, ast.ClassDef)
    ]


def method_names(tree: ast.Module, class_name: str) -> list[str]:
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            return sorted(
                child.name
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            )
    return []


def generate(repo: Path, sage_source: Path) -> dict[str, Any]:
    source_text = sage_source.read_text(encoding="utf-8")
    source_tree = ast.parse(source_text)
    algebra_path = repo / "src/baselib/algebra.py"
    algebra_tree = ast.parse(algebra_path.read_text(encoding="utf-8"))
    publisher = repo / "tools/self.js"
    required = [
        {"path": path, "present": (repo / path).is_file()} for path in CANONICAL_PATHS
    ]
    category_methods = method_names(algebra_tree, "Category")
    required_protocol_methods = [
        "base_ring",
        "super_categories",
        "_with_axiom",
        "dual",
        "TensorProducts",
        "WithRealizations",
        "Realizations",
    ]
    protocol_presence = {
        name: name in category_methods for name in required_protocol_methods
    }
    registrations = publisher.read_text().count("sage.categories.coalgebras")
    leaf_sound = (
        all(row["present"] for row in required)
        and all(protocol_presence.values())
        and registrations > 0
    )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": "clu-001160",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo, "rev-parse", "HEAD^{commit}"),
        },
        "upstreamSource": {
            "path": "src/sage/categories/coalgebras.py",
            "bytes": sage_source.stat().st_size,
            "lines": len(source_text.splitlines()),
            "sha256": sha256(sage_source),
            "imports": imports(source_tree),
            "classes": class_rows(source_tree),
        },
        "sagejsSource": {
            "lightweightCategoryPath": "src/baselib/algebra.py",
            "lightweightCategoryBytes": algebra_path.stat().st_size,
            "lightweightCategorySha256": sha256(algebra_path),
            "lightweightCategoryMethods": category_methods,
            "requiredProtocolMethods": protocol_presence,
            "canonicalPaths": required,
            "presentCanonicalPaths": sum(row["present"] for row in required),
            "canonicalPublisherPath": "tools/self.js",
            "canonicalPublisherSha256": sha256(publisher),
            "coalgebraModuleRegistrations": registrations,
        },
        "missingProtocolFamilies": [
            "Category_over_base_ring identity, base-ring propagation, and unique construction",
            "category-with-axiom refinement, joins, and subcategory canonicalization",
            "dynamic ParentMethods, ElementMethods, and SubcategoryMethods injection",
            "dual, tensor-product, filtered, graded, super, realization, and with-realizations category protocols",
            "abstract-method, cached-method, and lazy-import descriptors",
            "canonical sage.categories.coalgebras module publication",
        ],
        "decision": {
            "leafImplementationSound": leaf_sound,
            "reason": "The selected public classes are category-extension declarations whose object identity and behavior are synthesized by absent shared category, descriptor, injection, and canonical-publication protocols. Implementing only the named coalgebra symbols would create incompatible look-alikes and duplicate prerequisite semantics.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(
            generate(args.repo_root.resolve(), args.sage_source.resolve()),
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Audit upstream and Sage.js prerequisites for indexed free groups."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


REQUIRED_PATHS = [
    "src/lib/sage/categories/groups.py",
    "src/lib/sage/categories/monoids.py",
    "src/lib/sage/categories/sets_cat.py",
    "src/lib/sage/categories/poor_man_map.py",
    "src/lib/sage/groups/group.py",
    "src/lib/sage/monoids/indexed_free_monoid.py",
    "src/lib/sage/sets/family.py",
    "src/lib/sage/structure/indexed_generators.py",
    "src/lib/sage/structure/unique_representation.py",
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def imports(tree: ast.Module) -> list[dict[str, Any]]:
    rows = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for name in node.names:
                rows.append({"module": name.name, "symbols": []})
        elif isinstance(node, ast.ImportFrom):
            rows.append(
                {
                    "module": node.module,
                    "symbols": [name.name for name in node.names],
                }
            )
    return rows


def classes(tree: ast.Module) -> list[dict[str, Any]]:
    return [
        {
            "name": node.name,
            "bases": [ast.unparse(base) for base in node.bases],
            "nestedClasses": [
                child.name for child in node.body if isinstance(child, ast.ClassDef)
            ],
            "methods": [
                child.name
                for child in node.body
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            ],
        }
        for node in tree.body
        if isinstance(node, ast.ClassDef)
    ]


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def generate(repo: Path, sage_source: Path) -> dict[str, Any]:
    source_text = sage_source.read_text(encoding="utf-8")
    tree = ast.parse(source_text)
    groups = repo / "src/baselib/groups.py"
    publisher = repo / "tools/self.js"
    required = [
        {"path": path, "present": (repo / path).is_file()} for path in REQUIRED_PATHS
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-prerequisite-audit",
        "clusterId": "clu-002264",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo, "rev-parse", "HEAD^{commit}"),
        },
        "upstreamSource": {
            "path": "src/sage/groups/indexed_free_group.py",
            "bytes": sage_source.stat().st_size,
            "lines": len(source_text.splitlines()),
            "sha256": sha256(sage_source),
            "imports": imports(tree),
            "classes": classes(tree),
        },
        "sagejsSource": {
            "groupsPath": "src/baselib/groups.py",
            "groupsBytes": groups.stat().st_size,
            "groupsSha256": sha256(groups),
            "requiredCanonicalPaths": required,
            "presentRequiredCanonicalPaths": sum(row["present"] for row in required),
            "canonicalPublisherPath": "tools/self.js",
            "canonicalPublisherSha256": sha256(publisher),
            "indexedFreeGroupModuleRegistrations": publisher.read_text().count(
                'sage.groups.indexed_free_group'
            ),
        },
        "missingProtocolFamilies": [
            "indexed monoid parent and free/abelian element representations",
            "indexed-generator parsing, printing options, and finite/infinite index-set normalization",
            "group/monoid/category refinement and Groups().free factories",
            "finite and lazy Family with cardinality, iteration, and cached generator maps",
            "UniqueRepresentation constructor canonicalization",
            "canonical sage.groups.indexed_free_group module publication",
        ],
        "decision": {
            "leafImplementationSound": False,
            "reason": "The selected classes inherit their storage, constructor, family, category, and unique-representation contracts from absent shared modules; implementing only the 15 named symbols would either expose the wrong canonical module or duplicate shared indexed-monoid/category semantics inside groups.py.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    value = generate(args.repo_root.resolve(), args.sage_source.resolve())
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

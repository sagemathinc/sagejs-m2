#!/usr/bin/env python3
"""Capture exact Sage source spans behind the 17 selected doctest owners."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
from typing import Any


CLUSTER_ID = "clu-001790"
TOKENS = [
    "singular",
    "groebner",
    "quotient",
    "kernel",
    "polyhedron",
    "fanmorphism",
    "toricvariety",
    "smith",
    "hermite",
]


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}


def qualified(module: str, node: ast.AST, parent: dict[ast.AST, ast.AST]) -> str:
    names = []
    cursor = node
    while not isinstance(cursor, ast.Module):
        if isinstance(cursor, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            names.append(cursor.name)
        cursor = parent[cursor]
    return ".".join([module, *reversed(names)])


def generate(scope_path: Path, source_root: Path) -> dict[str, Any]:
    scope = json.loads(scope_path.read_text())
    if scope["clusterId"] != CLUSTER_ID:
        raise ValueError("wrong scope")
    node_index: dict[str, tuple[ast.AST, list[str], str, bytes]] = {}
    sources = []
    for authority in scope["sourceAuthority"]:
        path = source_root / authority["path"].removeprefix("src/")
        raw = path.read_bytes()
        if digest(raw) != authority["sourceSha256"]:
            raise ValueError(f"source authority drift: {path}")
        lines = raw.decode().splitlines(keepends=True)
        tree = ast.parse(raw.decode(), filename=str(path))
        parent = parents(tree)
        node_index[authority["module"]] = (tree, lines, authority["path"], raw)
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                node_index[qualified(authority["module"], node, parent)] = (
                    node,
                    lines,
                    authority["path"],
                    raw,
                )
        sources.append(
            {
                "module": authority["module"],
                "path": authority["path"],
                "sha256": digest(raw),
                "bytes": len(raw),
            }
        )
    spans = []
    for operation in scope["operations"]:
        canonical = operation["doctestName"]
        owner = canonical.removesuffix(".?") + ".__init__" if canonical.endswith(".?") else canonical
        node, lines, path, raw = node_index[owner]
        if isinstance(node, ast.Module):
            start, end = 1, len(lines)
        else:
            start, end = node.lineno, node.end_lineno
        span = "".join(lines[start - 1 : end]).encode()
        text = span.decode()
        spans.append(
            {
                "operationId": operation["id"],
                "canonicalDoctestName": canonical,
                "sourceOwner": owner,
                "path": path,
                "startLine": start,
                "endLineInclusive": end,
                "lines": end - start + 1,
                "sha256": digest(span),
                "lexicalArchitectureTokens": {
                    token: len(re.findall(token, text, re.IGNORECASE))
                    for token in TOKENS
                    if re.search(token, text, re.IGNORECASE)
                },
            }
        )
    gates = {
        "allFourPinnedSourcesMatched": len(sources) == 4,
        "all17SelectedOwnersBound": len(spans) == 17,
        "allOperationIdsExact": {row["operationId"] for row in spans}
        == {row["id"] for row in scope["operations"]},
        "constructorQuestionOwnerResolved": [
            row["sourceOwner"] for row in spans if row["canonicalDoctestName"].endswith(".?")
        ]
        == ["sage.schemes.toric.ideal.ToricIdeal.__init__"],
    }
    if not all(gates.values()):
        raise ValueError(gates)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-source-provenance-receipt",
        "clusterId": CLUSTER_ID,
        "policy": {
            "span": "Complete AST owner span; the module owner binds the complete module.",
            "constructorQuestionMapping": "The corpus pseudo-owner ToricIdeal.? is resolved to ToricIdeal.__init__.",
            "lexicalArchitectureTokens": (
                "Auditable source clues only. They are not runtime-provider proof; measured calls live in "
                "provider-measurement.json."
            ),
        },
        "sources": sorted(sources, key=lambda row: row["module"]),
        "selectedOwnerSpans": sorted(spans, key=lambda row: row["operationId"]),
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scope", type=Path, default=Path(__file__).with_name("scope.json"))
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    value = generate(args.scope.resolve(), args.source_root.resolve())
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Collect exact pinned Sage source bodies for ``clu-001714``."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path


HERE = Path(__file__).resolve().parent


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_oid(root: Path, path: Path) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), "hash-object", str(path)], text=True
    ).strip()


def definition_start(node: ast.AST) -> int:
    decorators = getattr(node, "decorator_list", [])
    return min([node.lineno, *(item.lineno for item in decorators)])


def find_node(tree: ast.Module, components: list[str]) -> ast.AST:
    body: list[ast.stmt] = tree.body
    current: ast.AST | None = None
    for component in components:
        definitions = [
            row
            for row in body
            if isinstance(row, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and row.name == component
        ]
        assignments = [
            row
            for row in body
            if isinstance(row, (ast.Assign, ast.AnnAssign))
            and any(
                isinstance(target, ast.Name) and target.id == component
                for target in (
                    row.targets if isinstance(row, ast.Assign) else [row.target]
                )
            )
        ]
        matches = [*definitions, *assignments]
        if len(matches) != 1:
            raise RuntimeError(
                f"cannot uniquely resolve {'.'.join(components)} at {component}"
            )
        current = matches[0]
        body = current.body if isinstance(current, ast.ClassDef) else []
    if current is None:
        raise RuntimeError("empty public-name tail")
    return current


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-root", type=Path, required=True)
    parser.add_argument("--scope", type=Path, default=HERE / "scope.json")
    parser.add_argument("--output", type=Path, default=HERE / "source-authority.json")
    args = parser.parse_args()
    sage_root = args.sage_root.resolve()
    scope = json.loads(args.scope.read_text(encoding="utf-8"))
    modules = sorted({row["operation"]["module"] for row in scope["operationBindings"]})
    module_paths = {
        module: Path("src") / Path(*module.split(".")).with_suffix(".py")
        for module in modules
    }
    files = []
    trees: dict[str, ast.Module] = {}
    lines: dict[str, list[str]] = {}
    for module, relative in module_paths.items():
        path = sage_root / relative
        data = path.read_bytes()
        text = data.decode()
        trees[module] = ast.parse(text, filename=relative.as_posix())
        lines[module] = text.splitlines(keepends=True)
        files.append(
            {
                "module": module,
                "sourcePath": relative.as_posix(),
                "bytes": len(data),
                "sha256": digest(data),
                "gitOid": git_oid(sage_root, path),
            }
        )
    definitions = {}
    for binding in scope["operationBindings"]:
        operation = binding["operation"]
        module = operation["module"]
        public_name = operation["publicName"]
        prefix = module + "."
        if not public_name.startswith(prefix):
            raise RuntimeError(f"public name escapes module: {public_name}")
        components = public_name[len(prefix) :].split(".")
        node = find_node(trees[module], components)
        start = definition_start(node)
        end = node.end_lineno
        if end is None:
            raise RuntimeError(f"missing end line: {public_name}")
        body = "".join(lines[module][start - 1 : end]).encode()
        definitions[public_name] = {
            "sourcePath": module_paths[module].as_posix(),
            "lineStart": start,
            "lineEnd": end,
            "astKind": type(node).__name__,
            "bodyBytes": len(body),
            "bodySha256": digest(body),
        }
    dispositions = []
    for clue in scope["staticHistoricalClues"]:
        matches = sorted(
            name
            for name, row in definitions.items()
            if row["sourcePath"] == clue["path"]
            and row["lineStart"] <= clue["line"] <= row["lineEnd"]
        )
        source = next(row for row in files if row["sourcePath"] == clue["path"])
        dispositions.append(
            {
                "clueId": clue["clueId"],
                "providerId": clue["providerId"],
                "sourcePath": clue["path"],
                "line": clue["line"],
                "selectedDefinitions": matches,
                "disposition": (
                    "inside-selected-definition"
                    if matches
                    else "selected-module-initialization-or-neighbor"
                ),
                "sourceBlobExact": clue["sourceBlob"]["sha256"] == source["sha256"]
                and clue["sourceBlob"]["gitOid"] == source["gitOid"],
            }
        )
    commit = subprocess.check_output(
        ["git", "-C", str(sage_root), "rev-parse", "HEAD"], text=True
    ).strip()
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-hyperplane-arrangement-source-authority",
        "clusterId": "clu-001714",
        "sageVersion": "10.9",
        "sageGitCommit": commit,
        "sourceRoot": str(sage_root),
        "files": files,
        "selectedDefinitions": dict(sorted(definitions.items())),
        "staticClueDispositions": dispositions,
        "gates": {
            "allModulesBound": len(files) == 5,
            "allDefinitionsBound": len(definitions) == 27
            and set(definitions) == set(scope["selectedPublicNames"]),
            "allCluesBound": len(dispositions) == 3,
            "allClueSourcesExact": all(row["sourceBlobExact"] for row in dispositions),
            "directSingularClueExact": sum(
                row["disposition"] == "inside-selected-definition"
                and row["providerId"] == "singular"
                for row in dispositions
            )
            == 1,
        },
    }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

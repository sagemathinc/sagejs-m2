#!/usr/bin/env python3
"""Extract deterministic static export candidates from Sage ``all.py`` files."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
from pathlib import Path


def module_name(path: Path, source_root: Path) -> str:
    return ".".join(path.relative_to(source_root).with_suffix("").parts)


def resolve_from(current_module: str, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    package = current_module.rpartition(".")[0]
    return importlib.util.resolve_name("." * node.level + (node.module or ""), package)


def literal_names(value: ast.AST) -> list[str] | None:
    try:
        result = ast.literal_eval(value)
    except (ValueError, TypeError):
        return None
    if isinstance(result, str):
        return [result]
    if isinstance(result, (list, tuple)) and all(isinstance(item, str) for item in result):
        return list(result)
    return None


def assigned_names(target: ast.AST) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        return [name for item in target.elts for name in assigned_names(item)]
    return []


def public(name: str) -> bool:
    return not name.startswith("_")


class Extractor(ast.NodeVisitor):
    def __init__(self, module: str):
        self.module = module
        self.bindings: list[dict] = []
        self.deletions: list[dict] = []
        self.star_imports: list[dict] = []
        self.unresolved: list[dict] = []
        self._scope_depth = 0
        self._condition_depth = 0

    def _binding(self, *, name: str, kind: str, line: int, source_module: str | None = None,
                 source_name: str | None = None) -> None:
        if public(name):
            self.bindings.append({
                "name": name,
                "kind": kind,
                "sourceModule": source_module,
                "sourceName": source_name,
                "line": line,
                "conditional": self._condition_depth > 0,
            })

    def _visit_conditional_body(self, node: ast.AST) -> None:
        self._condition_depth += 1
        self.generic_visit(node)
        self._condition_depth -= 1

    visit_If = _visit_conditional_body
    visit_Try = _visit_conditional_body
    visit_TryStar = _visit_conditional_body
    visit_With = _visit_conditional_body
    visit_AsyncWith = _visit_conditional_body
    visit_For = _visit_conditional_body
    visit_AsyncFor = _visit_conditional_body
    visit_While = _visit_conditional_body
    visit_Match = _visit_conditional_body

    def _visit_scope(self, node: ast.AST) -> None:
        if self._scope_depth == 0 and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            self._binding(name=node.name, kind=type(node).__name__, line=node.lineno)
        self._scope_depth += 1
        self.generic_visit(node)
        self._scope_depth -= 1

    visit_FunctionDef = _visit_scope
    visit_AsyncFunctionDef = _visit_scope
    visit_ClassDef = _visit_scope
    visit_Lambda = _visit_scope

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if self._scope_depth:
            return
        source_module = resolve_from(self.module, node)
        for alias in node.names:
            if alias.name == "*":
                self.star_imports.append({
                    "sourceModule": source_module,
                    "line": node.lineno,
                    "conditional": self._condition_depth > 0,
                })
            else:
                self._binding(
                    name=alias.asname or alias.name,
                    kind="from-import",
                    source_module=source_module,
                    source_name=alias.name,
                    line=node.lineno,
                )

    def visit_Import(self, node: ast.Import) -> None:
        if self._scope_depth:
            return
        for alias in node.names:
            self._binding(
                name=alias.asname or alias.name.split(".")[0],
                kind="module-import",
                source_module=alias.name,
                source_name=None,
                line=node.lineno,
            )

    def visit_Assign(self, node: ast.Assign) -> None:
        if not self._scope_depth:
            for target in node.targets:
                for name in assigned_names(target):
                    self._binding(name=name, kind="assignment", line=node.lineno)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if not self._scope_depth:
            for name in assigned_names(node.target):
                self._binding(name=name, kind="assignment", line=node.lineno)
        if node.value:
            self.visit(node.value)

    def visit_Delete(self, node: ast.Delete) -> None:
        if self._scope_depth:
            return
        for target in node.targets:
            for name in assigned_names(target):
                if public(name):
                    self.deletions.append({
                        "name": name,
                        "line": node.lineno,
                        "conditional": self._condition_depth > 0,
                    })

    def visit_Call(self, node: ast.Call) -> None:
        if self._scope_depth:
            return
        function_name = None
        if isinstance(node.func, ast.Name):
            function_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            function_name = node.func.attr
        if function_name != "lazy_import":
            self.generic_visit(node)
            return
        module = literal_names(node.args[0])[0] if node.args and literal_names(node.args[0]) else None
        names = literal_names(node.args[1]) if len(node.args) > 1 else None
        aliases = literal_names(node.args[2]) if len(node.args) > 2 else None
        for keyword in node.keywords:
            if keyword.arg == "as_":
                aliases = literal_names(keyword.value)
        if module is None or names is None or (aliases is not None and len(aliases) != len(names)):
            self.unresolved.append({"kind": "lazy-import", "line": node.lineno, "source": ast.unparse(node)})
            return
        for index, source_name in enumerate(names):
            self._binding(
                name=aliases[index] if aliases else source_name,
                kind="lazy-import",
                source_module=module,
                source_name=source_name,
                line=node.lineno,
            )


def extract(source: Path) -> dict:
    source_root = source / "src"
    records = []
    for path in sorted(source_root.glob("sage/**/all.py")):
        module = module_name(path, source_root)
        content = path.read_bytes()
        extractor = Extractor(module)
        extractor.visit(ast.parse(content, filename=str(path)))
        bindings = sorted(extractor.bindings, key=lambda item: (item["name"], item["line"], item["kind"]))
        deletions = sorted(extractor.deletions, key=lambda item: (item["name"], item["line"]))
        star_imports = sorted(extractor.star_imports, key=lambda item: (item["sourceModule"], item["line"]))
        records.append({
            "module": module,
            "path": path.relative_to(source).as_posix(),
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "directBindings": bindings,
            "deletions": deletions,
            "starImports": star_imports,
            "unresolved": extractor.unresolved,
        })

    by_module = {record["module"]: record for record in records}
    names = {}
    deleted_by_module = {}
    for module, record in by_module.items():
        last_unconditional_delete = {}
        for item in record["deletions"]:
            if not item["conditional"]:
                last_unconditional_delete[item["name"]] = item["line"]
        deleted_by_module[module] = {
            name for name, line in last_unconditional_delete.items()
            if not any(item["name"] == name and item["line"] > line for item in record["directBindings"])
        }
        names[module] = {
            item["name"] for item in record["directBindings"]
            if item["line"] > last_unconditional_delete.get(item["name"], -1)
        }
    changed = True
    while changed:
        changed = False
        for module, record in by_module.items():
            before = len(names[module])
            for edge in record["starImports"]:
                names[module].update(names.get(edge["sourceModule"], ()))
            names[module].difference_update(deleted_by_module[module])
            changed |= len(names[module]) != before

    for record in records:
        record["resolvedPublicNames"] = sorted(names[record["module"]])
        record["unresolvedStarImports"] = [
            edge for edge in record["starImports"] if edge["sourceModule"] not in by_module
        ]

    root = by_module["sage.all"]
    reachable = set()
    pending = ["sage.all"]
    while pending:
        module = pending.pop()
        if module in reachable:
            continue
        reachable.add(module)
        pending.extend(
            edge["sourceModule"] for edge in by_module[module]["starImports"]
            if edge["sourceModule"] in by_module
        )

    return {
        "records": records,
        "summary": {
            "allModules": len(records),
            "directBindings": sum(len(record["directBindings"]) for record in records),
            "lazyBindings": sum(
                item["kind"] == "lazy-import" for record in records for item in record["directBindings"]
            ),
            "starImportEdges": sum(len(record["starImports"]) for record in records),
            "deletedBindings": sum(len(record["deletions"]) for record in records),
            "unresolvedStarImports": sum(len(record["unresolvedStarImports"]) for record in records),
            "unresolvedStatements": sum(len(record["unresolved"]) for record in records),
            "rootReachableAllModules": len(reachable),
            "sageAllResolvedPublicNames": len(root["resolvedPublicNames"]),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(extract(args.sage_source), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

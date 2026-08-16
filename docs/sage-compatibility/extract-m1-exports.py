#!/usr/bin/env python3
"""Extract deterministic static export candidates from Sage ``all.py`` files."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.metadata
import importlib.util
import json
from pathlib import Path
from typing import Any


PINNED_EXTERNAL_SOURCES = {
    "mpmath": {
        "distribution": "mpmath",
        "version": "1.3.0",
        "distributionPath": "mpmath/__init__.py",
        "sha256": "b241584d2c1fc0304b0a1015ea923749d7b0800411dd406dcab7c82bf25d9fe8",
    },
    "mpmath.libmp": {
        "distribution": "mpmath",
        "version": "1.3.0",
        "distributionPath": "mpmath/libmp/__init__.py",
        "sha256": "5020e32d9c386eb6e495a0a64a2c4270f74b747933f2c17ffba17fc2bd1db808",
    },
}


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def module_name(path: Path, source_root: Path) -> str:
    return ".".join(path.relative_to(source_root).with_suffix("").parts)


def resolve_from(
    current_module: str, node: ast.ImportFrom, package: str | None = None
) -> str:
    if not node.level:
        return node.module or ""
    containing_package = (
        package if package is not None else current_module.rpartition(".")[0]
    )
    return importlib.util.resolve_name(
        "." * node.level + (node.module or ""), containing_package
    )


def literal_names(value: ast.AST) -> list[str] | None:
    try:
        result = ast.literal_eval(value)
    except (ValueError, TypeError):
        return None
    if isinstance(result, str):
        return [result]
    if isinstance(result, (list, tuple)) and all(
        isinstance(item, str) for item in result
    ):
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


def package_module_path(package_root: Path, package: str, module: str) -> Path | None:
    relative_parts = module.split(".")[len(package.split(".")) :]
    candidate = package_root.joinpath(*relative_parts)
    paths = [candidate / "__init__.py", candidate.with_suffix(".py")]
    return next((path for path in paths if path.is_file()), None)


def top_level_statements(nodes: list[ast.stmt]):
    """Yield top-level statements, conservatively including conditional branches."""

    for node in nodes:
        yield node
        if isinstance(node, ast.If):
            yield from top_level_statements(node.body)
            yield from top_level_statements(node.orelse)


def package_import_closure(package_root: Path, package: str) -> list[str]:
    """Find package children loaded by top-level imports, without importing them."""

    seen: set[str] = set()
    pending = [package]
    while pending:
        module = pending.pop()
        if module in seen:
            continue
        path = package_module_path(package_root, package, module)
        if path is None:
            continue
        seen.add(module)
        containing_package = (
            module if path.name == "__init__.py" else module.rpartition(".")[0]
        )
        tree = ast.parse(path.read_bytes(), filename=path.as_posix())
        for node in top_level_statements(tree.body):
            imported_modules: list[str] = []
            if isinstance(node, ast.ImportFrom):
                try:
                    imported = resolve_from(module, node, containing_package)
                except ImportError:
                    continue
                if imported.startswith(package):
                    imported_modules.append(imported)
                if node.module is None:
                    imported_modules.extend(
                        f"{imported}.{alias.name}" for alias in node.names
                    )
            elif isinstance(node, ast.Import):
                imported_modules.extend(alias.name for alias in node.names)
            for imported in imported_modules:
                if (
                    imported.startswith(f"{package}.")
                    and package_module_path(package_root, package, imported) is not None
                    and imported not in seen
                ):
                    pending.append(imported)
    return sorted(
        {
            module.split(".")[len(package.split("."))]
            for module in seen
            if module != package
        }
    )


class Extractor(ast.NodeVisitor):
    """Record namespace-changing events without executing the source."""

    def __init__(self, module: str, *, package: str | None = None):
        self.module = module
        self.package = package
        self.bindings: list[dict[str, Any]] = []
        self.deletions: list[dict[str, Any]] = []
        self.star_imports: list[dict[str, Any]] = []
        self.unresolved: list[dict[str, Any]] = []
        self.events: list[dict[str, Any]] = []
        self.explicit_all: list[str] | None = None
        self._scope_depth = 0
        self._conditions: list[str] = []
        self._event_index = 0

    def _metadata(self, line: int) -> dict[str, Any]:
        return {
            "line": line,
            "conditional": bool(self._conditions),
            "conditions": list(self._conditions),
        }

    def _event(self, kind: str, **fields: Any) -> None:
        self.events.append({"event": kind, "order": self._event_index, **fields})
        self._event_index += 1

    def _binding(
        self,
        *,
        name: str,
        kind: str,
        line: int,
        source_module: str | None = None,
        source_name: str | None = None,
    ) -> None:
        binding = {
            "name": name,
            "kind": kind,
            "sourceModule": source_module,
            "sourceName": source_name,
            **self._metadata(line),
        }
        self._event("binding", binding=binding)
        if public(name):
            self.bindings.append(binding)

    def _visit_conditional(self, nodes: list[ast.stmt], condition: str) -> None:
        self._conditions.append(condition)
        for child in nodes:
            self.visit(child)
        self._conditions.pop()

    def visit_If(self, node: ast.If) -> None:
        self.visit(node.test)
        condition = ast.unparse(node.test)
        self._visit_conditional(node.body, condition)
        self._visit_conditional(node.orelse, f"not ({condition})")

    def _visit_conditional_body(self, node: ast.AST) -> None:
        self._conditions.append(type(node).__name__)
        self.generic_visit(node)
        self._conditions.pop()

    visit_Try = _visit_conditional_body
    visit_TryStar = _visit_conditional_body
    visit_With = _visit_conditional_body
    visit_AsyncWith = _visit_conditional_body
    visit_For = _visit_conditional_body
    visit_AsyncFor = _visit_conditional_body
    visit_While = _visit_conditional_body
    visit_Match = _visit_conditional_body

    def _visit_scope(self, node: ast.AST) -> None:
        if self._scope_depth == 0 and isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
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
        source_module = resolve_from(self.module, node, self.package)
        if (
            self.package == self.module
            and node.level
            and source_module.startswith(f"{self.module}.")
        ):
            # Importing a child while executing a package initializer also puts
            # that child module on the package object. It therefore participates
            # in the no-__all__ fallback used by ``from package import *``.
            child = source_module[len(self.module) + 1 :].split(".", 1)[0]
            self._binding(
                name=child,
                kind="implicit-package-submodule",
                source_module=f"{self.module}.{child}",
                source_name=None,
                line=node.lineno,
            )
        for alias in node.names:
            if alias.name == "*":
                edge = {
                    "sourceModule": source_module,
                    **self._metadata(node.lineno),
                }
                self.star_imports.append(edge)
                self._event("star-import", edge=edge)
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

    def _set_explicit_all(
        self, value: ast.AST, line: int, *, append: bool = False
    ) -> None:
        names = literal_names(value)
        if names is None:
            self.unresolved.append(
                {"kind": "explicit-all", "line": line, "source": ast.unparse(value)}
            )
            self.explicit_all = None
        elif append and self.explicit_all is not None:
            self.explicit_all.extend(names)
        else:
            self.explicit_all = names

    def visit_Assign(self, node: ast.Assign) -> None:
        if self._scope_depth:
            return
        # Python evaluates the value before rebinding assignment targets.
        self.visit(node.value)
        for target in node.targets:
            for name in assigned_names(target):
                if name == "__all__":
                    self._set_explicit_all(node.value, node.lineno)
                self._binding(name=name, kind="assignment", line=node.lineno)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if self._scope_depth:
            return
        if node.value:
            self.visit(node.value)
        for name in assigned_names(node.target):
            if name == "__all__" and node.value:
                self._set_explicit_all(node.value, node.lineno)
            self._binding(name=name, kind="assignment", line=node.lineno)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        if self._scope_depth:
            return
        self.visit(node.value)
        if (
            isinstance(node.target, ast.Name)
            and node.target.id == "__all__"
            and isinstance(node.op, ast.Add)
        ):
            self._set_explicit_all(node.value, node.lineno, append=True)

    def visit_Delete(self, node: ast.Delete) -> None:
        if self._scope_depth:
            return
        for target in node.targets:
            for name in assigned_names(target):
                deletion = {"name": name, **self._metadata(node.lineno)}
                self._event("delete", deletion=deletion)
                if public(name):
                    self.deletions.append(deletion)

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
        module_values = literal_names(node.args[0]) if node.args else None
        module = module_values[0] if module_values and len(module_values) == 1 else None
        names = literal_names(node.args[1]) if len(node.args) > 1 else None
        aliases = literal_names(node.args[2]) if len(node.args) > 2 else None
        nondefault_namespace = False
        for keyword in node.keywords:
            if keyword.arg == "as_":
                aliases = literal_names(keyword.value)
            elif keyword.arg == "namespace":
                nondefault_namespace = True
        if (
            module is None
            or names is None
            or nondefault_namespace
            or (aliases is not None and len(aliases) != len(names))
        ):
            self.unresolved.append(
                {
                    "kind": "lazy-import",
                    "line": node.lineno,
                    "source": ast.unparse(node),
                }
            )
            return
        for index, source_name in enumerate(names):
            self._binding(
                name=aliases[index] if aliases else source_name,
                kind="lazy-import",
                source_module=module,
                source_name=source_name,
                line=node.lineno,
            )


def parse_source(
    module: str, content: bytes, descriptor: dict[str, Any]
) -> dict[str, Any]:
    package = module if descriptor["path"].endswith("/__init__.py") else None
    extractor = Extractor(module, package=package)
    extractor.visit(ast.parse(content, filename=descriptor["path"]))
    implicit_modules: list[str] = []
    if package and "_packageRoot" in descriptor:
        implicit_modules = package_import_closure(descriptor["_packageRoot"], package)
        for child in implicit_modules:
            extractor._binding(
                name=child,
                kind="implicit-package-submodule",
                source_module=f"{package}.{child}",
                source_name=None,
                line=0,
            )
    public_descriptor = {
        key: value for key, value in descriptor.items() if not key.startswith("_")
    }
    if implicit_modules:
        public_descriptor["implicitPackageModules"] = implicit_modules
    return {
        "module": module,
        "sourceDescriptor": public_descriptor,
        "bytes": len(content),
        "sha256": sha256(content),
        "directBindings": sorted(
            extractor.bindings,
            key=lambda item: (item["name"], item["line"], item["kind"]),
        ),
        "deletions": sorted(
            extractor.deletions, key=lambda item: (item["name"], item["line"])
        ),
        "starImports": sorted(
            extractor.star_imports,
            key=lambda item: (item["line"], item["sourceModule"]),
        ),
        "unresolved": extractor.unresolved,
        "explicitAll": extractor.explicit_all,
        "_events": extractor.events,
    }


def sage_source_descriptor(
    source: Path, module: str
) -> tuple[Path, dict[str, Any]] | None:
    relative = Path("src", *module.split("."))
    candidates = [relative.with_suffix(".py"), relative / "__init__.py"]
    for candidate in candidates:
        path = source / candidate
        if path.is_file():
            return path, {"kind": "sage-source", "path": candidate.as_posix()}
    return None


def external_source_descriptor(module: str) -> tuple[Path, dict[str, Any]] | None:
    pin = PINNED_EXTERNAL_SOURCES.get(module)
    if pin is None:
        return None
    distribution = importlib.metadata.distribution(pin["distribution"])
    version = distribution.version
    if version != pin["version"]:
        raise RuntimeError(
            f"{module} requires {pin['distribution']} {pin['version']}; found {version}"
        )
    path = Path(distribution.locate_file(pin["distributionPath"]))
    content = path.read_bytes()
    actual_hash = sha256(content)
    if actual_hash != pin["sha256"]:
        raise RuntimeError(
            f"pinned source hash mismatch for {module}: {actual_hash} != {pin['sha256']}"
        )
    descriptor = {
        "kind": "pinned-python-distribution",
        "distribution": pin["distribution"],
        "version": version,
        "path": pin["distributionPath"],
        "sha256": actual_hash,
        "_packageRoot": path.parent,
    }
    return path, descriptor


def extract(source: Path) -> dict[str, Any]:
    source_root = source / "src"
    records = []
    for path in sorted(source_root.glob("sage/**/all.py")):
        module = module_name(path, source_root)
        relative = path.relative_to(source).as_posix()
        record = parse_source(
            module, path.read_bytes(), {"kind": "sage-all", "path": relative}
        )
        record["path"] = relative
        records.append(record)

    by_module = {record["module"]: record for record in records}
    source_records: dict[str, dict[str, Any]] = {}

    def load_source_record(module: str) -> dict[str, Any] | None:
        if module in by_module:
            return by_module[module]
        if module in source_records:
            return source_records[module]
        located = sage_source_descriptor(source, module)
        if located is None:
            located = external_source_descriptor(module)
        if located is None:
            return None
        path, descriptor = located
        record = parse_source(module, path.read_bytes(), descriptor)
        source_records[module] = record
        return record

    resolving: set[str] = set()
    resolved: dict[str, dict[str, dict[str, Any]]] = {}

    def resolve(module: str) -> dict[str, dict[str, Any]]:
        if module in resolved:
            return resolved[module]
        if module in resolving:
            raise RuntimeError(f"cyclic static star-import graph at {module}")
        record = load_source_record(module)
        if record is None:
            raise KeyError(module)
        resolving.add(module)
        namespace: dict[str, dict[str, Any]] = {}
        for event in record["_events"]:
            if event["event"] == "binding":
                binding = event["binding"]
                namespace[binding["name"]] = {
                    "name": binding["name"],
                    "origin": {
                        "module": module,
                        "name": binding["name"],
                        "kind": binding["kind"],
                        "line": binding["line"],
                        "sourceModule": binding["sourceModule"],
                        "sourceName": binding["sourceName"],
                        "conditional": binding["conditional"],
                        "conditions": binding["conditions"],
                    },
                    "starImportPath": [],
                }
            elif event["event"] == "delete":
                deletion = event["deletion"]
                # A conditional delete only makes a name profile-dependent; retain it
                # in this candidate union. There are no such deletes in Sage 10.9 all.py.
                if not deletion["conditional"]:
                    namespace.pop(deletion["name"], None)
            elif event["event"] == "star-import":
                edge = event["edge"]
                source_record = load_source_record(edge["sourceModule"])
                if source_record is None:
                    continue
                for name, provenance in exported(
                    resolve(edge["sourceModule"]), source_record
                ).items():
                    namespace[name] = {
                        **provenance,
                        "starImportPath": [
                            *provenance["starImportPath"],
                            {
                                "module": module,
                                "sourceModule": edge["sourceModule"],
                                "line": edge["line"],
                                "conditional": edge["conditional"],
                                "conditions": edge["conditions"],
                            },
                        ],
                    }
        resolving.remove(module)
        resolved[module] = namespace
        return namespace

    def exported(
        namespace: dict[str, dict[str, Any]], record: dict[str, Any]
    ) -> dict[str, dict[str, Any]]:
        if record["explicitAll"] is None:
            return {name: value for name, value in namespace.items() if public(name)}
        missing = [name for name in record["explicitAll"] if name not in namespace]
        if missing:
            record["unresolved"].append(
                {"kind": "explicit-all-missing", "names": missing}
            )
        return {
            name: namespace[name] for name in record["explicitAll"] if name in namespace
        }

    for record in records:
        namespace = resolve(record["module"])
        public_bindings = exported(namespace, record)
        record["resolvedPublicNames"] = sorted(public_bindings)
        record["resolvedPublicBindings"] = [
            public_bindings[name] for name in sorted(public_bindings)
        ]
        record["resolvedStarImports"] = [
            {
                **edge,
                "sourceDescriptor": load_source_record(edge["sourceModule"])[
                    "sourceDescriptor"
                ],
            }
            for edge in record["starImports"]
            if load_source_record(edge["sourceModule"]) is not None
        ]
        record["unresolvedStarImports"] = [
            edge
            for edge in record["starImports"]
            if load_source_record(edge["sourceModule"]) is None
        ]
        del record["_events"]

    for record in records:
        del record["sourceDescriptor"]

    root = by_module["sage.all"]
    reachable = set()
    pending = ["sage.all"]
    while pending:
        module = pending.pop()
        if module in reachable:
            continue
        reachable.add(module)
        pending.extend(
            edge["sourceModule"]
            for edge in by_module[module]["starImports"]
            if edge["sourceModule"] in by_module
        )

    static_sources = [
        {
            "module": module,
            **record["sourceDescriptor"],
            "bytes": record["bytes"],
            "sha256": record["sha256"],
            "exportedNames": len(exported(resolve(module), record)),
        }
        for module, record in sorted(source_records.items())
    ]
    return {
        "records": records,
        "summary": {
            "allModules": len(records),
            "directBindings": sum(len(record["directBindings"]) for record in records),
            "lazyBindings": sum(
                item["kind"] == "lazy-import"
                for record in records
                for item in record["directBindings"]
            ),
            "starImportEdges": sum(len(record["starImports"]) for record in records),
            "deletedBindings": sum(len(record["deletions"]) for record in records),
            "resolvedStaticStarSources": len(static_sources),
            "unresolvedStarImports": sum(
                len(record["unresolvedStarImports"]) for record in records
            ),
            "unresolvedStatements": sum(
                len(record["unresolved"]) for record in records
            ),
            "rootReachableAllModules": len(reachable),
            "sageAllResolvedPublicNames": len(root["resolvedPublicNames"]),
            "conditionalBindings": sum(
                item["conditional"]
                for record in records
                for item in record["directBindings"]
            ),
            "staticStarSources": static_sources,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(extract(args.sage_source), sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

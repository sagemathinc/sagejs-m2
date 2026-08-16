#!/usr/bin/env python3
"""Bind selected benchmark definitions to the frozen Sage 10.9 source."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
DEFAULT_CHECKOUT = Path("/home/user/sage-upstream-10.9-survey")
SOURCE_PATH = Path("src/sage/tests/benchmark.py")
PROVIDER_NAMES = {
    "gp": "pari-gp",
    "libgap": "gap",
    "macaulay2": "macaulay2",
    "magma": "magma",
    "maple": "maple",
    "mathematica": "mathematica",
    "maxima": "maxima",
    "pari": "pari",
    "singular": "singular",
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(checkout: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(checkout), *args], text=True).strip()


def referenced_providers(node: ast.AST) -> list[str]:
    providers = {
        PROVIDER_NAMES[child.id]
        for child in ast.walk(node)
        if isinstance(child, ast.Name) and child.id in PROVIDER_NAMES
    }
    if any(
        isinstance(child, ast.Attribute) and "pari" in child.attr.lower()
        for child in ast.walk(node)
    ):
        providers.add("pari")
    return sorted(providers)


def generate(checkout: Path) -> dict[str, Any]:
    scope = json.loads((HERE / "scope.json").read_text())
    source = checkout / SOURCE_PATH
    data = source.read_bytes()
    text = data.decode()
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    classes = {
        node.name: node for node in tree.body if isinstance(node, ast.ClassDef)
    }
    definitions = {}
    for operation in scope["operations"]:
        name = operation["doctestName"]
        suffix = name.removeprefix("sage.tests.benchmark")
        if not suffix:
            continue
        class_name, method_name = suffix.removeprefix(".").split(".", 1)
        class_node = classes[class_name]
        method = next(
            child
            for child in class_node.body
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
            and child.name == method_name
        )
        snippet = "".join(lines[method.lineno - 1 : method.end_lineno]).encode()
        definitions[operation["id"]] = {
            "doctestName": name,
            "className": class_name,
            "methodName": method_name,
            "lineStart": method.lineno,
            "lineEnd": method.end_lineno,
            "sha256": digest(snippet),
            "referencedProviders": referenced_providers(method),
        }

    imports = []
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        provider = next(
            (
                provider_id
                for lexical, provider_id in PROVIDER_NAMES.items()
                if node.module.endswith(f".{lexical}")
                or any(alias.name == lexical for alias in node.names)
            ),
            None,
        )
        if provider is not None:
            imports.append(
                {
                    "module": node.module,
                    "names": [alias.name for alias in node.names],
                    "providerId": provider,
                    "line": node.lineno,
                }
            )

    direct_clues = []
    neighbor_clues = []
    for clue in scope["staticHistoricalClues"]:
        owners = [
            operation_id
            for operation_id, row in definitions.items()
            if row["lineStart"] <= clue["line"] <= row["lineEnd"]
        ]
        classified = {"clueId": clue["clueId"], "providerId": clue["providerId"]}
        if owners:
            direct_clues.append({**classified, "selectedOperationIds": owners})
        else:
            neighbor_clues.append(classified)

    runtime_source = Path(
        "/opt/cocalc-webdev-python/lib/python3.14/site-packages/sage/tests/benchmark.py"
    )
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-source-authority",
        "clusterId": "clu-000756",
        "sourceCheckout": {
            "path": str(checkout),
            "gitCommit": git(checkout, "rev-parse", "HEAD"),
            "gitDescribe": git(checkout, "describe", "--always", "--tags"),
            "clean": not bool(git(checkout, "status", "--porcelain")),
        },
        "sourceFile": {
            "path": SOURCE_PATH.as_posix(),
            "bytes": len(data),
            "sha256": digest(data),
            "frozenSourceSha256": scope["staticHistoricalClues"][0]["sourceBlob"][
                "sha256"
            ],
            "installedRuntimePath": str(runtime_source),
            "installedRuntimeSha256": digest(runtime_source.read_bytes()),
        },
        "moduleProviderImports": sorted(imports, key=lambda row: row["line"]),
        "selectedDefinitions": dict(sorted(definitions.items())),
        "historicalClueClassification": {
            "insideSelectedDefinitions": direct_clues,
            "moduleNeighborOnly": neighbor_clues,
        },
        "gates": {
            "checkoutClean": not bool(git(checkout, "status", "--porcelain")),
            "sourceMatchesFrozenClues": digest(data)
            == scope["staticHistoricalClues"][0]["sourceBlob"]["sha256"],
            "runtimeSourceMatchesFrozen": digest(runtime_source.read_bytes())
            == digest(data),
            "allSelectedMethodsBound": len(definitions) == 27,
            "allProviderImportsBound": len(imports) == 9,
            "allCluesClassified": len(direct_clues) + len(neighbor_clues) == 10,
        },
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkout", type=Path, default=DEFAULT_CHECKOUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = HERE / "source-authority.json"
    encoded = json.dumps(generate(args.checkout), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not path.is_file() or path.read_text() != encoded:
            raise SystemExit(f"stale generated file: {path}")
    else:
        path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

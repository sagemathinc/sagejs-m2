#!/usr/bin/env python3
"""Capture exact Sage source boundaries for the selected operation definitions."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
DEFINITIONS = {
    "sage.rings.number_field.S_unit_solver.p_adic_LLL_bound": (
        "src/sage/rings/number_field/S_unit_solver.py",
        None,
        "p_adic_LLL_bound",
    ),
    "sage.rings.number_field.S_unit_solver.p_adic_LLL_bound_one_prime": (
        "src/sage/rings/number_field/S_unit_solver.py",
        None,
        "p_adic_LLL_bound_one_prime",
    ),
    "sage.rings.number_field.number_field.NumberField_generic.composite_fields": (
        "src/sage/rings/number_field/number_field.py",
        "NumberField_generic",
        "composite_fields",
    ),
    "sage.rings.number_field.number_field_rel.NumberField_relative.composite_fields": (
        "src/sage/rings/number_field/number_field_rel.py",
        "NumberField_relative",
        "composite_fields",
    ),
    "sage.rings.number_field.totallyreal.enumerate_totallyreal_fields_prim": (
        "src/sage/rings/number_field/totallyreal.pyx",
        None,
        "enumerate_totallyreal_fields_prim",
    ),
    "sage.rings.number_field.totallyreal.weed_fields": (
        "src/sage/rings/number_field/totallyreal.pyx",
        None,
        "weed_fields",
    ),
    "sage.rings.number_field.totallyreal_rel.enumerate_totallyreal_fields_all": (
        "src/sage/rings/number_field/totallyreal_rel.py",
        None,
        "enumerate_totallyreal_fields_all",
    ),
    "sage.rings.number_field.totallyreal_rel.enumerate_totallyreal_fields_rel": (
        "src/sage/rings/number_field/totallyreal_rel.py",
        None,
        "enumerate_totallyreal_fields_rel",
    ),
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def python_range(source: str, owner: str | None, name: str) -> tuple[int, int]:
    tree = ast.parse(source)
    body = tree.body
    if owner:
        classes = [node for node in body if isinstance(node, ast.ClassDef) and node.name == owner]
        if len(classes) != 1:
            raise RuntimeError(f"expected class {owner}")
        body = classes[0].body
    functions = [
        node
        for node in body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    if len(functions) != 1:
        raise RuntimeError(f"expected definition {owner}.{name}")
    node = functions[0]
    return node.lineno, node.end_lineno or node.lineno


def cython_range(source: str, name: str) -> tuple[int, int]:
    lines = source.splitlines()
    starts = []
    pattern = re.compile(r"^(?:cdef\s+|cpdef\s+)?def\s+([A-Za-z_]\w*)\s*\(")
    for index, line in enumerate(lines, 1):
        match = pattern.match(line)
        if match:
            starts.append((index, match.group(1)))
    selected = [index for index, found in starts if found == name]
    if len(selected) != 1:
        raise RuntimeError(f"expected Cython definition {name}")
    start = selected[0]
    later = [index for index, _ in starts if index > start]
    return start, (min(later) - 1 if later else len(lines))


def capture(source_root: Path) -> dict[str, Any]:
    scope = json.loads((HERE / "scope.json").read_text())
    selected = set(scope["selectedPublicNames"])
    if selected != set(DEFINITIONS):
        raise RuntimeError("selected definition map drift")
    files = {}
    definitions = {}
    for public_name, (relative, owner, name) in sorted(DEFINITIONS.items()):
        path = source_root / relative
        raw = path.read_bytes()
        source = raw.decode()
        start, end = (
            cython_range(source, name)
            if path.suffix == ".pyx"
            else python_range(source, owner, name)
        )
        lines = source.splitlines(keepends=True)
        selected_source = "".join(lines[start - 1 : end]).encode()
        definitions[public_name] = {
            "sourcePath": relative,
            "lineStart": start,
            "lineEnd": end,
            "lineCount": end - start + 1,
            "sourceSha256": sha256(selected_source),
        }
        files[relative] = {
            "bytes": len(raw),
            "lines": len(lines),
            "sha256": sha256(raw),
        }
    git_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD^{commit}"], cwd=source_root, text=True
    ).strip()
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-source-authority",
        "clusterId": "clu-002719",
        "runtimeRelease": "SageMath 10.9.post1",
        "sourceCheckout": {
            "pathAtCapture": str(source_root),
            "gitCommit": git_commit,
            "qualification": "The executable oracle is SageMath 10.9.post1. Frozen M2 clue rows remain bound to their checked-in Sage 10.9 sourceBlob hashes; this receipt binds the exact post1 implementation measured here.",
        },
        "files": files,
        "selectedDefinitions": definitions,
        "gates": {
            "allSelectedDefinitionsBound": set(definitions) == selected,
            "fiveSourceModulesBound": len(files) == 5,
            "rangesNonempty": all(row["lineCount"] > 0 for row in definitions.values()),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source-root", type=Path, default=Path("/home/user/sagelite"))
    parser.add_argument("--output", type=Path, default=HERE / "source-authority.json")
    args = parser.parse_args()
    value = capture(args.sage_source_root.resolve())
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

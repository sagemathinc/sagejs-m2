#!/usr/bin/env python3
"""Measure the selected Sage Cython source without vendoring it."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


SOURCE_SHA256 = "31827088a588a05d4c67e2667d53172fc25c4ea6b241c7476f2d2badf787e564"
SELECTED_NAMES = {
    "red_mfact",
    "_reduced_ternary_form_eisenstein_with_matrix",
    "_reduced_ternary_form_eisenstein_without_matrix",
    "primitivize",
    "evaluate",
    "_find_zeros_mod_p_2",
    "pseudorandom_primitive_zero_mod_p",
    "_find_zeros_mod_p_odd",
    "_find_zeros_mod_p",
    "_find_all_ternary_qf_by_level_disc",
    "_find_a_ternary_qf_by_level_disc",
    "extend",
    "_find_p_neighbor_from_vec",
    "_basic_lemma_vec",
    "_basic_lemma",
}
DEPENDENCIES = {"gcd", "inverse_mod", "xgcd", "matrix", "randint", "mod", "ZZ"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source_bytes = args.source.read_bytes()
    if digest(source_bytes) != SOURCE_SHA256:
        raise RuntimeError("pinned Sage source hash mismatch")
    source = source_bytes.decode("utf-8")
    lines = source.splitlines()
    scope = json.loads(args.scope.read_text(encoding="utf-8"))
    owners = {row["owner"].rsplit(".", 1)[-1]: row for row in scope["operations"]}
    if set(owners) != SELECTED_NAMES:
        raise RuntimeError("selected operation-name frame mismatch")

    definitions = []
    for index, line in enumerate(lines, start=1):
        match = re.match(r"^def\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", line)
        if match:
            definitions.append((match.group(1), index))
    selected_definitions = [(name, line) for name, line in definitions if name in SELECTED_NAMES]
    if {name for name, _ in selected_definitions} != SELECTED_NAMES:
        raise RuntimeError("selected source definition frame mismatch")

    operation_rows: list[dict[str, Any]] = []
    all_definition_lines = {line: name for name, line in definitions}
    for name, start in selected_definitions:
        later = [line for line in all_definition_lines if line > start]
        end = min(later) - 1 if later else len(lines)
        body_lines = lines[start - 1 : end]
        body = "\n".join(body_lines) + "\n"
        code_lines = list(body_lines)
        docstring_start = next(
            (
                index
                for index, line in enumerate(code_lines[1:], start=1)
                if line.strip()
            ),
            None,
        )
        if docstring_start is not None and code_lines[docstring_start].lstrip().startswith('"""'):
            docstring_end = docstring_start
            if code_lines[docstring_start].count('"""') < 2:
                docstring_end = next(
                    index
                    for index in range(docstring_start + 1, len(code_lines))
                    if '"""' in code_lines[index]
                )
            for index in range(docstring_start, docstring_end + 1):
                code_lines[index] = ""
        executable = "\n".join(code_lines) + "\n"
        calls = sorted(
            candidate
            for candidate in SELECTED_NAMES
            if candidate != name
            and re.search(rf"(?<![A-Za-z0-9_]){re.escape(candidate)}\s*\(", "\n".join(code_lines[1:]))
        )
        dependency_calls = sorted(
            candidate
            for candidate in DEPENDENCIES
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(candidate)}\s*\(", executable)
        )
        c_declarations = [
            {"line": start + offset, "declaration": line.strip()}
            for offset, line in enumerate(body_lines)
            if re.match(r"\s*cdef\s+", line)
        ]
        operation_rows.append(
            {
                "operationId": owners[name]["id"],
                "owner": owners[name]["owner"],
                "startLine": start,
                "endLine": end,
                "sourceBytes": len(body.encode()),
                "sourceSha256": digest(body.encode()),
                "nonblankLines": sum(bool(line.strip()) for line in body_lines),
                "cythonScalarDeclarations": c_declarations,
                "typedSignature": "long long" in body_lines[0],
                "selectedOperationCalls": calls,
                "importedDependencyCalls": dependency_calls,
                "controlFlow": {
                    "whileStatements": sum(bool(re.match(r"\s*while\s", line)) for line in body_lines),
                    "forStatements": sum(bool(re.match(r"\s*for\s", line)) for line in body_lines),
                    "raiseStatements": sum(bool(re.match(r"\s*raise\s", line)) for line in body_lines),
                },
                "arithmeticSyntax": {
                    "floorDivisionTokens": executable.count("//"),
                    "trueDivisionTokens": len(re.findall(r"(?<!/)/(?!/)", executable)),
                    "moduloTokens": executable.count("%"),
                },
            }
        )
    operation_rows.sort(key=lambda row: row["operationId"])
    imports = [
        {"line": index, "source": line}
        for index, line in enumerate(lines, start=1)
        if line.startswith("from ") or line.startswith("import ") or line.startswith("cimport ")
    ]
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-cython-source-analysis",
        "clusterId": "clu-003679",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "path": "src/sage/quadratic_forms/ternary.pyx",
            "bytes": len(source_bytes),
            "lines": len(lines),
            "sha256": SOURCE_SHA256,
        },
        "imports": imports,
        "operations": operation_rows,
        "summary": {
            "operations": len(operation_rows),
            "selectedSourceBytes": sum(row["sourceBytes"] for row in operation_rows),
            "selectedNonblankLines": sum(row["nonblankLines"] for row in operation_rows),
            "cythonScalarDeclarations": sum(
                len(row["cythonScalarDeclarations"]) for row in operation_rows
            ),
            "typedSignatures": sum(row["typedSignature"] for row in operation_rows),
            "cimports": sum(line["source"].startswith("cimport ") for line in imports),
            "externalCDeclarations": len(re.findall(r"cdef\s+extern\s+from", source)),
            "pointerTokens": len(re.findall(r"\b(?:char|int|long|void)\s*\*", source)),
            "memoryviewTokens": len(re.findall(r"\[[^\]]*:\s*[^\]]*\]", source)),
        },
        "portabilityConclusion": {
            "ordinaryPythonPortStructurallyFeasible": True,
            "basis": "The selected module has only ordinary Sage imports and scalar Cython declarations; it has no cimport, extern-C declaration, pointer, or typed-memoryview boundary. This is structural evidence, not a correctness or effort claim.",
            "semanticHazards": [
                "four functions expose signed long-long arguments and must preserve Sage overflow behavior or deliberately document/test a wider exact-integer contract",
                "floating cube/square-root search bounds in the form enumerators need boundary differential tests",
                "true-division expressions in p-neighbor construction require exact rational semantics",
                "the randomized modular-zero seed must preserve validity and distribution-independent API guarantees",
            ],
        },
        "receipts": {
            "scopeSha256": digest(args.scope.read_bytes()),
            "collectorSha256": digest(Path(__file__).read_bytes()),
        },
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Collect exact source boundaries from pinned Sage 10.9 Cython source."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


SELECTED = (
    "Matrix_polynomial_dense",
    "coefficient_matrix",
    "constant_matrix",
    "degree",
    "degree_matrix",
    "is_minimal_kernel_basis",
    "is_popov",
    "is_weak_popov",
    "leading_matrix",
    "leading_positions",
    "minimal_interpolant_basis",
    "minimal_relation_basis",
    "reduced_form",
    "row_degrees",
    "weak_popov_form",
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def collect(source: Path) -> dict[str, object]:
    raw = source.read_bytes()
    text = raw.decode("utf-8")
    lines = text.splitlines(keepends=True)
    definitions: list[tuple[str, int]] = []
    class_line = None
    for index, line in enumerate(lines):
        class_match = re.match(r"^cdef class Matrix_polynomial_dense\b", line)
        if class_match:
            class_line = index
        method_match = re.match(r"^    def ([A-Za-z_][A-Za-z0-9_]*)\b", line)
        if method_match:
            definitions.append((method_match.group(1), index))
    if class_line is None:
        raise RuntimeError("Matrix_polynomial_dense class was not found")

    method_names = {name for name, _index in definitions}
    boundaries: dict[str, dict[str, object]] = {}
    for position, (name, start) in enumerate(definitions):
        if name not in SELECTED:
            continue
        end = (
            definitions[position + 1][1]
            if position + 1 < len(definitions)
            else len(lines)
        )
        body = "".join(lines[start:end]).encode()
        direct_calls = sorted(
            called
            for called in method_names
            if re.search(rf"(?:self|mod|pmat)\.{re.escape(called)}\s*\(", body.decode())
        )
        lexical_references = sorted(
            called
            for called in method_names
            if re.search(rf"\.{re.escape(called)}\s*\(", body.decode())
        )
        boundaries[name] = {
            "lineStart": start + 1,
            "lineEnd": end,
            "bytes": len(body),
            "sha256": digest(body),
            "directMatrixMethodCalls": direct_calls,
            "lexicalClassMethodReferences": lexical_references,
        }
    boundaries["Matrix_polynomial_dense"] = {
        "lineStart": class_line + 1,
        "lineEnd": len(lines),
        "bytes": len("".join(lines[class_line:]).encode()),
        "sha256": digest("".join(lines[class_line:]).encode()),
        "directMatrixMethodCalls": [],
        "lexicalClassMethodReferences": [],
    }
    if set(boundaries) != set(SELECTED):
        raise RuntimeError(
            f"selected source definitions drifted: {sorted(set(SELECTED) - set(boundaries))}"
        )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-matrix-polynomial-dense-source-authority",
        "clusterId": "clu-000777",
        "sageVersion": "10.9",
        "sageGitCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        "source": {
            "path": "src/sage/matrix/matrix_polynomial_dense.pyx",
            "bytes": len(raw),
            "sha256": digest(raw),
            "lineCount": len(lines),
        },
        "selectedDefinitions": boundaries,
        "allClassMethodCount": len(definitions),
        "staticWholeCasMentions": [
            {
                "provider": provider,
                "line": index + 1,
                "text": line.strip(),
            }
            for index, line in enumerate(lines)
            for provider in ("pari", "singular", "gap", "maxima")
            if re.search(rf"\b{provider}\b", line, re.IGNORECASE)
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    value = collect(args.source)
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Capture exact Sage source spans behind the 27 public names."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


METHODS = {
    "arcsin": "arcsin",
    "arctan2": "arctan2",
    "compositional_inverse": "compositional_inverse",
    "content": "content",
    "gamma_normalize": "gamma_normalize",
    "hypergeometric_simplify": "simplify_hypergeometric",
    "is_callable": "is_callable",
    "is_square": "is_square",
    "is_symbol": "is_symbol",
    "is_terminating_series": "is_terminating_series",
    "lcm": "lcm",
    "log": "log",
    "nintegrate": "nintegral",
    "numerator_denominator": "numerator_denominator",
    "plot": "plot",
    "polynomial": "polynomial",
    "rational_simplify": "simplify_rational",
    "rectform": "rectform",
    "resultant": "resultant",
    "roots": "roots",
    "simplify": "simplify",
    "simplify_rectform": "simplify_rectform",
    "solve": "solve",
    "tanh": "tanh",
    "test_relation": "test_relation",
    "to_gamma": "to_gamma",
    "unit_content_primitive": "unit_content_primitive",
}
TOKENS = ["maxima", "giac", "sympy", "pynac", "ginac", "singular", "pari", "scipy", "numpy"]
EXPECTED_SOURCE_SHA256 = "0ae6b1c757a125b7c8cec39570c0599b6e2298dad063dafa91debdd5e80c05a9"


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.source.read_bytes()
    if sha256(raw) != EXPECTED_SOURCE_SHA256:
        raise SystemExit("Sage expression.pyx source authority drift")
    lines = raw.decode().splitlines(keepends=True)
    declarations = [
        index
        for index, line in enumerate(lines)
        if re.match(r"^    (?:cpdef |def )[A-Za-z_]", line)
    ]
    records = []
    for public_name, implementation_name in sorted(METHODS.items()):
        starts = [
            index
            for index in declarations
            if lines[index].startswith("    def " + implementation_name + "(")
            or lines[index].startswith("    cpdef " + implementation_name + "(")
        ]
        if len(starts) != 1:
            raise RuntimeError((implementation_name, starts))
        start = starts[0]
        end = next((index for index in declarations if index > start), len(lines))
        body = "".join(lines[start:end]).encode()
        records.append(
            {
                "publicName": public_name,
                "implementationName": implementation_name,
                "alias": public_name != implementation_name,
                "startLine": start + 1,
                "endLineExclusive": end + 1,
                "lines": end - start,
                "sha256": sha256(body),
                "lexicalProviderTokens": {
                    token: len(re.findall(token, body.decode(), re.IGNORECASE))
                    for token in TOKENS
                    if re.search(token, body.decode(), re.IGNORECASE)
                },
            }
        )
    if len(records) != 27:
        raise RuntimeError("incomplete source span frame")
    value = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-source-provenance-receipt",
        "clusterId": "clu-000260",
        "source": {
            "canonicalPath": "src/sage/symbolic/expression.pyx",
            "sha256": sha256(raw),
            "bytes": len(raw),
        },
        "policy": {
            "span": "from the four-space method declaration through the next four-space method declaration",
            "aliasMapping": "three public aliases are mapped to their concrete method bodies",
            "lexicalProviderTokens": "auditable source clues only; never treated as proof of a runtime provider call",
        },
        "methods": records,
        "gates": {
            "sourceAuthorityMatched": True,
            "allSelectedMethodsBound": len(records) == len(METHODS) == 27,
            "exactAliasSet": sorted(row["publicName"] for row in records if row["alias"])
            == ["hypergeometric_simplify", "nintegrate", "rational_simplify"],
        },
    }
    if not all(value["gates"].values()):
        raise RuntimeError(value["gates"])
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

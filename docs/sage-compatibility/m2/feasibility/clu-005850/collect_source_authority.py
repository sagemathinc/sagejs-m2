#!/usr/bin/env python3
"""Collect exact Sage 10.9 source boundaries for the selected surface."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


PREFIX = "sage.rings.polynomial."
SPECS = {
    "multi_polynomial_element.MPolynomial_polydict.coefficient": (
        "multi_polynomial_element.py",
        931,
    ),
    "multi_polynomial_element.MPolynomial_polydict.constant_coefficient": (
        "multi_polynomial_element.py",
        1490,
    ),
    "multi_polynomial_element.MPolynomial_polydict.is_generator": (
        "multi_polynomial_element.py",
        1362,
    ),
    "multi_polynomial_element.MPolynomial_polydict.is_monomial": (
        "multi_polynomial_element.py",
        1364,
    ),
    "multi_polynomial_element.MPolynomial_polydict.is_univariate": (
        "multi_polynomial_element.py",
        1511,
    ),
    "multi_polynomial_element.MPolynomial_polydict.monomial_coefficient": (
        "multi_polynomial_element.py",
        738,
    ),
    "multi_polynomial_element.MPolynomial_polydict.monomial_coefficients": (
        "multi_polynomial_element.py",
        798,
    ),
    "multi_polynomial_element.MPolynomial_polydict.univariate_polynomial": (
        "multi_polynomial_element.py",
        1541,
    ),
    "multi_polynomial_libsingular.MPolynomialRing_libsingular.monomial_all_divisors": (
        "multi_polynomial_libsingular.pyx",
        1839,
    ),
    "multi_polynomial_libsingular.MPolynomialRing_libsingular.monomial_divides": (
        "multi_polynomial_libsingular.pyx",
        1624,
    ),
    "multi_polynomial_libsingular.MPolynomialRing_libsingular.monomial_lcm": (
        "multi_polynomial_libsingular.pyx",
        1673,
    ),
    "multi_polynomial_libsingular.MPolynomialRing_libsingular.monomial_pairwise_prime": (
        "multi_polynomial_libsingular.pyx",
        1778,
    ),
    "multi_polynomial_libsingular.MPolynomialRing_libsingular.monomial_quotient": (
        "multi_polynomial_libsingular.pyx",
        1534,
    ),
    "multi_polynomial_libsingular.MPolynomialRing_libsingular.monomial_reduce": (
        "multi_polynomial_libsingular.pyx",
        1724,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.coefficient": (
        "multi_polynomial_libsingular.pyx",
        2882,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.constant_coefficient": (
        "multi_polynomial_libsingular.pyx",
        3825,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.is_monomial": (
        "multi_polynomial_libsingular.pyx",
        3454,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.is_univariate": (
        "multi_polynomial_libsingular.pyx",
        3928,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.monomial_coefficient": (
        "multi_polynomial_libsingular.pyx",
        3010,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.monomial_coefficients": (
        "multi_polynomial_libsingular.pyx",
        3078,
    ),
    "multi_polynomial_libsingular.MPolynomial_libsingular.univariate_polynomial": (
        "multi_polynomial_libsingular.pyx",
        3853,
    ),
    "plural.NCPolynomial_plural.constant_coefficient": ("plural.pyx", 2642),
    "plural.NCPolynomial_plural.is_monomial": ("plural.pyx", 2530),
    "plural.NCPolynomial_plural.monomial_coefficients": ("plural.pyx", 2287),
    "padics.polynomial_padic_capped_relative_dense.make_padic_poly": (
        "padics/polynomial_padic_capped_relative_dense.py",
        1311,
    ),
    "polydict.monomial_exponent": ("polydict.pyx", 72),
    "polynomial_element.make_generic_polynomial": ("polynomial_element.pyx", 12553),
    "polynomial_modn_dense_ntl.make_element": ("polynomial_modn_dense_ntl.pyx", 61),
    "polynomial_real_mpfr_dense.make_PolynomialRealDense": (
        "polynomial_real_mpfr_dense.pyx",
        777,
    ),
}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def boundary(lines: list[str], start_line: int) -> tuple[int, bytes]:
    start = start_line - 1
    line = lines[start]
    indent = len(line) - len(line.lstrip())
    if not re.search(r"(?:def|cpdef|deprecated_function_alias)", line):
        raise RuntimeError(f"expected definition at line {start_line}: {line.rstrip()}")
    end = len(lines)
    for index in range(start + 1, len(lines)):
        candidate = lines[index]
        candidate_indent = len(candidate) - len(candidate.lstrip())
        if candidate_indent > indent:
            continue
        if re.match(r"\s*(?:def|cpdef|cdef class|class)\b", candidate):
            end = index
            break
    return end, "".join(lines[start:end]).encode()


def collect(source_root: Path) -> dict[str, Any]:
    base = source_root / "sage/rings/polynomial"
    files = {}
    definitions = {}
    cache: dict[str, list[str]] = {}
    for short_name, (relative, start) in SPECS.items():
        path = base / relative
        if relative not in cache:
            raw = path.read_bytes()
            cache[relative] = raw.decode().splitlines(keepends=True)
            files[relative] = {
                "path": f"src/sage/rings/polynomial/{relative}",
                "bytes": len(raw),
                "lineCount": len(cache[relative]),
                "sha256": digest(raw),
            }
        end, body = boundary(cache[relative], start)
        definitions[PREFIX + short_name] = {
            "sourcePath": files[relative]["path"],
            "lineStart": start,
            "lineEnd": end,
            "bytes": len(body),
            "sha256": digest(body),
            "lexicalProviderNames": sorted(
                provider
                for provider in ("gap", "gmp", "mpfr", "ntl", "pari", "singular")
                if re.search(rf"\b{provider}\b", body.decode(), re.IGNORECASE)
            ),
        }
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-generic-polynomial-source-authority",
        "clusterId": "clu-005850",
        "sageVersion": "10.9",
        "sageGitCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        "files": dict(sorted(files.items())),
        "selectedDefinitions": dict(sorted(definitions.items())),
        "specialBindings": {
            PREFIX + "multi_polynomial_element.MPolynomial_polydict.is_generator": {
                "kind": "deprecated-function-alias",
                "target": "MPolynomial_polydict.is_gen",
                "issue": 38942,
                "aliasLine": 1362,
            }
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(collect(args.source_root), indent=2, sort_keys=True) + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

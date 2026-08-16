#!/usr/bin/env python3
"""Run exact Sage 10.9 cases for the 29 selected polynomial operations."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import resource
import sys
import time
import warnings
from typing import Any, Callable


def trace_token(environment_name: str) -> None:
    token = os.environ.get(environment_name)
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def normalize(value: Any) -> Any:
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, str)):
        return value
    if isinstance(value, dict):
        return [
            [normalize(key), normalize(item)]
            for key, item in sorted(value.items(), key=lambda row: repr(row[0]))
        ]
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    return {
        "type": f"{type(value).__module__}.{type(value).__name__}",
        "repr": repr(value),
        "parent": repr(value.parent()) if hasattr(value, "parent") else None,
    }


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(normalize(value), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def failure(callback: Callable[[], Any]) -> dict[str, str]:
    try:
        callback()
    except Exception as caught:
        return {"type": type(caught).__name__, "message": str(caught)}
    raise RuntimeError("expected failure")


def build_cases() -> dict[str, Callable[[], Any]]:
    from sage.all import FreeAlgebra, Integers, PolynomialRing, QQ, RR, SR, ZZ, Zp
    from sage.rings.polynomial.multi_polynomial_element import MPolynomial_polydict
    from sage.rings.polynomial.padics.polynomial_padic_capped_relative_dense import (
        make_padic_poly,
    )
    from sage.rings.polynomial.polydict import ETuple, PolyDict, monomial_exponent
    from sage.rings.polynomial.polynomial_element import make_generic_polynomial
    from sage.rings.polynomial.polynomial_modn_dense_ntl import make_element
    from sage.rings.polynomial.polynomial_real_mpfr_dense import (
        make_PolynomialRealDense,
    )

    generic_ring = PolynomialRing(SR, 2, "x,y")
    gx, gy = generic_ring.gens()
    generic = 3 * gx**3 * gy + 2 * gx * gy + 5 * gy + 7
    singular_ring = PolynomialRing(QQ, 2, "x,y")
    sx, sy = singular_ring.gens()
    singular = 3 * sx**3 * sy + 2 * sx * sy + 5 * sy + 7
    algebra = FreeAlgebra(QQ, 3, "a,b,c")
    a0, b0, c0 = algebra.gens()
    plural_ring = algebra.g_algebra(relations={b0 * a0: a0 * b0 + c0}, order="lex")
    a, b, _c = plural_ring.gens()
    plural = 3 * a * b + 5 * b + 7

    cases: dict[str, Callable[[], Any]] = {}

    def add(public: str, callback: Callable[[], Any]) -> None:
        cases[public] = callback

    prefix = "sage.rings.polynomial.multi_polynomial_element.MPolynomial_polydict."
    add(
        prefix + "coefficient",
        lambda: {
            "dict": generic.coefficient({gx: 1}),
            "list": generic.coefficient([3, None]),
            "monomial": generic.coefficient(gx * gy),
            "absent": generic.coefficient({gx: 9}),
        },
    )
    add(
        prefix + "constant_coefficient",
        lambda: [generic.constant_coefficient(), (generic - 7).constant_coefficient()],
    )

    def generic_is_generator() -> Any:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            values = [gx.is_generator(), (gx + gy).is_generator()]
        return {
            "values": values,
            "warnings": [
                [type(row.message).__name__, str(row.message)] for row in caught
            ],
        }

    add(prefix + "is_generator", generic_is_generator)
    add(
        prefix + "is_monomial",
        lambda: [
            (gx**2 * gy).is_monomial(),
            (2 * gx).is_monomial(),
            generic_ring(1).is_monomial(),
        ],
    )
    add(
        prefix + "is_univariate",
        lambda: [
            (gx**3 + 2).is_univariate(),
            (gx + gy).is_univariate(),
            generic_ring(0).is_univariate(),
        ],
    )
    add(
        prefix + "monomial_coefficient",
        lambda: [
            generic.monomial_coefficient(gx**3 * gy),
            generic.monomial_coefficient(gx**2),
            failure(lambda: generic.monomial_coefficient(gx + gy)),
        ],
    )
    add(prefix + "monomial_coefficients", lambda: generic.monomial_coefficients())
    add(
        prefix + "univariate_polynomial",
        lambda: [
            (3 * gx**3 + 2 * gx + 7).univariate_polynomial(),
            failure(lambda: generic.univariate_polynomial()),
        ],
    )

    ring_prefix = "sage.rings.polynomial.multi_polynomial_libsingular.MPolynomialRing_libsingular."
    add(
        ring_prefix + "monomial_all_divisors",
        lambda: singular_ring.monomial_all_divisors(sx**2 * sy),
    )
    add(
        ring_prefix + "monomial_divides",
        lambda: [
            singular_ring.monomial_divides(sx, sx * sy),
            singular_ring.monomial_divides(sx**2, sx),
        ],
    )
    add(ring_prefix + "monomial_lcm", lambda: singular_ring.monomial_lcm(sx**2, sy**3))
    add(
        ring_prefix + "monomial_pairwise_prime",
        lambda: [
            singular_ring.monomial_pairwise_prime(sx**2, sy**3),
            singular_ring.monomial_pairwise_prime(sx * sy, sy),
        ],
    )
    add(
        ring_prefix + "monomial_quotient",
        lambda: [
            singular_ring.monomial_quotient(3 * sx**2 * sy, sx, coeff=True),
            singular_ring.monomial_quotient(sx**2 * sy, sx),
        ],
    )
    add(
        ring_prefix + "monomial_reduce",
        lambda: [
            singular_ring.monomial_reduce(sx**3 * sy, [sx * sy, sy**2]),
            singular_ring.monomial_reduce(sx, [sy]),
        ],
    )

    sing_prefix = (
        "sage.rings.polynomial.multi_polynomial_libsingular.MPolynomial_libsingular."
    )
    add(
        sing_prefix + "coefficient",
        lambda: {
            "dict": singular.coefficient({sx: 1}),
            "list": singular.coefficient([3, None]),
            "monomial": singular.coefficient(sx * sy),
            "absent": singular.coefficient({sx: 9}),
        },
    )
    add(
        sing_prefix + "constant_coefficient",
        lambda: [
            singular.constant_coefficient(),
            (singular - 7).constant_coefficient(),
        ],
    )
    add(
        sing_prefix + "is_monomial",
        lambda: [
            (sx**2 * sy).is_monomial(),
            (2 * sx).is_monomial(),
            singular_ring(1).is_monomial(),
        ],
    )
    add(
        sing_prefix + "is_univariate",
        lambda: [
            (sx**3 + 2).is_univariate(),
            (sx + sy).is_univariate(),
            singular_ring(0).is_univariate(),
        ],
    )
    add(
        sing_prefix + "monomial_coefficient",
        lambda: [
            singular.monomial_coefficient(sx**3 * sy),
            singular.monomial_coefficient(sx**2),
            singular.monomial_coefficient(sx + sy),
        ],
    )
    add(sing_prefix + "monomial_coefficients", lambda: singular.monomial_coefficients())
    add(
        sing_prefix + "univariate_polynomial",
        lambda: [
            (3 * sx**3 + 2 * sx + 7).univariate_polynomial(),
            failure(lambda: singular.univariate_polynomial()),
        ],
    )

    plural_prefix = "sage.rings.polynomial.plural.NCPolynomial_plural."
    add(
        plural_prefix + "constant_coefficient",
        lambda: [plural.constant_coefficient(), (plural - 7).constant_coefficient()],
    )
    add(
        plural_prefix + "is_monomial",
        lambda: [
            (a * b).is_monomial(),
            (2 * a).is_monomial(),
            plural_ring(1).is_monomial(),
        ],
    )
    add(plural_prefix + "monomial_coefficients", lambda: plural.monomial_coefficients())

    padic_ring = Zp(5, 20)["t"]
    padic = padic_ring([1, 5, 25])
    padic_args = padic.__reduce__()[1]
    add(
        "sage.rings.polynomial.padics.polynomial_padic_capped_relative_dense.make_padic_poly",
        lambda: [
            make_padic_poly(*padic_args),
            failure(lambda: make_padic_poly(padic_ring, padic_args[1], 99)),
        ],
    )
    add(
        "sage.rings.polynomial.polydict.monomial_exponent",
        lambda: [
            monomial_exponent(PolyDict({ETuple([2, 1]): ZZ(1)}, ZZ(0))),
            failure(
                lambda: monomial_exponent(PolyDict({ETuple([2, 1]): ZZ(3)}, ZZ(0)))
            ),
        ],
    )
    generic_uni = PolynomialRing(SR, "u")
    add(
        "sage.rings.polynomial.polynomial_element.make_generic_polynomial",
        lambda: make_generic_polynomial(generic_uni, [SR(1), SR(2), SR(3)]),
    )
    ntl_ring = PolynomialRing(Integers(16), "n", implementation="NTL")
    ntl = ntl_ring([1, 2, 3])
    ntl_args = ntl.__reduce__()[1]
    add(
        "sage.rings.polynomial.polynomial_modn_dense_ntl.make_element",
        lambda: make_element(*ntl_args),
    )
    real_ring = RR["r"]
    add(
        "sage.rings.polynomial.polynomial_real_mpfr_dense.make_PolynomialRealDense",
        lambda: make_PolynomialRealDense(real_ring, [RR(1), RR(2), RR("3.25")]),
    )
    return cases


def benchmark() -> list[dict[str, Any]]:
    from sage.all import PolynomialRing, QQ, SR

    output = []
    for implementation, base in (("polydict", SR), ("libsingular", QQ)):
        ring = PolynomialRing(base, 2, "x,y")
        x, y = ring.gens()
        for size in (8, 32, 128, 512):
            polynomial = sum(
                (index + 1) * x**index * y ** (index % 5) for index in range(size)
            )
            started = time.perf_counter_ns()
            value = polynomial.coefficient({y: 3})
            output.append(
                {
                    "workload": "coefficient",
                    "implementation": implementation,
                    "terms": size,
                    "elapsedNanoseconds": time.perf_counter_ns() - started,
                    "outputSha256": digest(value),
                }
            )
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    args = parser.parse_args()
    import sage.all  # noqa: F401
    from sage.version import version

    cases = build_cases()
    if args.case and args.case not in cases:
        raise SystemExit(f"unknown case: {args.case}")
    selected = [(args.case, cases[args.case])] if args.case else list(cases.items())
    results = []
    for public_name, callback in selected:
        trace_token("M2_FEASIBILITY_TRACE_TOKEN")
        started = time.perf_counter_ns()
        value = callback()
        elapsed = time.perf_counter_ns() - started
        trace_token("M2_NATIVE_TRACE_INITIAL_TOKEN")
        results.append(
            {
                "publicName": public_name,
                "result": normalize(value),
                "resultSha256": digest(value),
                "elapsedNanoseconds": elapsed,
            }
        )
    print(
        json.dumps(
            {
                "schemaVersion": 1,
                "artifactKind": "sagejs-m2-generic-polynomial-contract-sage-run",
                "sageVersion": version,
                "pythonVersion": sys.version.split()[0],
                "cases": results,
                "benchmark": [] if args.case else benchmark(),
                "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())

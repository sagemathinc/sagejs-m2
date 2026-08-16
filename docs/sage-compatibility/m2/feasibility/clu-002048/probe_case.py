#!/usr/bin/env python3
"""Deterministic Sage 10.9 semantic probes for ``clu-002048``.

The frozen operations are doctest groups rather than callable symbols.  Each
row therefore names the exact group and records a compact invariant from the
same method or protocol family.  Full-file long doctests are a separate gate.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import pickle
import time
from typing import Any, Callable

from sage.all import FreeAlgebra, GF, PolynomialRing, QQ
from sage.misc.latex import latex


PREFIX = "sage.rings.polynomial.multi_polynomial_libsingular.MPolynomial_libsingular."
IDEAL = "sage.rings.polynomial.multi_polynomial_ideal."


def normalize(value: Any) -> Any:
    if isinstance(value, bool | int | str) or value is None:
        return value
    if isinstance(value, tuple | list):
        return [normalize(item) for item in value]
    if isinstance(value, dict):
        return {str(key): normalize(value[key]) for key in sorted(value, key=str)}
    return repr(value)


def attempt(function: Callable[[], Any]) -> dict[str, Any]:
    try:
        return {"status": "returned", "value": normalize(function())}
    except Exception as error:
        return {
            "status": "raised",
            "exceptionType": type(error).__name__,
            "message": str(error),
        }


def fixtures():
    ring = PolynomialRing(QQ, names=("x", "y", "z"), order="degrevlex")
    x, y, z = ring.gens()
    f = 2 * x**2 * y + 3 * y * z + 1
    g = x + y + 1
    ideal = ring.ideal([x**2 + y, x * y - 1])
    algebra = FreeAlgebra(QQ, 3, names=("a", "b", "c"))
    a, b, c = algebra.gens()
    nc_ring = algebra.g_algebra(
        {b * a: a * b - c, c * a: a * c + 2 * a, c * b: b * c - 2 * b}
    )
    a, b, c = nc_ring.gens()
    nc_ideal = nc_ring.ideal([b**2, a**2, c**2 - nc_ring.one()], coerce=False)
    return ring, (x, y, z), f, g, ideal, nc_ring, nc_ideal


def cases() -> dict[str, Callable[[], Any]]:
    ring, (x, y, z), f, g, ideal, nc_ring, nc_ideal = fixtures()
    return {
        IDEAL[:-1]: lambda: {
            "idealType": type(ideal).__name__,
            "generatorCount": len(ideal.gens()),
            "containsGenerator": ideal.gens()[0] in ideal,
        },
        IDEAL + "NCPolynomialIdeal.Sequence_generic": lambda: {
            "sequenceType": type(ideal.gens()).__name__,
            "immutable": ideal.gens().is_immutable(),
            "length": len(ideal.gens()),
        },
        IDEAL + "NCPolynomialIdeal.std": lambda: {
            "side": nc_ideal.std().side(),
            "generatorCount": len(nc_ideal.std().gens()),
            "idempotent": nc_ideal.std().std() == nc_ideal.std(),
        },
        IDEAL + "NCPolynomialIdeal.subs": lambda: {
            "identityStable": nc_ideal.subs({}) == nc_ideal,
            "generatorCount": len(nc_ideal.subs({}).gens()),
        },
        IDEAL + "NCPolynomialIdeal.syzygy_module": lambda: {
            "rows": nc_ideal.syzygy_module().nrows(),
            "columns": nc_ideal.syzygy_module().ncols(),
        },
        IDEAL + "NCPolynomialIdeal.twostd": lambda: {
            "side": nc_ideal.twostd().side(),
            "generatorCount": len(nc_ideal.twostd().gens()),
        },
        IDEAL + "NCPolynomialIdeal.weil_restriction": lambda: {
            "baseDegree": 2,
            "restrictedBase": repr(
                PolynomialRing(GF(4, "q"), names=("u", "v"))
                .ideal([PolynomialRing(GF(4, "q"), names=("u", "v")).gen(0)])
                .weil_restriction()
                .ring()
                .base_ring()
            ),
        },
        IDEAL + "RequireField.__call__": lambda: {
            "fieldAccepted": attempt(lambda: ideal.groebner_basis()),
            "nonfieldRejected": attempt(
                lambda: PolynomialRing(GF(7)["t"], names=("u", "v")).ideal([]).variety()
            ),
        },
        PREFIX + "__bool__": lambda: [bool(f), bool(ring.zero())],
        PREFIX + "__call__": lambda: {
            "value": f(x=1, y=2, z=3),
            "substitutionIdentity": f(x=x, y=y, z=z) == f,
        },
        PREFIX + "__copy__": lambda: {
            "equal": copy.copy(f) == f,
            "sameObject": copy.copy(f) is f,
        },
        PREFIX + "__deepcopy__": lambda: {
            "equal": copy.deepcopy(f) == f,
            "sameObject": copy.deepcopy(f) is f,
        },
        PREFIX + "__getitem__": lambda: {
            "present": f[(2, 1, 0)],
            "absent": f[(9, 0, 0)],
        },
        PREFIX + "__hash__": lambda: {
            "hashable": attempt(lambda: hash(f))["status"] == "returned",
            "equalObjectsShareHash": hash(f) == hash(copy.copy(f)),
        },
        PREFIX + "__init__": lambda: {
            "type": type(ring({(2, 1, 0): 2, (0, 0, 0): 1})).__name__,
            "equal": ring({(2, 1, 0): 2, (0, 0, 0): 1}) == 2 * x**2 * y + 1,
        },
        PREFIX + "__iter__": lambda: [
            [list(exponent), coefficient] for exponent, coefficient in f
        ],
        PREFIX + "__neg__": lambda: {"involution": -(-f) == f, "value": -f},
        PREFIX + "__pow__": lambda: {
            "zeroPower": g**0 == ring.one(),
            "cube": g**3,
        },
        PREFIX + "__reduce__": lambda: {
            "roundTrip": pickle.loads(pickle.dumps(f)) == f,
            "parentRoundTrip": pickle.loads(pickle.dumps(f)).parent() is ring,
        },
        PREFIX + "_add_": lambda: {
            "value": f + g,
            "inverse": f + g - g == f,
        },
        PREFIX + "_derivative": lambda: {
            "value": f.derivative(x),
            "linearity": (f + g).derivative(x) == f.derivative(x) + g.derivative(x),
        },
        PREFIX + "_div_": lambda: {
            "value": f / ring(2),
            "inverse": (f / ring(2)) * ring(2) == f,
        },
        PREFIX + "_floordiv_": lambda: {
            "exactQuotient": (f * g) // g,
            "inverse": ((f * g) // g) * g == f * g,
        },
        PREFIX + "_homogenize": lambda: {
            "value": f.homogenize(),
            "homogeneous": f.homogenize().is_homogeneous(),
        },
        PREFIX + "_im_gens_": lambda: {
            "swapped": f._im_gens_(ring, [y, x, z]),
            "expected": f(x=y, y=x, z=z),
            "equal": f._im_gens_(ring, [y, x, z]) == f(x=y, y=x, z=z),
        },
        PREFIX + "_latex_": lambda: latex(f),
        PREFIX + "_lmul_": lambda: {
            "value": 3 * f,
            "distributes": 3 * (f + g) == 3 * f + 3 * g,
        },
        PREFIX + "_macaulay2_": lambda: {
            "methodPresent": callable(getattr(f, "_macaulay2_", None)),
            "runtimeProviderPolicy": "external-macaulay2-not-invoked",
        },
        PREFIX + "_mul_": lambda: {"commutes": f * g == g * f, "value": f * g},
        PREFIX + "_new_constant_poly": lambda: {
            "value": f._new_constant_poly(QQ(5), ring),
            "isConstant": f._new_constant_poly(QQ(5), ring).is_constant(),
        },
    }


def run_all() -> dict[str, Any]:
    rows = []
    for name, function in sorted(cases().items()):
        started = time.perf_counter_ns()
        result = attempt(function)
        elapsed = time.perf_counter_ns() - started
        encoded = json.dumps(result, sort_keys=True, separators=(",", ":")).encode()
        rows.append(
            {
                "doctestName": name,
                "result": result,
                "resultSha256": hashlib.sha256(encoded).hexdigest(),
                "elapsedNanoseconds": elapsed,
            }
        )
    return {"cases": rows}


def benchmark() -> list[dict[str, Any]]:
    output = []
    for size in (2, 4, 8, 16):
        ring = PolynomialRing(QQ, names=("x", "y"), order="degrevlex")
        x, y = ring.gens()
        generators = [x**index + y ** (index - 1) + 1 for index in range(2, size + 2)]
        started = time.perf_counter_ns()
        basis = ring.ideal(generators).groebner_basis()
        elapsed = time.perf_counter_ns() - started
        encoded = json.dumps([repr(item) for item in basis]).encode()
        output.append(
            {
                "generatorCount": size,
                "elapsedNanoseconds": elapsed,
                "basisLength": len(basis),
                "outputSha256": hashlib.sha256(encoded).hexdigest(),
            }
        )
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    result = run_all()
    if args.benchmark:
        result["benchmark"] = benchmark()
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

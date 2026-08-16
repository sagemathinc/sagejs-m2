#!/usr/bin/env python3
"""Observe the current Sage.js prerequisites for ``clu-002048``."""


def attempt(callback):
    try:
        value = callback()
        return {"status": "present", "type": str(type(value)), "value": str(value)}
    except Exception as error:
        return {
            "status": "failed",
            "type": str(type(error)),
            "message": str(error),
        }


result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-ideal-protocol-runtime-probe",
    "clusterId": "clu-002048",
    "moduleImports": {},
    "prerequisites": {},
    "selectedSurface": {},
}

for module_name in (
    "sage.rings.polynomial.multi_polynomial_ideal",
    "sage.rings.polynomial.multi_polynomial_libsingular",
):
    try:
        __import__(module_name)
        result["moduleImports"][module_name] = {"status": "present"}
    except Exception as error:
        result["moduleImports"][module_name] = {
            "status": "missing",
            "type": str(type(error)),
            "message": str(error),
        }

ring = PolynomialRing(QQ, ["x", "y"])  # noqa: F821
x, y = ring.gens()
ideal = ring.ideal([x**2 + y, x * y - 1])
result["prerequisites"] = {
    "multivariateRing": attempt(lambda: ring),
    "multivariateElement": attempt(lambda: (x + y) ** 3),
    "polynomialIdeal": attempt(lambda: ideal),
    "groebnerBasis": attempt(lambda: ideal.groebner_basis()),
    "idealMembership": attempt(lambda: x**2 + y in ideal),
    "noncommutativeFreeAlgebra": attempt(
        lambda: FreeAlgebra(QQ, 2, "a,b")  # noqa: F821
    ),
}

for name in SELECTED_DOCTEST_NAMES:  # noqa: F821
    module_name = name.rsplit(".", 1)[0]
    result["selectedSurface"][name] = {
        "status": "missing",
        "reason": "selected Sage module path is absent",
        "module": module_name,
    }

print(repr(result))

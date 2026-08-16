#!/usr/bin/env python3
"""Observe the frozen generic-polynomial surface in Sage.js."""

MODULES = [
    "sage.rings.polynomial.multi_polynomial_element",
    "sage.rings.polynomial.multi_polynomial_libsingular",
    "sage.rings.polynomial.padics.polynomial_padic_capped_relative_dense",
    "sage.rings.polynomial.plural",
    "sage.rings.polynomial.polydict",
    "sage.rings.polynomial.polynomial_element",
    "sage.rings.polynomial.polynomial_modn_dense_ntl",
    "sage.rings.polynomial.polynomial_real_mpfr_dense",
]


def attempt(callback):
    try:
        value = callback()
        return {"status": "present", "type": str(type(value)), "value": str(value)}
    except Exception as caught:
        return {
            "status": "failed",
            "type": str(type(caught)),
            "message": str(caught),
        }


result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-generic-polynomial-runtime-probe",
    "clusterId": "clu-005850",
    "moduleImports": {},
    "prerequisites": {},
    "multivariateConstruction": {},
    "unifiedMultivariate": {},
    "selectedSurface": {},
}

for module_name in MODULES:
    try:
        __import__(module_name)
        result["moduleImports"][module_name] = {"status": "present"}
    except Exception as caught:
        result["moduleImports"][module_name] = {
            "status": "missing",
            "type": str(type(caught)),
            "message": str(caught),
        }

result["prerequisites"]["univariateQQ"] = attempt(
    lambda: PolynomialRing(QQ, "u")([1, 2, 3])
)
result["prerequisites"]["univariateReal"] = attempt(
    lambda: PolynomialRing(RR, "r")([1, 2, 3])
)
result["prerequisites"]["modularRing"] = attempt(lambda: Integers(16))
result["multivariateConstruction"]["namesList"] = attempt(
    lambda: PolynomialRing(QQ, ["x", "y"])
)
result["multivariateConstruction"]["countAndNames"] = attempt(
    lambda: PolynomialRing(QQ, 2, "x,y")
)
result["multivariateConstruction"]["symbolicBase"] = attempt(
    lambda: PolynomialRing(SR, 2, "x,y")
)

try:
    unified_ring = PolynomialRing(QQ, ["x", "y"])
    unified_x, unified_y = unified_ring.gens()
    unified_value = 3 * unified_x**3 * unified_y + 2 * unified_x * unified_y + 7
    for name in (
        "coefficient",
        "constant_coefficient",
        "is_generator",
        "is_monomial",
        "is_univariate",
        "monomial_coefficient",
        "monomial_coefficients",
        "univariate_polynomial",
    ):
        result["unifiedMultivariate"][name] = attempt(
            lambda name=name: getattr(unified_value, name)
        )
    for name in (
        "monomial_all_divisors",
        "monomial_divides",
        "monomial_lcm",
        "monomial_pairwise_prime",
        "monomial_quotient",
        "monomial_reduce",
    ):
        result["unifiedMultivariate"][name] = attempt(
            lambda name=name: getattr(unified_ring, name)
        )
except Exception as caught:
    result["unifiedMultivariate"]["construction"] = {
        "status": "failed",
        "type": str(type(caught)),
        "message": str(caught),
    }

for public_name in SELECTED_PUBLIC_NAMES:
    module_name = next(name for name in MODULES if public_name.startswith(name + "."))
    attribute_path = public_name[len(module_name) + 1 :].split(".")
    module = None
    try:
        value = __import__(module_name, fromlist=[attribute_path[0]])
        for attribute in attribute_path:
            value = getattr(value, attribute)
        result["selectedSurface"][public_name] = {
            "status": "present",
            "type": str(type(value)),
        }
    except Exception as caught:
        result["selectedSurface"][public_name] = {
            "status": "missing",
            "type": str(type(caught)),
            "message": str(caught),
        }

print(repr(result))

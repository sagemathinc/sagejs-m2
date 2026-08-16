#!/usr/bin/env python3
"""Observe the selected matrix-polynomial surface in Sage.js."""

SELECTED = [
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
]


result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-matrix-polynomial-dense-runtime-probe",
    "clusterId": "clu-000777",
    "prerequisites": {},
    "construction": None,
    "constructionAttempts": {},
    "moduleImport": None,
    "methods": {},
}

try:
    from sage.matrix.matrix_polynomial_dense import Matrix_polynomial_dense

    result["moduleImport"] = {
        "status": "present",
        "type": str(Matrix_polynomial_dense),
    }
except Exception as caught:
    result["moduleImport"] = {
        "status": "missing",
        "message": str(caught),
    }

ring = None
try:
    field = GF(7)
    result["prerequisites"]["finiteField"] = {"status": "present", "value": str(field)}
    ring = PolynomialRing(field, "x")
    x = ring.gen()
    result["prerequisites"]["polynomialRing"] = {
        "status": "present",
        "value": str(ring),
        "generator": str(x),
        "arithmetic": str((x + 1) ** 3),
    }
except Exception as caught:
    result["prerequisites"]["polynomialRing"] = {
        "status": "failed",
        "message": str(caught),
    }

value = None
if ring is not None:
    try:
        constant_value = matrix(ring, [[1, 2], [3, 4]])
        result["constructionAttempts"]["explicitRingConstants"] = {
            "status": "present",
            "value": str(constant_value),
        }
    except Exception as caught:
        result["constructionAttempts"]["explicitRingConstants"] = {
            "status": "failed",
            "message": str(caught),
        }
    try:
        inferred_value = matrix([[x, 1], [0, x + 1]])
        result["constructionAttempts"]["inferredPolynomialEntries"] = {
            "status": "present",
            "value": str(inferred_value),
        }
    except Exception as caught:
        result["constructionAttempts"]["inferredPolynomialEntries"] = {
            "status": "failed",
            "message": str(caught),
        }
    try:
        value = matrix(ring, [[3 * x + 1, 0, 1], [x**3 + 3, 0, 0]])
        result["constructionAttempts"]["selectedRepresentative"] = {
            "status": "present",
            "value": str(value),
        }
    except Exception as caught:
        result["constructionAttempts"]["selectedRepresentative"] = {
            "status": "failed",
            "message": str(caught),
        }

if value is not None:
    result["construction"] = {
        "status": "present",
        "type": str(type(value)),
        "shape": [value.nrows(), value.ncols()],
        "baseRing": str(value.base_ring()),
    }
    for name in SELECTED:
        try:
            attribute = getattr(value, name)
            result["methods"][name] = {
                "status": "present",
                "callable": callable(attribute),
            }
        except Exception as caught:
            result["methods"][name] = {
                "status": "missing",
                "message": str(caught),
            }
else:
    result["construction"] = {
        "status": "failed",
        "message": "No supported matrix construction accepted polynomial-ring entries",
    }
    for name in SELECTED:
        result["methods"][name] = {"status": "unreachable-without-construction"}

print(repr(result))

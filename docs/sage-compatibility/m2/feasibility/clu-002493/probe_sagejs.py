#!/usr/bin/env python3
"""Observe the exact selected design-theory surface in Sage.js."""

import importlib


SELECTED = [
    ("sage.combinat.designs.MOLS_handbook_data", "lower_bound"),
    ("sage.combinat.designs.covering_array", "Kleitman_Spencer_Katona"),
    ("sage.combinat.designs.database", "HigmanSimsDesign"),
    ("sage.combinat.designs.database", "MOLS_10_2"),
    ("sage.combinat.designs.database", "MOLS_12_5"),
    ("sage.combinat.designs.designs_pyx", "is_covering_array"),
    ("sage.combinat.designs.designs_pyx", "is_difference_matrix"),
    ("sage.combinat.designs.designs_pyx", "is_group_divisible_design"),
    ("sage.combinat.designs.designs_pyx", "is_orthogonal_array"),
    ("sage.combinat.designs.designs_pyx", "is_pairwise_balanced_design"),
    ("sage.combinat.designs.designs_pyx", "is_projective_plane"),
    ("sage.combinat.designs.designs_pyx", "is_quasi_difference_matrix"),
    ("sage.combinat.designs.difference_family", "hadamard_difference_set_product"),
    (
        "sage.combinat.designs.difference_family",
        "hadamard_difference_set_product_parameters",
    ),
    ("sage.combinat.designs.difference_family", "is_difference_family"),
    (
        "sage.combinat.designs.difference_family",
        "is_fixed_relative_difference_set",
    ),
    ("sage.combinat.designs.difference_family", "is_relative_difference_set"),
    (
        "sage.combinat.designs.difference_family",
        "is_supplementary_difference_set",
    ),
    ("sage.combinat.designs.difference_family", "mcfarland_1973_construction"),
    (
        "sage.combinat.designs.gen_quadrangles_with_spread",
        "is_GQ_with_spread",
    ),
    ("sage.combinat.designs.group_divisible_designs", "GroupDivisibleDesign"),
    ("sage.combinat.designs.group_divisible_designs", "GroupDivisibleDesign.groups"),
    ("sage.combinat.designs.latin_squares", "latin_square_product"),
    ("sage.combinat.designs.orthogonal_arrays", "incomplete_orthogonal_array"),
    ("sage.combinat.designs.orthogonal_arrays", "is_transversal_design"),
    ("sage.combinat.designs.orthogonal_arrays", "largest_available_k"),
    ("sage.combinat.designs.orthogonal_arrays_find_recursive", "int_as_sum"),
    ("sage.combinat.designs.resolvable_bibd", "kirkman_triple_system"),
    ("sage.combinat.designs.twographs", "is_twograph"),
]


def resolve(module_name, symbol_name):
    module = importlib.import_module(module_name)
    value = module
    for component in symbol_name.split("."):
        value = getattr(value, component)
    return value


result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-design-theory-runtime-probe",
    "clusterId": "clu-002493",
    "prerequisites": {},
    "modules": {},
    "symbols": {},
}

try:
    field = GF(7)  # noqa: F821 - Sage.js injects Sage-mode constructors.
    result["prerequisites"]["finiteField"] = {
        "status": "present",
        "value": str(field),
        "arithmetic": str(field(3) * field(5)),
    }
except Exception as caught:
    result["prerequisites"]["finiteField"] = {
        "status": "failed",
        "message": str(caught),
    }

try:
    value = matrix([[1, 2], [3, 4]])  # noqa: F821 - Sage.js injects Sage mode.
    result["prerequisites"]["matrix"] = {
        "status": "present",
        "value": str(value),
        "shape": [value.nrows(), value.ncols()],
    }
except Exception as caught:
    result["prerequisites"]["matrix"] = {
        "status": "failed",
        "message": str(caught),
    }

for module_name, symbol_name in SELECTED:
    if module_name not in result["modules"]:
        try:
            module = importlib.import_module(module_name)
            result["modules"][module_name] = {
                "status": "present",
                "type": str(type(module)),
            }
        except Exception as caught:
            result["modules"][module_name] = {
                "status": "missing",
                "message": str(caught),
            }
    public_name = f"{module_name}.{symbol_name}"
    try:
        value = resolve(module_name, symbol_name)
        result["symbols"][public_name] = {
            "status": "present",
            "callable": callable(value),
            "type": str(type(value)),
        }
    except Exception as caught:
        result["symbols"][public_name] = {
            "status": "missing",
            "message": str(caught),
        }

print(repr(result))

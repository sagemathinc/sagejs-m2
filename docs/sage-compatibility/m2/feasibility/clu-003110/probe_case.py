#!/usr/bin/env python3
"""Run one isolated Sage 10.9 semantic probe for ``clu-003110``."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import resource
import time
from typing import Any, Callable


def native_trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def matrix_payload(value: Any) -> dict[str, Any]:
    return {
        "baseRing": repr(value.base_ring()),
        "nrows": int(value.nrows()),
        "ncols": int(value.ncols()),
        "entries": [int(entry) for entry in value.list()],
    }


def basic(sage: Any) -> dict[str, Any]:
    matrix = sage.matrix(sage.ZZ, 3, 2, [1, -2, 3, 4, -1, 0])
    inserted = matrix.insert_row(1, [7, 8])
    transposed = matrix.transpose()
    return {
        "row": [int(entry) for entry in matrix.row(-1)],
        "column": [int(entry) for entry in matrix.column(-1)],
        "inserted": matrix_payload(inserted),
        "transpose": matrix_payload(transposed),
        "sourceUnchanged": matrix_payload(matrix),
    }


def canonical(sage: Any) -> dict[str, Any]:
    matrix = sage.matrix(sage.ZZ, 3, range(9))
    characteristic = {}
    for algorithm in ("flint", "linbox", "generic"):
        matrix._clear_cache()
        characteristic[algorithm] = repr(matrix.charpoly(algorithm=algorithm))
    minimal = {}
    for algorithm in ("linbox", "generic"):
        matrix._clear_cache()
        minimal[algorithm] = repr(matrix.minpoly(algorithm=algorithm))
    smith, left, right = matrix.smith_form()
    diagonal = [int(entry) for entry in smith.diagonal()]
    return {
        "charpoly": characteristic,
        "minpoly": minimal,
        "pivots": [int(value) for value in matrix.pivots()],
        "smith": {
            "diagonal": diagonal,
            "shape": [int(smith.nrows()), int(smith.ncols())],
            "identity": left * matrix * right == smith,
            "leftDetAbs": abs(int(left.det())),
            "rightDetAbs": abs(int(right.det())),
            "divisibility": all(
                diagonal[index] == 0
                or diagonal[index + 1] % diagonal[index] == 0
                for index in range(len(diagonal) - 1)
            ),
        },
    }


def lattice(sage: Any) -> dict[str, Any]:
    matrix = sage.matrix(sage.ZZ, 3, 3, [1, 2, 3, 4, 5, 7, 8, 9, 11])
    fplll = matrix.BKZ(block_size=2, proof=True)
    ntl = matrix.BKZ(algorithm="NTL", fp="rr", block_size=2)
    reduced = matrix.LLL()
    return {
        "fplll": matrix_payload(fplll),
        "ntl": matrix_payload(ntl),
        "fplllGramDet": int((fplll * fplll.transpose()).det()),
        "ntlGramDet": int((ntl * ntl.transpose()).det()),
        "inputIsReduced": bool(matrix.is_LLL_reduced()),
        "reducedFpLLL": bool(reduced.is_LLL_reduced()),
        "reducedSage": bool(reduced.is_LLL_reduced(algorithm="sage")),
    }


def saturation(sage: Any) -> dict[str, Any]:
    matrix = sage.matrix(sage.ZZ, 2, 3, [1, 2, 3, 4, 5, 6])
    saturated = matrix.saturation()
    index = matrix.index_in_saturation()
    return {
        "index": int(index),
        "saturation": matrix_payload(saturated),
        "inputHnf": matrix_payload(matrix.echelon_form()),
        "saturationHnf": matrix_payload(saturated.echelon_form()),
        "rankPreserved": matrix.rank() == saturated.rank(),
        "rowSpaceContainsInput": matrix.row_space().is_submodule(
            saturated.row_space()
        ),
    }


def units_and_primitive(sage: Any) -> dict[str, Any]:
    unit = sage.matrix(sage.ZZ, 2, [2, 1, 1, 1])
    inverse = unit.inverse_of_unit()
    primitive = sage.matrix(sage.ZZ, 3, [1, 1, 0, 0, 0, 1, 1, 0, 0])
    periodic = sage.matrix(
        sage.ZZ, 4, [[0, 1, 0, 1], [1, 0, 1, 0], [0, 1, 0, 1], [1, 0, 1, 0]]
    )
    negative = sage.matrix(sage.ZZ, 2, [-1, 1, 1, 0])
    non_unit_error = None
    try:
        sage.matrix(sage.ZZ, 2, [2, 1, 0, 1]).inverse_of_unit()
    except Exception as error:  # exact public error contract
        non_unit_error = {"type": type(error).__name__, "message": str(error)}
    return {
        "inverse": matrix_payload(inverse),
        "twoSidedIdentity": unit * inverse == inverse * unit == sage.identity_matrix(sage.ZZ, 2),
        "primitive": bool(primitive.is_primitive()),
        "periodic": bool(periodic.is_primitive()),
        "negative": bool(negative.is_primitive()),
        "nonUnitError": non_unit_error,
    }


def decomposition(sage: Any) -> dict[str, Any]:
    matrix = sage.matrix(sage.ZZ, 2, [3, -2, 0, -2])
    factors = matrix.decomposition()
    rows = []
    for module, irreducible in factors:
        rows.append(
            {
                "basis": matrix_payload(module.basis_matrix()),
                "irreducible": bool(irreducible),
                "rank": int(module.rank()),
            }
        )
    return {
        "charpoly": repr(matrix.charpoly()),
        "factorCount": len(factors),
        "factors": rows,
        "totalRank": sum(row["rank"] for row in rows),
    }


def integer_valued(sage: Any) -> dict[str, Any]:
    matrix = sage.matrix(sage.ZZ, [[1, 0, 1], [1, -2, -1], [10, 0, 0]])
    p_minimal = matrix.p_minimal_polynomials(2)
    minimal, generators = matrix.integer_valued_polynomials_generators()
    return {
        "pMinimal": {str(key): repr(value) for key, value in sorted(p_minimal.items())},
        "minimal": repr(minimal),
        "generators": [repr(value) for value in generators],
        "minimalAnnihilates": minimal(matrix) == 0,
        "generatorsIntegral": [
            all(entry in sage.ZZ for entry in value(matrix).list())
            for value in generators
        ],
    }


CASES: dict[str, Callable[[Any], dict[str, Any]]] = {
    "basic": basic,
    "canonical": canonical,
    "lattice": lattice,
    "saturation": saturation,
    "units-and-primitive": units_and_primitive,
    "decomposition": decomposition,
    "integer-valued": integer_valued,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=sorted(CASES), required=True)
    args = parser.parse_args()
    started_wall = time.perf_counter_ns()
    started_cpu = time.process_time_ns()
    import_started = time.perf_counter_ns()
    from sage import all as sage_all
    from sage.version import version as sage_version

    import_ns = time.perf_counter_ns() - import_started
    native_trace_token()
    case_started = time.perf_counter_ns()
    observations = CASES[args.case](sage_all)
    case_ns = time.perf_counter_ns() - case_started
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(
        json.dumps(
            {
                "schemaVersion": 1,
                "caseId": args.case,
                "status": "passed",
                "operations": {
                    "basic": ["row", "column", "insert_row", "transpose"],
                    "canonical": ["charpoly", "minpoly", "pivots", "smith_form"],
                    "lattice": ["BKZ", "is_LLL_reduced"],
                    "saturation": ["saturation", "index_in_saturation"],
                    "units-and-primitive": ["inverse_of_unit", "is_primitive"],
                    "decomposition": ["decomposition"],
                    "integer-valued": [
                        "p_minimal_polynomials",
                        "integer_valued_polynomials_generators",
                    ],
                }[args.case],
                "observations": observations,
                "timing": {
                    "importNanoseconds": import_ns,
                    "caseNanoseconds": case_ns,
                    "wallNanoseconds": time.perf_counter_ns() - started_wall,
                    "cpuNanoseconds": time.process_time_ns() - started_cpu,
                },
                "maxRssKilobytes": usage.ru_maxrss,
                "runtime": {
                    "python": platform.python_version(),
                    "sage": sage_version,
                    "machine": platform.machine(),
                },
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

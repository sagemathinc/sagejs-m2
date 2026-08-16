#!/usr/bin/env python3
"""Run normalized Sage 10.9 semantics for all ``clu-002493`` operations."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import resource
import sys
import time
from itertools import combinations
from numbers import Integral, Real
from typing import Any, Callable


def jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, Integral):
        return int(value)
    if isinstance(value, Real):
        return float(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return repr(value)


def canonical(value: Any) -> bytes:
    return json.dumps(jsonable(value), sort_keys=True, separators=(",", ":")).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def trace_token(environment_name: str) -> None:
    token = os.environ.get(environment_name)
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def exception(call: Callable[[], Any]) -> dict[str, str]:
    try:
        value = call()
    except Exception as error:  # noqa: BLE001 - exact public error contract
        return {"type": type(error).__name__, "message": str(error)}
    return {"type": "none", "message": repr(value)}


def matrix_rows(value: Any) -> list[list[int]]:
    if hasattr(value, "nrows"):
        return [
            [int(value[i, j]) for j in range(value.ncols())]
            for i in range(value.nrows())
        ]
    return [[int(item) for item in row] for row in value]


def matrix_result(value: Any) -> dict[str, Any]:
    rows = matrix_rows(value)
    return {
        "rows": len(rows),
        "columns": len(rows[0]) if rows else 0,
        "entriesSha256": digest(rows),
        "firstRows": rows[:2],
    }


def captured(call: Callable[[], Any]) -> tuple[str, Any]:
    try:
        return "value", call()
    except Exception as error:  # noqa: BLE001 - exact public error contract
        return "error", error


def captured_result(value: tuple[str, Any]) -> dict[str, Any]:
    status, payload = value
    if status == "error":
        return {
            "status": status,
            "type": type(payload).__name__,
            "message": str(payload),
        }
    return {"status": status, "repr": repr(payload)}


def prepare(public_name: str) -> tuple[Callable[[], Any], Callable[[Any], Any]]:
    from sage.all import GF, Zmod, designs, graphs, matrix
    from sage.groups.additive_abelian.additive_abelian_group import AdditiveAbelianGroup
    from sage.rings.integer_ring import ZZ

    if public_name.endswith("MOLS_handbook_data.lower_bound"):
        from sage.combinat.designs.MOLS_handbook_data import lower_bound

        return (
            lambda: {
                "values": [[n, int(lower_bound(n))] for n in (0, 60, 7968, 9999)],
                "negative": exception(lambda: lower_bound(-1)),
                "tooLarge": exception(lambda: lower_bound(10000)),
            },
            lambda value: value,
        )

    if public_name.endswith("covering_array.Kleitman_Spencer_Katona"):
        from sage.combinat.designs.covering_array import Kleitman_Spencer_Katona
        from sage.combinat.designs.designs_pyx import is_covering_array

        def call() -> Any:
            return Kleitman_Spencer_Katona(5), captured(
                lambda: Kleitman_Spencer_Katona(2)
            )

        def summarize(value: Any) -> Any:
            array, invalid = value
            return {
                "array": matrix_result(array),
                "certificate": bool(is_covering_array(array, strength=2, levels=2)),
                "invalid": captured_result(invalid),
            }

        return call, summarize

    if public_name.endswith("database.HigmanSimsDesign"):
        from sage.combinat.designs.database import HigmanSimsDesign

        def summarize(value: Any) -> Any:
            status, payload = value
            if status == "error":
                return captured_result(value)
            blocks = [sorted(map(int, block)) for block in payload.blocks()]
            return {
                "status": status,
                "points": int(payload.num_points()),
                "blocks": len(blocks),
                "blockSize": len(blocks[0]),
                "blocksSha256": digest(sorted(blocks)),
                "designParameters": list(
                    map(int, payload.is_t_design(return_parameters=1))
                ),
            }

        return lambda: captured(HigmanSimsDesign), summarize

    if public_name.endswith("database.MOLS_10_2") or public_name.endswith(
        "database.MOLS_12_5"
    ):
        from sage.combinat.designs.database import MOLS_10_2, MOLS_12_5
        from sage.combinat.designs.latin_squares import (
            are_mutually_orthogonal_latin_squares,
        )

        function = MOLS_10_2 if public_name.endswith("MOLS_10_2") else MOLS_12_5

        def summarize(value: Any) -> Any:
            rows = [matrix_rows(item) for item in value]
            return {
                "count": len(rows),
                "order": len(rows[0]),
                "matricesSha256": digest(rows),
                "latin": all(
                    all(sorted(row) == list(range(len(square))) for row in square)
                    and all(
                        sorted(square[i][j] for i in range(len(square)))
                        == list(range(len(square)))
                        for j in range(len(square))
                    )
                    for square in rows
                ),
                "mutuallyOrthogonal": bool(
                    are_mutually_orthogonal_latin_squares(value)
                ),
            }

        return function, summarize

    if public_name.endswith("designs_pyx.is_covering_array"):
        from sage.combinat.designs.designs_pyx import is_covering_array

        valid = [[0, 0, 0], [0, 1, 1], [1, 0, 1], [1, 1, 0]]
        invalid = valid[:-1]
        return (
            lambda: {
                "valid": bool(is_covering_array(valid, strength=2, levels=2)),
                "parameters": is_covering_array(valid, parameters=True),
                "invalid": bool(is_covering_array(invalid, strength=2, levels=2)),
                "ragged": exception(lambda: is_covering_array([[0, 1], [0]])),
            },
            lambda value: value,
        )

    if public_name.endswith("designs_pyx.is_difference_matrix"):
        from sage.combinat.designs.designs_pyx import is_difference_matrix

        group = GF(5)
        columns = [
            [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            [0, 1, 2, 3, 4, 2, 3, 4, 0, 1],
            [0, 2, 4, 1, 3, 3, 0, 2, 4, 1],
        ]
        valid = [[group(item) for item in row] for row in zip(*columns)]
        invalid = [row[:] for row in valid]
        invalid[-1][-1] = group(0)
        return (
            lambda: {
                "valid": bool(is_difference_matrix(valid, group, 3, 2)),
                "invalid": bool(is_difference_matrix(invalid, group, 3, 2)),
                "wrongK": bool(is_difference_matrix(valid, group, 2, 2)),
            },
            lambda value: value,
        )

    if public_name.endswith("designs_pyx.is_group_divisible_design"):
        from sage.combinat.designs.designs_pyx import is_group_divisible_design

        groups = [[0, 1], [2, 3]]
        blocks = [[a, b] for a in groups[0] for b in groups[1]]
        return (
            lambda: {
                "valid": bool(
                    is_group_divisible_design(groups, blocks, 4, G=[2], K=[2])
                ),
                "wrongLambda": bool(
                    is_group_divisible_design(groups, blocks, 4, G=[2], K=[2], lambd=2)
                ),
                "duplicate": bool(
                    is_group_divisible_design(groups, [[0, 0]], 4, G=[2], K=[2])
                ),
            },
            lambda value: value,
        )

    if public_name.endswith("designs_pyx.is_orthogonal_array"):
        from sage.combinat.designs.designs_pyx import is_orthogonal_array

        valid = [[a, b, (a + b) % 2] for a in range(2) for b in range(2)]
        invalid = [row[:] for row in valid]
        invalid[-1][-1] = 0
        return (
            lambda: {
                "valid": bool(is_orthogonal_array(valid, 3, 2)),
                "wrongN": bool(is_orthogonal_array(valid, 3, 3)),
                "invalid": bool(is_orthogonal_array(invalid, 3, 2)),
                "strengthThree": exception(
                    lambda: is_orthogonal_array(valid, 3, 2, t=3)
                ),
            },
            lambda value: value,
        )

    if public_name.endswith("designs_pyx.is_pairwise_balanced_design"):
        from sage.combinat.designs.designs_pyx import is_pairwise_balanced_design

        valid = [list(pair) for pair in combinations(range(4), 2)]
        return (
            lambda: {
                "valid": bool(is_pairwise_balanced_design(valid, 4, K=[2])),
                "missing": bool(is_pairwise_balanced_design(valid[:-1], 4, K=[2])),
                "duplicatePoint": bool(is_pairwise_balanced_design([[0, 0]], 4, K=[2])),
            },
            lambda value: value,
        )

    if public_name.endswith("designs_pyx.is_projective_plane"):
        from sage.combinat.designs.designs_pyx import is_projective_plane

        blocks = [
            [0, 1, 2],
            [0, 3, 4],
            [0, 5, 6],
            [1, 3, 5],
            [1, 4, 6],
            [2, 3, 6],
            [2, 4, 5],
        ]
        invalid = [row[:] for row in blocks]
        invalid[0][-1] = 3
        return (
            lambda: {
                "valid": bool(is_projective_plane(blocks)),
                "invalid": bool(is_projective_plane(invalid)),
                "singleton": bool(is_projective_plane([[1]])),
            },
            lambda value: value,
        )

    if public_name.endswith("designs_pyx.is_quasi_difference_matrix"):
        from sage.combinat.designs.designs_pyx import is_quasi_difference_matrix

        group = GF(5)
        columns = [
            [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
            [0, 1, 2, 3, 4, 2, 3, 4, 0, 1],
            [0, 2, 4, 1, 3, 3, 0, 2, 4, 1],
        ]
        valid = [[group(item) for item in row] for row in zip(*columns)]
        return (
            lambda: {
                "valid": bool(is_quasi_difference_matrix(valid, group, 3, 2, 2, 0)),
                "wrongLambda": bool(
                    is_quasi_difference_matrix(valid, group, 3, 1, 2, 0)
                ),
            },
            lambda value: value,
        )

    if public_name.endswith(
        "difference_family.hadamard_difference_set_product_parameters"
    ):
        from sage.combinat.designs.difference_family import (
            hadamard_difference_set_product_parameters,
        )

        return (
            lambda: {
                "eight": hadamard_difference_set_product_parameters(ZZ(8)),
                "eighteen": hadamard_difference_set_product_parameters(ZZ(18)),
                "invalid": exception(
                    lambda: hadamard_difference_set_product_parameters(ZZ(7))
                ),
            },
            lambda value: value,
        )

    if public_name.endswith("difference_family.hadamard_difference_set_product"):
        from sage.combinat.designs.difference_family import (
            hadamard_difference_set_product,
            is_difference_family,
        )

        group, blocks = designs.difference_family(16, 6, 2)

        def summarize(value: Any) -> Any:
            output_group, output_blocks = value
            normalized = [[repr(item) for item in block] for block in output_blocks]
            return {
                "groupOrder": int(output_group.cardinality()),
                "blockSizes": [len(block) for block in output_blocks],
                "blocksSha256": digest(normalized),
                "certificate": bool(
                    is_difference_family(output_group, output_blocks, 256, 120, 56)
                ),
            }

        return lambda: hadamard_difference_set_product(
            group, blocks, group, blocks
        ), summarize

    if public_name.endswith("difference_family.is_difference_family"):
        from sage.combinat.designs.difference_family import is_difference_family

        group = Zmod(21)
        valid = [[group(item) for item in [0, 1, 4, 14, 16]]]
        invalid = [[group(item) for item in [0, 1, 4, 14, 15]]]
        return (
            lambda: {
                "valid": bool(is_difference_family(group, valid, 21, 5, 1)),
                "inferred": bool(is_difference_family(group, valid)),
                "invalid": bool(is_difference_family(group, invalid, 21, 5, 1)),
            },
            lambda value: value,
        )

    if public_name.endswith("difference_family.is_fixed_relative_difference_set"):
        from sage.combinat.designs.difference_family import (
            is_fixed_relative_difference_set,
        )

        group = AdditiveAbelianGroup([15])
        fixed = [group[index] for index in (1, 2, 4, 8)]
        not_fixed = [group[index] for index in (1, 2, 3, 4)]
        return (
            lambda: {
                "fixed": bool(is_fixed_relative_difference_set(fixed, 2)),
                "notFixed": bool(is_fixed_relative_difference_set(not_fixed, 4)),
                "empty": bool(is_fixed_relative_difference_set([], 2)),
            },
            lambda value: value,
        )

    if public_name.endswith("difference_family.is_relative_difference_set"):
        from sage.combinat.designs.difference_family import (
            _get_submodule_of_order,
            is_relative_difference_set,
        )

        group = AdditiveAbelianGroup([4])
        subgroup = _get_submodule_of_order(group, 2)
        valid = [group[0], group[1]]
        invalid = [group[0], group[2]]
        return (
            lambda: {
                "valid": bool(
                    is_relative_difference_set(valid, group, subgroup, (2, 2, 2, 1))
                ),
                "invalid": bool(
                    is_relative_difference_set(invalid, group, subgroup, (2, 2, 2, 1))
                ),
                "wrongParameters": bool(
                    is_relative_difference_set(valid, group, subgroup, (2, 2, 2, 2))
                ),
            },
            lambda value: value,
        )

    if public_name.endswith("difference_family.is_supplementary_difference_set"):
        from sage.combinat.designs.difference_family import (
            is_supplementary_difference_set,
        )

        group = Zmod(3)
        sets = [[group(1)], [group(1)]]
        return (
            lambda: {
                "valid": bool(is_supplementary_difference_set(sets, lmbda=0, G=group)),
                "wrongLambda": bool(
                    is_supplementary_difference_set(sets, lmbda=1, G=group)
                ),
                "missingParameters": exception(
                    lambda: is_supplementary_difference_set(sets, lmbda=0)
                ),
            },
            lambda value: value,
        )

    if public_name.endswith("difference_family.mcfarland_1973_construction"):
        from sage.combinat.designs.difference_family import (
            is_difference_family,
            mcfarland_1973_construction,
        )

        def summarize(value: Any) -> Any:
            group, blocks = value
            return {
                "groupOrder": int(group.cardinality()),
                "blockSizes": [len(block) for block in blocks],
                "blocksSha256": digest(
                    [[repr(item) for item in block] for block in blocks]
                ),
                "certificate": bool(is_difference_family(group, blocks, 16, 6, 2)),
            }

        return lambda: mcfarland_1973_construction(2, 1), summarize

    if public_name.endswith("gen_quadrangles_with_spread.is_GQ_with_spread"):
        from sage.combinat.designs.gen_quadrangles_with_spread import (
            dual_GQ_ovoid,
            generalised_quadrangle_hermitian_with_ovoid,
            is_GQ_with_spread,
        )

        quadrangle = dual_GQ_ovoid(*generalised_quadrangle_hermitian_with_ovoid(2))
        return (
            lambda: {
                "inferred": bool(is_GQ_with_spread(*quadrangle)),
                "exact": bool(is_GQ_with_spread(*quadrangle, s=2, t=4)),
                "wrongS": bool(is_GQ_with_spread(*quadrangle, s=3)),
            },
            lambda value: value,
        )

    if public_name.endswith("group_divisible_designs.GroupDivisibleDesign"):
        from sage.combinat.designs.group_divisible_designs import GroupDivisibleDesign

        groups = [[0, 1], [2, 3], [4, 5]]
        blocks = [[a, b, c] for a in groups[0] for b in groups[1] for c in groups[2]]

        def summarize(value: Any) -> Any:
            return {
                "repr": repr(value),
                "points": int(value.num_points()),
                "blocks": len(value.blocks()),
                "groups": [sorted(map(int, group)) for group in value.groups()],
            }

        return lambda: GroupDivisibleDesign(6, groups, blocks), summarize

    if public_name.endswith("group_divisible_designs.GroupDivisibleDesign.groups"):
        from sage.combinat.designs.group_divisible_designs import GroupDivisibleDesign

        groups = [[0, 1], [2, 3], [4, 5]]
        blocks = [[a, b, c] for a in groups[0] for b in groups[1] for c in groups[2]]
        design = GroupDivisibleDesign(6, groups, blocks)
        return lambda: design.groups(), lambda value: [
            sorted(map(int, group)) for group in value
        ]

    if public_name.endswith("latin_squares.latin_square_product"):
        from sage.combinat.designs.latin_squares import latin_square_product

        square = matrix(ZZ, [[0, 1], [1, 0]])

        def summarize(value: Any) -> Any:
            rows = matrix_rows(value)
            symbols = list(range(len(rows)))
            return {
                "matrix": matrix_result(value),
                "latin": all(sorted(row) == symbols for row in rows)
                and all(
                    sorted(rows[i][j] for i in range(len(rows))) == symbols
                    for j in symbols
                ),
            }

        return lambda: latin_square_product(square, square), summarize

    if public_name.endswith("orthogonal_arrays.incomplete_orthogonal_array"):
        from sage.combinat.designs.designs_pyx import is_orthogonal_array
        from sage.combinat.designs.orthogonal_arrays import incomplete_orthogonal_array

        def call() -> Any:
            return (
                incomplete_orthogonal_array(3, 3, [1, 1, 1]),
                incomplete_orthogonal_array(3, 3, [1, 1, 1], existence=True),
                captured(lambda: incomplete_orthogonal_array(4, 3, [1, 1])),
            )

        def summarize(value: Any) -> Any:
            array, exists, impossible = value
            filled = list(array) + [[0, 0, 0], [1, 1, 1], [2, 2, 2]]
            return {
                "array": matrix_result(array),
                "exists": bool(exists),
                "completionCertificate": bool(is_orthogonal_array(filled, 3, 3, 2)),
                "impossible": captured_result(impossible),
            }

        return call, summarize

    if public_name.endswith("orthogonal_arrays.is_transversal_design"):
        from sage.combinat.designs.orthogonal_arrays import is_transversal_design

        design = designs.transversal_design(3, 2)
        return (
            lambda: {
                "valid": bool(is_transversal_design(design, 3, 2)),
                "wrong": bool(is_transversal_design(design, 4, 2)),
            },
            lambda value: value,
        )

    if public_name.endswith("orthogonal_arrays.largest_available_k"):
        from sage.combinat.designs.orthogonal_arrays import largest_available_k

        return (
            lambda: {
                "values": [
                    [n, int(largest_available_k(n))] for n in (0, 1, 10, 27, 100)
                ],
                "negative": exception(lambda: largest_available_k(-1)),
            },
            lambda value: value,
        )

    if public_name.endswith("orthogonal_arrays_find_recursive.int_as_sum"):
        from sage.combinat.designs.orthogonal_arrays_find_recursive import int_as_sum

        return (
            lambda: {
                "twentyOne": int_as_sum(21, [5, 12], 100),
                "twentyFour": int_as_sum(24, [5, 12], 100),
                "impossible": int_as_sum(1, [5, 12], 100),
                "bounded": int_as_sum(24, [5, 12], 1),
            },
            lambda value: value,
        )

    if public_name.endswith("resolvable_bibd.kirkman_triple_system"):
        from sage.combinat.designs.resolvable_bibd import kirkman_triple_system

        def call() -> Any:
            return (
                kirkman_triple_system(9),
                kirkman_triple_system(9, existence=True),
                kirkman_triple_system(7, existence=True),
                captured(lambda: kirkman_triple_system(7)),
            )

        def summarize(value: Any) -> Any:
            design, exists, impossible_exists, impossible = value
            resolution = design.is_resolvable(1)
            return {
                "points": int(design.num_points()),
                "blocks": len(design.blocks()),
                "blockSizes": sorted({len(block) for block in design.blocks()}),
                "resolvable": bool(resolution[0]),
                "classSizes": [len(row) for row in resolution[1]],
                "exists": bool(exists),
                "impossibleExists": bool(impossible_exists),
                "impossible": captured_result(impossible),
            }

        return call, summarize

    if public_name.endswith("twographs.is_twograph"):
        from sage.combinat.designs.twographs import TwoGraph, is_twograph

        positive = graphs.PetersenGraph().twograph()
        negative = TwoGraph([[1, 2, 3], [1, 2, 4]])
        return (
            lambda: {
                "positive": bool(is_twograph(positive)),
                "negative": bool(is_twograph(negative)),
            },
            lambda value: value,
        )

    raise RuntimeError(f"no case for {public_name}")


def benchmark() -> list[dict[str, Any]]:
    from sage.combinat.designs.covering_array import Kleitman_Spencer_Katona
    from sage.combinat.designs.designs_pyx import is_orthogonal_array

    output = []
    for order in (3, 5, 7, 11):
        array = [[a, b, (a + b) % order] for a in range(order) for b in range(order)]
        started = time.perf_counter_ns()
        value = bool(is_orthogonal_array(array, 3, order))
        elapsed = time.perf_counter_ns() - started
        output.append(
            {
                "workload": "is_orthogonal_array",
                "order": order,
                "rows": order * order,
                "constructionExcluded": True,
                "elapsedNanoseconds": elapsed,
                "outputSha256": digest(value),
            }
        )
    for rows in (5, 7, 9, 11):
        started = time.perf_counter_ns()
        value = Kleitman_Spencer_Katona(rows)
        elapsed = time.perf_counter_ns() - started
        normalized = matrix_rows(value)
        output.append(
            {
                "workload": "Kleitman_Spencer_Katona",
                "rows": rows,
                "columns": len(normalized[0]),
                "elapsedNanoseconds": elapsed,
                "outputSha256": digest(normalized),
            }
        )
    return output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    args = parser.parse_args()
    import sage.all  # noqa: F401
    from sage.version import version

    scope_path = os.environ.get("M2_SCOPE_PATH")
    if scope_path is None:
        raise RuntimeError("M2_SCOPE_PATH is required")
    scope = json.loads(open(scope_path).read())
    names = scope["selectedPublicNames"]
    if args.case and args.case not in names:
        raise SystemExit(f"unknown case: {args.case}")
    selected = [args.case] if args.case else names
    results = []
    for public_name in selected:
        call, summarize = prepare(public_name)
        trace_token("M2_FEASIBILITY_TRACE_TOKEN")
        started = time.perf_counter_ns()
        raw = call()
        elapsed = time.perf_counter_ns() - started
        trace_token("M2_NATIVE_TRACE_INITIAL_TOKEN")
        result = jsonable(summarize(raw))
        results.append(
            {
                "publicName": public_name,
                "result": result,
                "resultSha256": digest(result),
                "elapsedNanoseconds": elapsed,
            }
        )
    print(
        json.dumps(
            {
                "schemaVersion": 1,
                "artifactKind": "sagejs-m2-designs-sage-run",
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

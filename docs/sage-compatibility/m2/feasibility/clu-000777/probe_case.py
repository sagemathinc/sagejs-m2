#!/usr/bin/env python3
"""Run one isolated Sage 10.9 observation of all selected operations."""

from __future__ import annotations

import hashlib
import json
import resource
import sys
import time
from collections import Counter
from typing import Any, Callable


CLUSTER_ID = "clu-000777"
SELECTED_MODULE = "sage.matrix.matrix_polynomial_dense"
PROVIDERS = (
    "sage.libs.pari",
    "cypari2",
    "sage.interfaces.singular",
    "sage.libs.singular",
)


def normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): normalize(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, str):
        return value
    if hasattr(value, "nrows") and hasattr(value, "ncols"):
        return {
            "kind": "matrix",
            "type": f"{type(value).__module__}.{type(value).__name__}",
            "baseRing": str(value.base_ring()),
            "shape": [int(value.nrows()), int(value.ncols())],
            "rows": [
                [str(value[i, j]) for j in range(value.ncols())]
                for i in range(value.nrows())
            ],
        }
    try:
        return int(value)
    except (TypeError, ValueError):
        return str(value)


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        normalize(value), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def error(callback: Callable[[], Any]) -> dict[str, str]:
    try:
        callback()
    except Exception as caught:  # exact public error is evidence
        return {"type": type(caught).__name__, "message": str(caught)}
    raise RuntimeError("expected callback to fail")


def main() -> None:
    import sage.all  # noqa: F401 - initialize the pinned Sage graph
    from sage.all import GF, matrix
    from sage.version import version as sage_version

    field = GF(7)
    ring = field["x"]
    x = ring.gen()
    basic = matrix(
        ring,
        [
            [x**3 + 5 * x**2 + 5 * x + 1, 5, 6 * x + 4, 0],
            [6 * x**2 + 3 * x + 1, 1, 2, 0],
            [
                2 * x**3 + 4 * x**2 + 6 * x + 4,
                5 * x + 1,
                2 * x**2 + 5 * x + 5,
                x**2 + 5 * x + 6,
            ],
        ],
    )
    popov_input = matrix(
        ring,
        [
            [6 * x + 4, 5 * x**3 + 5 * x, 6 * x**2 + 2 * x + 2],
            [
                4 * x**2 + 5 * x + 2,
                x**4 + 5 * x**2 + 2 * x + 4,
                4 * x**3 + 6 * x**2 + 6 * x + 5,
            ],
        ],
    )
    interpolant_input = matrix(
        ring,
        [
            [5 * x**3 + 4 * x**2 + 4 * x + 6, 5 * x**3 + 5 * x**2 + 5],
            [2 * x**3 + 2 * x**2 + 2 * x + 3, 3 * x**3 + 6 * x + 4],
            [x**2 + 6 * x + 3, 5 * x**3 + 2 * x**2 + 3 * x],
        ],
    )
    points = [[field(3), field(0), field(6), field(3)], [field(1), field(1), field(1)]]
    mod1 = (x - 3) * x * (x - 6) * (x - 3)
    mod2 = (x - 1) ** 3
    kernel_target = matrix(ring, [[1], [x], [x**2]])
    kernel_basis = matrix(ring, [[x, -1, 0], [0, x, -1]])
    relation_modulus = matrix.diagonal([x**4, x**3], sparse=False)
    relation_input = matrix(
        ring,
        [
            [5 * x**3 + 4 * x**2 + 4 * x + 6, 5 * x**2 + 4 * x + 1],
            [2 * x**2 + 2 * x + 3, 6 * x**2 + 6 * x + 3],
            [4 * x**3 + x + 1, 4 * x**2 + 2 * x + 3],
        ],
    )

    def case_class() -> Any:
        return {
            "type": f"{type(basic).__module__}.{type(basic).__name__}",
            "baseRing": str(basic.base_ring()),
            "shape": list(basic.dimensions()),
            "dense": not basic.is_sparse(),
        }

    def case_coefficient_matrix() -> Any:
        return {
            "scalar": basic.coefficient_matrix(2),
            "constantAgrees": basic.coefficient_matrix(0) == basic.constant_matrix(),
            "rowWise": basic.coefficient_matrix([3, 2, 1]),
            "columnWise": basic.coefficient_matrix([2, 0, 1, 3], row_wise=False),
            "negative": basic.coefficient_matrix([-1, 0, 1, 3], row_wise=False),
            "badRowLength": error(lambda: basic.coefficient_matrix([2, 1, 1, 2])),
        }

    def case_constant_matrix() -> Any:
        return basic.constant_matrix()

    def case_degree() -> Any:
        return {
            "nonzero": basic.degree(),
            "zero": matrix(ring, 2, 3).degree(),
            "empty": matrix(ring, 3, 0).degree(),
        }

    def case_degree_matrix() -> Any:
        short = basic[:2, :3]
        return {
            "default": short.degree_matrix(),
            "shiftedRows": short.degree_matrix(shifts=[-2, 1, 2]),
            "shiftedColumns": short.degree_matrix(shifts=[-1, 2], row_wise=False),
            "badShift": error(lambda: short.degree_matrix(shifts=[1], row_wise=False)),
        }

    def case_row_degrees() -> Any:
        short = matrix(ring, [[3 * x + 1, 0, 1], [x**3 + 3, 0, 0], [0, 0, 0]])
        return {
            "default": short.row_degrees(),
            "shifted": short.row_degrees(shifts=[-2, 1, 2]),
            "rowEmpty": matrix(ring, 0, 3).row_degrees(),
            "columnEmpty": matrix(ring, 3, 0).row_degrees(),
        }

    def case_leading_matrix() -> Any:
        short = matrix(ring, [[3 * x + 1, 0, 1], [x**3 + 3, 0, 0]])
        return {
            "default": short.leading_matrix(),
            "shifted": short.leading_matrix(shifts=[0, 1, 2]),
            "columnWise": short.leading_matrix(shifts=[-1, 2], row_wise=False),
        }

    def case_leading_positions() -> Any:
        return {
            "default": popov_input.leading_positions(return_degree=True),
            "shifted": popov_input.leading_positions(
                shifts=[0, 2, 4], return_degree=True
            ),
            "columnWise": popov_input.leading_positions(
                row_wise=False, return_degree=True
            ),
        }

    def case_is_weak_popov() -> Any:
        weak = popov_input.weak_popov_form(ordered=True)
        return {
            "input": popov_input.is_weak_popov(),
            "output": weak.is_weak_popov(ordered=True),
            "withShift": weak.is_weak_popov(shifts=[0, 0, 0], ordered=True),
        }

    def case_is_popov() -> Any:
        canonical = popov_input.popov_form()
        permuted = canonical.__copy__()
        permuted.swap_rows(0, 1)
        return {
            "input": popov_input.is_popov(),
            "canonical": canonical.is_popov(),
            "permutationAllowed": permuted.is_popov(up_to_permutation=True),
        }

    def case_weak_popov_form() -> Any:
        weak, transform = popov_input.weak_popov_form(transformation=True, ordered=True)
        return {
            "basis": weak,
            "transform": transform,
            "certificate": transform * popov_input == weak,
            "ordered": weak.is_weak_popov(ordered=True),
            "columnTransposeAgrees": (
                popov_input.weak_popov_form()
                == popov_input.transpose().weak_popov_form(row_wise=False).transpose()
            ),
        }

    def case_reduced_form() -> Any:
        reduced, transform = popov_input.reduced_form(transformation=True)
        return {
            "basis": reduced,
            "transform": transform,
            "certificate": transform * popov_input == reduced,
            "reduced": reduced.is_reduced(),
            "weakPopov": reduced.is_weak_popov(),
        }

    def case_minimal_interpolant_basis() -> Any:
        basis = interpolant_input.minimal_interpolant_basis(
            points, shifts=[0, 0, 0], normal_form=True
        )
        product = basis * interpolant_input
        return {
            "basis": basis,
            "popov": basis.is_popov(),
            "firstModulusCertificate": product[:, 0] % mod1 == 0,
            "secondModulusCertificate": product[:, 1] % mod2 == 0,
            "determinantCertificate": basis.det() == mod1 * mod2,
            "badPoints": error(
                lambda: interpolant_input.minimal_interpolant_basis([points[0]])
            ),
        }

    def case_is_minimal_kernel_basis() -> Any:
        incomplete = matrix(ring, [[x**2, 0, -1], [0, x, -1]])
        return {
            "valid": kernel_basis.is_minimal_kernel_basis(kernel_target),
            "incomplete": incomplete.is_minimal_kernel_basis(kernel_target),
            "columnWise": matrix(
                ring, [[-x, -(x**2)], [1, 0], [0, 1]]
            ).is_minimal_kernel_basis(
                kernel_target.transpose(),
                row_wise=False,
                normal_form=True,
                shifts=[0, 1, 2],
            ),
        }

    def case_minimal_relation_basis() -> Any:
        shifts = [-1, 2, 0]
        basis = relation_input.minimal_relation_basis(
            relation_modulus, shifts=shifts, normal_form=True
        )
        approximant = relation_input.minimal_approximant_basis(
            [4, 3], shifts=shifts, normal_form=True
        )
        _quotient, remainder = (basis * relation_input).right_quo_rem(relation_modulus)
        return {
            "basis": basis,
            "approximantAgrees": basis == approximant,
            "popov": basis.is_popov(shifts=shifts),
            "zeroRemainder": remainder == 0,
            "badModulus": error(
                lambda: relation_input.minimal_relation_basis(matrix(ring, 1, 1))
            ),
        }

    cases: list[tuple[str, str, Callable[[], Any]]] = [
        ("class", "Matrix_polynomial_dense", case_class),
        ("coefficient-matrix", "coefficient_matrix", case_coefficient_matrix),
        ("constant-matrix", "constant_matrix", case_constant_matrix),
        ("degree", "degree", case_degree),
        ("degree-matrix", "degree_matrix", case_degree_matrix),
        ("row-degrees", "row_degrees", case_row_degrees),
        ("leading-matrix", "leading_matrix", case_leading_matrix),
        ("leading-positions", "leading_positions", case_leading_positions),
        ("is-weak-popov", "is_weak_popov", case_is_weak_popov),
        ("is-popov", "is_popov", case_is_popov),
        ("weak-popov-form", "weak_popov_form", case_weak_popov_form),
        ("reduced-form", "reduced_form", case_reduced_form),
        (
            "minimal-interpolant-basis",
            "minimal_interpolant_basis",
            case_minimal_interpolant_basis,
        ),
        (
            "is-minimal-kernel-basis",
            "is_minimal_kernel_basis",
            case_is_minimal_kernel_basis,
        ),
        (
            "minimal-relation-basis",
            "minimal_relation_basis",
            case_minimal_relation_basis,
        ),
    ]

    results = []
    all_provider_calls: Counter[str] = Counter()
    for case_id, operation, callback in cases:
        source_calls: Counter[str] = Counter()
        provider_calls: Counter[str] = Counter()
        modules_before = set(sys.modules)

        def profiler(frame: Any, event: str, argument: Any) -> None:
            if event not in {"call", "c_call"}:
                return
            module = str(frame.f_globals.get("__name__", ""))
            callee_module = ""
            if module == SELECTED_MODULE:
                source_calls[f"{frame.f_code.co_name}:{frame.f_lineno}"] += 1
            if event == "c_call":
                callee_module = str(getattr(argument, "__module__", ""))
                callee_name = str(
                    getattr(argument, "__qualname__", getattr(argument, "__name__", ""))
                )
                callee_self = getattr(argument, "__self__", None)
                if (
                    callee_module == SELECTED_MODULE
                    or type(callee_self).__module__ == SELECTED_MODULE
                ):
                    source_calls[f"c_call:{callee_name}"] += 1
            for provider in PROVIDERS:
                if module == provider or module.startswith(provider + "."):
                    provider_calls[provider] += 1
                if event == "c_call" and (
                    callee_module == provider
                    or callee_module.startswith(provider + ".")
                ):
                    provider_calls[provider] += 1

        sys.setprofile(profiler)
        started = time.perf_counter_ns()
        value = callback()
        elapsed = time.perf_counter_ns() - started
        sys.setprofile(None)
        modules_after = set(sys.modules)
        all_provider_calls.update(provider_calls)
        results.append(
            {
                "caseId": case_id,
                "operation": operation,
                "result": normalize(value),
                "resultSha256": canonical_hash(value),
                "elapsedNanoseconds": elapsed,
                "sourceCalls": dict(sorted(source_calls.items())),
                "providerCalls": dict(sorted(provider_calls.items())),
                "providerModulesImported": sorted(
                    module
                    for module in modules_after - modules_before
                    if any(
                        module == item or module.startswith(item + ".")
                        for item in PROVIDERS
                    )
                ),
            }
        )

    benchmark = []
    benchmark_workloads: list[tuple[str, int | None, Callable[[], Any]]] = [
        (
            "structural-suite",
            size,
            lambda size=size: (
                matrix(
                    ring,
                    size,
                    size,
                    lambda i, j: (i + j + 1) + x ** (1 + ((3 * i + j) % 4)),
                ).degree_matrix(),
                matrix(
                    ring,
                    size,
                    size,
                    lambda i, j: (i + j + 1) + x ** (1 + ((3 * i + j) % 4)),
                ).row_degrees(),
                matrix(
                    ring,
                    size,
                    size,
                    lambda i, j: (i + j + 1) + x ** (1 + ((3 * i + j) % 4)),
                ).leading_matrix(),
            ),
        )
        for size in (1, 2, 4, 8, 16)
    ]
    benchmark_workloads.extend(
        [
            ("weak-popov-form", 2, lambda: popov_input.weak_popov_form(ordered=True)),
            (
                "minimal-interpolant-basis",
                3,
                lambda: interpolant_input.minimal_interpolant_basis(
                    points, normal_form=True
                ),
            ),
            (
                "minimal-relation-basis",
                3,
                lambda: relation_input.minimal_relation_basis(
                    relation_modulus, normal_form=True
                ),
            ),
        ]
    )
    for name, size, callback in benchmark_workloads:
        started = time.perf_counter_ns()
        value = callback()
        benchmark.append(
            {
                "workload": name,
                "size": size,
                "elapsedNanoseconds": time.perf_counter_ns() - started,
                "outputSha256": canonical_hash(value),
            }
        )

    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-matrix-polynomial-dense-sage-run",
        "clusterId": CLUSTER_ID,
        "sageVersion": sage_version,
        "pythonVersion": sys.version.split()[0],
        "cases": results,
        "providerSummary": {
            "calls": dict(sorted(all_provider_calls.items())),
            "modulesLoaded": sorted(
                module
                for module in sys.modules
                if any(
                    module == item or module.startswith(item + ".")
                    for item in PROVIDERS
                )
            ),
        },
        "benchmark": benchmark,
        "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

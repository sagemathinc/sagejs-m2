#!/usr/bin/env python3
"""Run one isolated pinned-Sage semantic case for ``clu-005565``."""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import platform
import resource
import statistics
import sys
import time
from collections import Counter
from typing import Any, Callable


SOURCE_SUFFIX = "/sage/homology/graded_resolution.py"


def trace_case_phase() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if not token:
        return
    setter = ctypes.CDLL(None).m2_trace_set_token
    setter.argtypes = [ctypes.c_char_p]
    setter.restype = None
    setter(token.encode("ascii"))


def error(function: Callable[[], Any]) -> dict[str, str] | None:
    try:
        function()
    except Exception as exception:  # exact public boundary is recorded
        return {"type": type(exception).__name__, "message": str(exception)}
    return None


def shifts_json(resolution: Any, last: int) -> list[list[Any]]:
    answer = []
    for index in range(last + 1):
        row = []
        for value in resolution.shifts(index):
            if hasattr(value, "list"):
                row.append([int(item) for item in value.list()])
            else:
                row.append(int(value))
        answer.append(row)
    return answer


def betti_json(resolution: Any, last: int) -> list[dict[str, int]]:
    return [
        {str(degree): int(count) for degree, count in resolution.betti(index).items()}
        for index in range(last + 1)
    ]


def integer_hilbert_numerator(shifts: list[list[int]]) -> dict[str, int]:
    coefficients: Counter[int] = Counter()
    for homological_degree, row in enumerate(shifts):
        sign = 1 if homological_degree % 2 == 0 else -1
        for degree in row:
            coefficients[degree] += sign
    return {str(key): value for key, value in sorted(coefficients.items()) if value}


def matrix_receipt(resolution: Any) -> dict[str, Any]:
    matrices = [resolution.matrix(index) for index in range(1, len(resolution) + 1)]
    return {
        "dimensions": [list(matrix.dimensions()) for matrix in matrices],
        "entries": [[repr(item) for item in matrix.list()] for matrix in matrices],
        "consecutiveProductsZero": all(
            left * right == 0 for left, right in zip(matrices, matrices[1:])
        ),
    }


def with_source_lines(function: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    line_counts: Counter[int] = Counter()

    def tracer(frame: Any, event: str, arg: Any) -> Any:
        del arg
        if event == "line" and frame.f_code.co_filename.endswith(SOURCE_SUFFIX):
            line_counts[frame.f_lineno] += 1
        return tracer

    sys.settrace(tracer)
    try:
        trace_case_phase()
        result = function()
    finally:
        sys.settrace(None)
    result["executedSelectedSourceLines"] = {
        str(line): count for line, count in sorted(line_counts.items())
    }
    return result


def twisted_case(sage: Any, algorithm: str) -> dict[str, Any]:
    ring = sage.PolynomialRing(sage.QQ, names=("x", "y", "z", "w"))
    x, y, z, w = ring.gens()
    ideal = ring.ideal([y * w - z**2, -x * w + y * z, x * z - y**2])

    def compute() -> dict[str, Any]:
        resolution = ideal.graded_free_resolution(algorithm=algorithm)
        shifts = shifts_json(resolution, 3)
        betti = betti_json(resolution, 3)
        return {
            "algorithm": algorithm,
            "type": f"{type(resolution).__module__}.{type(resolution).__name__}",
            "repr": repr(resolution),
            "length": len(resolution),
            "shifts": shifts,
            "betti": betti,
            "bettiQueries": {
                "b10": int(resolution.betti(1, 0)),
                "b12": int(resolution.betti(1, 2)),
                "b23": int(resolution.betti(2, 3)),
            },
            "matrices": matrix_receipt(resolution),
            "hilbertNumerator": integer_hilbert_numerator(shifts),
            "independentInvariants": {
                "expectedShifts": shifts == [[0], [2, 2, 2], [3, 3], []],
                "expectedBetti": betti
                == [{"0": 1}, {"2": 3}, {"3": 2}, {}],
                "complexSquaresToZero": matrix_receipt(resolution)[
                    "consecutiveProductsZero"
                ],
                "twistedCubicHilbertNumerator": integer_hilbert_numerator(shifts)
                == {"0": 1, "2": -3, "3": 2},
            },
        }

    return with_source_lines(compute)


def complete_intersection_case(sage: Any) -> dict[str, Any]:
    ring = sage.PolynomialRing(sage.QQ, names=("x", "y"))
    x, y = ring.gens()
    ideal = ring.ideal([x**2, y**3])

    def compute() -> dict[str, Any]:
        resolution = ideal.graded_free_resolution(algorithm="heuristic")
        shifts = shifts_json(resolution, 3)
        numerator = integer_hilbert_numerator(shifts)
        return {
            "repr": repr(resolution),
            "shifts": shifts,
            "betti": betti_json(resolution, 3),
            "matrices": matrix_receipt(resolution),
            "hilbertNumerator": numerator,
            "independentInvariants": {
                "koszulShifts": shifts == [[0], [2, 3], [5], []],
                "complexSquaresToZero": matrix_receipt(resolution)[
                    "consecutiveProductsZero"
                ],
                "completeIntersectionNumerator": numerator
                == {"0": 1, "2": -1, "3": -1, "5": 1},
            },
        }

    return with_source_lines(compute)


def multigraded_case(sage: Any) -> dict[str, Any]:
    ring = sage.PolynomialRing(sage.QQ, names=("x", "y"))
    x, y = ring.gens()
    ideal = ring.ideal([x**2, y**3])

    def compute() -> dict[str, Any]:
        resolution = ideal.graded_free_resolution(
            algorithm="heuristic", degrees=[(1, 0), (0, 1)]
        )
        shifts = shifts_json(resolution, 3)
        present_degree = sage.vector([2, 0])
        present_degree.set_immutable()
        absent_degree = sage.vector([1, 1])
        absent_degree.set_immutable()
        return {
            "repr": repr(resolution),
            "shifts": shifts,
            "bettiAllDegreesError": error(lambda: resolution.betti(1)),
            "bettiSpecific": {
                "present": int(resolution.betti(1, present_degree)),
                "absent": int(resolution.betti(1, absent_degree)),
            },
            "matrices": matrix_receipt(resolution),
            "independentInvariants": {
                "bigradedKoszulShifts": shifts
                == [[[0, 0]], [[2, 0], [0, 3]], [[2, 3]], []],
                "complexSquaresToZero": matrix_receipt(resolution)[
                    "consecutiveProductsZero"
                ],
                "knownSage109MutableKeyBoundary": error(lambda: resolution.betti(1))
                == {"type": "TypeError", "message": "mutable vectors are unhashable"},
            },
        }

    return with_source_lines(compute)


def boundary_case(sage: Any) -> dict[str, Any]:
    from sage.homology.graded_resolution import (
        GradedFiniteFreeResolution,
        GradedFiniteFreeResolution_singular,
    )

    ring = sage.PolynomialRing(sage.QQ, names=("x", "y"))
    x, y = ring.gens()
    ideal = ring.ideal([x**2, y**3])
    resolution = GradedFiniteFreeResolution_singular(ideal)
    return {
        "classes": {
            "base": {
                "module": GradedFiniteFreeResolution.__module__,
                "name": GradedFiniteFreeResolution.__name__,
            },
            "singular": {
                "module": GradedFiniteFreeResolution_singular.__module__,
                "name": GradedFiniteFreeResolution_singular.__name__,
                "mro": [f"{row.__module__}.{row.__name__}" for row in GradedFiniteFreeResolution_singular.__mro__],
                "isSubclass": issubclass(
                    GradedFiniteFreeResolution_singular, GradedFiniteFreeResolution
                ),
            },
        },
        "lazyBeforeMaps": "_maps" not in resolution.__dict__,
        "errors": {
            "negativeShiftIndex": error(lambda: resolution.shifts(-1)),
            "degreeLengthMismatch": error(
                lambda: GradedFiniteFreeResolution_singular(ideal, degrees=[1])
            ),
            "baseClassHasNoMaps": error(lambda: repr(GradedFiniteFreeResolution(ideal))),
        },
    }


def timed(function: Callable[[], dict[str, Any]], warmups: int, repetitions: int) -> dict[str, Any]:
    for _ in range(warmups):
        function()
    samples = []
    result = None
    for _ in range(repetitions):
        started = time.perf_counter_ns()
        result = function()
        samples.append(time.perf_counter_ns() - started)
    median = int(statistics.median(samples))
    deviations = [abs(value - median) for value in samples]
    return {
        "warmups": warmups,
        "repetitions": repetitions,
        "minimumNanoseconds": min(samples),
        "medianNanoseconds": median,
        "maximumNanoseconds": max(samples),
        "medianAbsoluteDeviationNanoseconds": int(statistics.median(deviations)),
        "resultSummary": result,
    }


def benchmark_case(sage: Any) -> dict[str, Any]:
    rows = []
    for generator_count in (2, 3, 4, 5, 6):
        names = tuple(f"x{index}" for index in range(generator_count))
        ring = sage.PolynomialRing(sage.QQ, names=names)
        ideal = ring.ideal([generator**2 for generator in ring.gens()])
        expected = [
            [2 * degree] * math.comb(generator_count, degree)
            for degree in range(generator_count + 1)
        ]
        expected.append([])

        def sample() -> dict[str, Any]:
            resolution = ideal.graded_free_resolution(algorithm="heuristic")
            shifts = shifts_json(resolution, generator_count + 1)
            matrices = [
                resolution.matrix(index) for index in range(1, len(resolution) + 1)
            ]
            return {
                "length": len(resolution),
                "moduleRanks": [len(row) for row in shifts],
                "totalBetti": sum(len(row) for row in shifts),
                "expectedKoszulShifts": shifts == expected,
                "consecutiveProductsZero": all(
                    left * right == 0 for left, right in zip(matrices, matrices[1:])
                ),
            }

        rows.append(
            {
                "generatorCount": generator_count,
                "polynomialVariables": generator_count,
                **timed(sample, warmups=2, repetitions=7),
            }
        )
    return {
        "policy": {
            "workload": "quadratic-monomial-complete-intersection-resolution",
            "sizes": [2, 3, 4, 5, 6],
            "coldWarm": "one process; two unrecorded warmups and seven recorded fresh-resolution constructions per size",
            "outputEquivalence": "Koszul shifts, total Betti number, length, and consecutive-differential zero certificate must pass before timing is accepted",
        },
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--case",
        required=True,
        choices=(
            "twisted-minimal",
            "twisted-shreyer",
            "twisted-standard",
            "twisted-heuristic",
            "complete-intersection",
            "multigraded",
            "boundaries",
            "benchmark",
        ),
    )
    args = parser.parse_args()
    started = time.monotonic_ns()
    import sage.all as sage

    if args.case.startswith("twisted-"):
        result = twisted_case(sage, args.case.removeprefix("twisted-"))
    elif args.case == "complete-intersection":
        result = complete_intersection_case(sage)
    elif args.case == "multigraded":
        result = multigraded_case(sage)
    elif args.case == "boundaries":
        result = boundary_case(sage)
    else:
        result = benchmark_case(sage)
    payload = {
        "caseId": args.case,
        "result": result,
        "wallNanoseconds": time.monotonic_ns() - started,
        "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "logicalCpus": os.cpu_count(),
            "python": platform.python_version(),
        },
    }
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

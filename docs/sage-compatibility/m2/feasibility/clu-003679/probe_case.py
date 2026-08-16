#!/usr/bin/env python3
"""Run one isolated Sage 10.9 semantic probe for ``clu-003679``."""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import platform
import resource
import statistics
import time
from typing import Any, Callable


def trace_case_phase() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if not token:
        return
    setter = ctypes.CDLL(None).m2_trace_set_token
    setter.argtypes = [ctypes.c_char_p]
    setter.restype = None
    setter(token.encode("ascii"))


def coefficients(value: Any) -> list[int]:
    return [int(item) for item in value]


def primitive_case(sage: Any, ternary: Any) -> dict[str, Any]:
    extend_rows = []
    for vector in ((6, 4, 12), (-12, 20, 30), (0, 0, 1), (0, 0, -2)):
        flat = ternary.extend(vector)
        transform = sage.matrix(3, flat)
        extend_rows.append(
            {
                "vector": list(vector),
                "matrix": [int(item) for item in flat],
                "firstColumn": [int(item) for item in transform.column(0)],
                "determinant": int(transform.det()),
                "expectedDeterminant": math.gcd(*vector),
            }
        )
    return {
        "redMfact": [
            int(ternary.red_mfact(a, b))
            for a, b in ((0, 3), (-5, 100), (5, -100), (7, 13))
        ],
        "primitivize": [
            [int(item) for item in ternary.primitivize(*row)]
            for row in ((12, 13, 14, 5), (12, 13, 15, 5), (10, 15, 25, 7))
        ],
        "evaluate": int(ternary.evaluate(1, 2, 3, -1, 0, 0, (1, -1, 19))),
        "basicLemma": int(ternary._basic_lemma(5, 2, 3, -1, 0, 0, 5)),
        "basicLemmaVector": [
            int(item) for item in ternary._basic_lemma_vec(5, 2, 3, -1, 0, 0, 5)
        ],
        "extend": extend_rows,
    }


def reduction_case(sage: Any, ternary: Any) -> dict[str, Any]:
    rows = []
    for original in (
        (293, 315, 756, 908, 929, 522),
        (1, 2, 2, -1, 0, -1),
        (17, 23, 41, -19, 11, -7),
        (293000003, 315000005, 756000011, 908000013, 929000017, 522000019),
    ):
        reduced, transform = ternary._reduced_ternary_form_eisenstein_with_matrix(
            *original
        )
        reduced_without = ternary._reduced_ternary_form_eisenstein_without_matrix(
            *original
        )
        source_form = sage.TernaryQF(original)
        target_form = sage.TernaryQF(reduced)
        rows.append(
            {
                "input": list(original),
                "reduced": coefficients(reduced),
                "withoutMatrix": coefficients(reduced_without),
                "transform": [int(item) for item in transform.list()],
                "determinant": int(transform.det()),
                "equivalent": bool(source_form(transform) == target_form),
                "eisensteinReduced": bool(target_form.is_eisenstein_reduced()),
                "discriminantPreserved": bool(
                    source_form.disc() == target_form.disc()
                ),
            }
        )
    return {"cases": rows}


def zeros_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form = tuple(sage.ZZ(item) for item in (1, 2, 2, -1, 0, 0))
    rows = []
    for prime_int in (2, 11, 101, 1009):
        prime = sage.ZZ(prime_int)
        sage.set_random_seed(20260816 + prime_int)
        zeros = ternary._find_zeros_mod_p(*form, prime)
        normalized = [tuple(int(item) for item in vector) for vector in zeros]
        rows.append(
            {
                "prime": prime_int,
                "count": len(normalized),
                "uniqueCount": len(set(normalized)),
                "allZeros": all(
                    ternary.evaluate(*form, vector) % prime == 0
                    for vector in normalized
                ),
                "allPrimitive": all(
                    math.gcd(*vector, prime_int) == 1 for vector in normalized
                ),
                "first": list(sorted(normalized)[0]),
            }
        )
    sage.set_random_seed(20260816)
    odd_prime = sage.ZZ(1009)
    seed = ternary.pseudorandom_primitive_zero_mod_p(*form, odd_prime)
    expanded = ternary._find_zeros_mod_p_odd(*form, odd_prime, seed)
    return {
        "cases": rows,
        "oddSeed": [int(item) for item in seed],
        "oddSeedIsZero": bool(ternary.evaluate(*form, seed) % 1009 == 0),
        "expandedCount": len(expanded),
        "mod2Exact": [
            [int(item) for item in row]
            for row in ternary._find_zeros_mod_p_2(*form)
        ],
    }


def enumeration_case(sage: Any, ternary: Any) -> dict[str, Any]:
    fixtures = []
    for level, discriminant in ((44, 11), (44, 11**2 * 16), (44, 22)):
        all_forms = ternary._find_all_ternary_qf_by_level_disc(level, discriminant)
        one = ternary._find_a_ternary_qf_by_level_disc(level, discriminant)
        fixtures.append(
            {
                "level": level,
                "discriminant": discriminant,
                "all": [coefficients(row) for row in all_forms],
                "one": None if one is None else coefficients(one),
                "certificates": [
                    {
                        "level": int(sage.TernaryQF(row).level()),
                        "discriminant": int(sage.TernaryQF(row).disc()),
                        "reduced": bool(sage.TernaryQF(row).is_eisenstein_reduced()),
                    }
                    for row in all_forms
                ],
            }
        )
    errors = []
    for function in (
        ternary._find_a_ternary_qf_by_level_disc,
        ternary._find_all_ternary_qf_by_level_disc,
    ):
        try:
            function(44, 33)
        except Exception as error:  # exact type and message are part of the receipt
            errors.append({"type": type(error).__name__, "message": str(error)})
    return {"fixtures": fixtures, "invalidInputErrors": errors}


def neighbor_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form_coefficients = tuple(sage.ZZ(item) for item in (1, 3, 3, -2, 0, -1))
    source_form = sage.TernaryQF(form_coefficients)
    prime = sage.ZZ(11)
    sage.set_random_seed(20260816)
    zeros = sorted(ternary._find_zeros_mod_p(*form_coefficients, prime))
    neighbors = []
    for vector in zeros:
        reduced = ternary._find_p_neighbor_from_vec(
            *form_coefficients, prime, vector, mat=False
        )
        target = sage.TernaryQF(reduced)
        neighbors.append(
            {
                "vector": [int(item) for item in vector],
                "coefficients": coefficients(reduced),
                "reduced": bool(target.is_eisenstein_reduced()),
                "discriminant": int(target.disc()),
            }
        )
    reduced, transform = ternary._find_p_neighbor_from_vec(
        *form_coefficients, prime, (9, 7, 1), mat=True
    )
    target = sage.TernaryQF(reduced)
    return {
        "prime": int(prime),
        "zeroCount": len(zeros),
        "neighbors": neighbors,
        "matrixCertificate": {
            "coefficients": coefficients(reduced),
            "matrix": [repr(item) for item in transform],
            "equivalent": bool(source_form(sage.matrix(3, transform)) == target),
            "reduced": bool(target.is_eisenstein_reduced()),
            "discriminantPreserved": bool(source_form.disc() == target.disc()),
        },
    }


def timed(function: Callable[[], Any], repetitions: int) -> dict[str, Any]:
    samples = []
    result = None
    for _ in range(repetitions):
        started = time.perf_counter_ns()
        result = function()
        samples.append(time.perf_counter_ns() - started)
    return {
        "repetitions": repetitions,
        "medianNanoseconds": int(statistics.median(samples)),
        "minimumNanoseconds": min(samples),
        "maximumNanoseconds": max(samples),
        "resultSummary": result,
    }


def benchmark_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form = tuple(sage.ZZ(item) for item in (1, 2, 2, -1, 0, 0))
    evaluate_ladder = []
    for iterations in (10_000, 100_000, 1_000_000):
        def evaluate_batch(iterations: int = iterations) -> int:
            total = 0
            for index in range(iterations):
                total += ternary.evaluate(*form, (index % 97, index % 89, index % 83))
            return int(total)

        evaluate_ladder.append({"iterations": iterations, **timed(evaluate_batch, 3)})

    zero_ladder = []
    for prime_int in (101, 1009, 5003):
        def find_zeros(prime_int: int = prime_int) -> int:
            sage.set_random_seed(20260816 + prime_int)
            return len(ternary._find_zeros_mod_p(*form, sage.ZZ(prime_int)))

        zero_ladder.append({"prime": prime_int, **timed(find_zeros, 3)})

    reduction_ladder = []
    base = (293, 315, 756, 908, 929, 522)
    for scale in (1, 10**6, 10**12):
        coefficients_scaled = tuple(item * scale for item in base)
        reduction_ladder.append(
            {
                "coefficientScale": scale,
                **timed(
                    lambda values=coefficients_scaled: coefficients(
                        ternary._reduced_ternary_form_eisenstein_without_matrix(*values)
                    ),
                    9,
                ),
            }
        )

    enumeration_ladder = []
    for level, discriminant in ((44, 11), (44, 1936), (172, 43)):
        enumeration_ladder.append(
            {
                "level": level,
                "discriminant": discriminant,
                **timed(
                    lambda level=level, discriminant=discriminant: len(
                        ternary._find_all_ternary_qf_by_level_disc(level, discriminant)
                    ),
                    5,
                ),
            }
        )
    return {
        "evaluateLadder": evaluate_ladder,
        "zeroEnumerationLadder": zero_ladder,
        "reductionLadder": reduction_ladder,
        "formEnumerationLadder": enumeration_ladder,
    }


def provider_zero_two_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form = tuple(sage.ZZ(item) for item in (1, 2, 2, -1, 0, 0))
    return {"count": len(ternary._find_zeros_mod_p_2(*form))}


def provider_pseudorandom_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form = tuple(sage.ZZ(item) for item in (1, 2, 2, -1, 0, 0))
    sage.set_random_seed(20260816)
    vector = ternary.pseudorandom_primitive_zero_mod_p(*form, sage.ZZ(1009))
    return {
        "vector": [int(item) for item in vector],
        "isZero": bool(ternary.evaluate(*form, vector) % 1009 == 0),
    }


def provider_zero_expansion_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form = tuple(sage.ZZ(item) for item in (1, 2, 2, -1, 0, 0))
    vectors = ternary._find_zeros_mod_p_odd(
        *form, sage.ZZ(1009), (sage.ZZ(817), sage.ZZ(974), sage.ZZ(1))
    )
    return {"count": len(vectors)}


def provider_zero_wrapper_case(sage: Any, ternary: Any) -> dict[str, Any]:
    form = tuple(sage.ZZ(item) for item in (1, 2, 2, -1, 0, 0))
    sage.set_random_seed(20260816)
    return {"count": len(ternary._find_zeros_mod_p(*form, sage.ZZ(1009)))}


CASES: dict[str, Callable[[Any, Any], dict[str, Any]]] = {
    "primitive-arithmetic": primitive_case,
    "reduction": reduction_case,
    "zero-enumeration": zeros_case,
    "form-enumeration": enumeration_case,
    "p-neighbor": neighbor_case,
    "benchmark": benchmark_case,
    "provider-zero-two": provider_zero_two_case,
    "provider-pseudorandom": provider_pseudorandom_case,
    "provider-zero-expansion": provider_zero_expansion_case,
    "provider-zero-wrapper": provider_zero_wrapper_case,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=sorted(CASES), required=True)
    args = parser.parse_args()
    started_wall = time.perf_counter_ns()
    started_cpu = time.process_time_ns()
    import_started = time.perf_counter_ns()
    from sage import all as sage
    import sage.quadratic_forms.ternary as ternary
    from sage.version import version as sage_version

    import_nanoseconds = time.perf_counter_ns() - import_started
    trace_case_phase()
    case_started = time.perf_counter_ns()
    observations = CASES[args.case](sage, ternary)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(
        json.dumps(
            {
                "schemaVersion": 1,
                "caseId": args.case,
                "status": "passed",
                "observations": observations,
                "timing": {
                    "importNanoseconds": import_nanoseconds,
                    "caseNanoseconds": time.perf_counter_ns() - case_started,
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

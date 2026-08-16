#!/usr/bin/env python3
"""Execute one bounded Sage 10.9 feasibility probe for ``clu-005609``."""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path
from typing import Any, Callable


def emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, sort_keys=True, separators=(",", ":")), flush=True)


def native_trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def representative(sage: Any) -> dict[str, Any]:
    ring = sage.Zq(sage.Integer(125), names=("a",))
    a = ring.gen()
    exact = ring.exact_field()
    converted = a._number_field_(exact)
    return {
        "converted": repr(converted),
        "definingPolynomial": repr(exact.defining_polynomial()),
        "relativeDegree": int(exact.relative_degree()),
    }


def normalize_number_field(sage: Any) -> dict[str, Any]:
    polynomial_ring = sage.PolynomialRing(sage.QQ, "x")
    x = polynomial_ring.gen()
    quotient = polynomial_ring.quo(x**2 + 1)
    base, field, polynomial = sage.valuations.pAdicValuation._normalize_number_field_data(
        quotient
    )
    return {
        "base": repr(base),
        "field": repr(field),
        "polynomial": repr(polynomial),
    }


def factory_prime(sage: Any) -> dict[str, Any]:
    return {"valuation": repr(sage.GaussianIntegers().valuation(2))}


def factory_valuation(sage: Any) -> dict[str, Any]:
    gaussian = sage.GaussianIntegers().valuation(sage.ZZ.valuation(2))
    integers = sage.PolynomialRing(sage.ZZ, "x")
    quotient_integer = integers.quo(integers.gen() ** 2 + 1)
    first = sage.valuations.pAdicValuation(quotient_integer, 2)
    rationals = sage.PolynomialRing(sage.QQ, "x")
    quotient_rational = rationals.quo(rationals.gen() ** 2 + 1)
    second = sage.valuations.pAdicValuation(quotient_rational, first)
    return {
        "gaussian": repr(gaussian),
        "quotientInteger": repr(first),
        "quotientRational": repr(second),
    }


def factory_ideal(sage: Any) -> dict[str, Any]:
    gaussian_ring = sage.GaussianIntegers()
    gaussian = gaussian_ring.valuation(
        gaussian_ring.number_field().fractional_ideal(2)
    )

    polynomial_ring = sage.PolynomialRing(sage.QQ, "x")
    x = polynomial_ring.gen()
    number_field = sage.NumberField(
        x**6 - 18 * x**4 - 24 * x**3 + 27 * x**2 + 36 * x - 6, "a"
    )
    a = number_field.gen()
    ideal = number_field.fractional_ideal(
        (
            2,
            -sage.QQ(7) / 44 * a**5
            + sage.QQ(19) / 44 * a**4
            + sage.QQ(87) / 44 * a**3
            - sage.QQ(87) / 44 * a**2
            - sage.QQ(5) / 2 * a
            + sage.QQ(39) / 22,
        )
    )
    norm = ideal.norm()
    is_above = ideal in number_field.primes_above(2)
    ideal_valuation = number_field.valuation(ideal)

    relative_field = sage.NumberField(
        [x**2 - 2, x**2 + x + 1], names=("a", "b")
    )
    relative_valuation = relative_field.valuation(2)
    return {
        "gaussian": repr(gaussian),
        "issue28976": {
            "idealNorm": repr(norm),
            "isPrimeAboveTwo": bool(is_above),
            "valuation": repr(ideal_valuation),
        },
        "relative": repr(relative_valuation),
    }


def null_profile(sage: Any) -> dict[str, Any]:
    events = 0

    def profile(_frame: Any, _event: str, _arg: Any) -> None:
        nonlocal events
        events += 1

    sys.setprofile(profile)
    try:
        observed = representative(sage)
    finally:
        sys.setprofile(None)
    observed["profileEvents"] = events
    return observed


def boundary_profile_sample(sage: Any, repo_root: Path, sage_prefix: Path) -> dict[str, Any]:
    worker_path = repo_root / "docs/sage-compatibility/m2/sage-trace-worker.py"
    spec = importlib.util.spec_from_file_location("m2_trace_worker", worker_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {worker_path}")
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    profiler = worker.BoundaryProfiler(
        {"sage.rings.padics.padic_generic_element"}, sage_prefix, repo_root
    )
    events = 0
    stopped_at_ns = None
    started = time.perf_counter_ns()

    def sampled(frame: Any, event: str, arg: Any) -> None:
        nonlocal events, stopped_at_ns
        events += 1
        profiler(frame, event, arg)
        if events >= 25_000:
            stopped_at_ns = time.perf_counter_ns()
            sys.setprofile(None)

    sys.setprofile(sampled)
    try:
        observed = representative(sage)
    finally:
        sys.setprofile(None)
    observed.update(
        {
            "profileEventsSampled": events,
            "sampleWallNanoseconds": (stopped_at_ns or time.perf_counter_ns()) - started,
            "uniqueBoundaryEdges": len(profiler.counts),
            "droppedEdges": profiler.dropped_edges,
            "callbackErrors": profiler.callback_errors,
        }
    )
    return observed


def boundary_profile_full(sage: Any, repo_root: Path, sage_prefix: Path) -> dict[str, Any]:
    worker_path = repo_root / "docs/sage-compatibility/m2/sage-trace-worker.py"
    spec = importlib.util.spec_from_file_location("m2_trace_worker", worker_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {worker_path}")
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    profiler = worker.BoundaryProfiler(
        {"sage.rings.padics.padic_generic_element"}, sage_prefix, repo_root
    )
    sys.setprofile(profiler)
    try:
        observed = representative(sage)
    finally:
        sys.setprofile(None)
    observed.update(
        {
            "uniqueBoundaryEdges": len(profiler.counts),
            "droppedEdges": profiler.dropped_edges,
            "callbackErrors": profiler.callback_errors,
        }
    )
    return observed


CASES: dict[str, Callable[..., dict[str, Any]]] = {
    "representative-baseline": representative,
    "normalize-number-field": normalize_number_field,
    "factory-prime": factory_prime,
    "factory-valuation": factory_valuation,
    "factory-ideal": factory_ideal,
    "null-profile-control": null_profile,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", required=True)
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    args = parser.parse_args()
    if args.case not in set(CASES) | {
        "boundary-profile-sample": boundary_profile_sample,
        "boundary-profile-full": boundary_profile_full,
    }:
        parser.error(f"unknown case: {args.case}")

    native_trace_token()
    started_wall = time.perf_counter_ns()
    started_cpu = time.process_time_ns()
    import_started = time.perf_counter_ns()
    from sage import all as sage_all

    import_nanoseconds = time.perf_counter_ns() - import_started
    case_started = time.perf_counter_ns()
    if args.case in ("boundary-profile-sample", "boundary-profile-full"):
        observations = globals()[args.case.replace("-", "_")](
            sage_all, args.repo_root.resolve(), args.sage_prefix.resolve()
        )
    else:
        observations = CASES[args.case](sage_all)
    usage = resource.getrusage(resource.RUSAGE_SELF)
    emit(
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
                "sage": sage_all.SAGE_VERSION,
                "machine": platform.machine(),
            },
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

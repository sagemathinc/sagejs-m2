#!/usr/bin/env python3
"""Capture one deterministic Sage 10.9.post1 case per selected operation."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import platform
import resource
import time
from pathlib import Path
from typing import Any, Callable

from sage.all import NumberField, ZZ, pari, polygen
from sage.rings.number_field.S_unit_solver import (
    p_adic_LLL_bound,
    p_adic_LLL_bound_one_prime,
)
from sage.rings.number_field.totallyreal import (
    enumerate_totallyreal_fields_prim,
    weed_fields,
)
from sage.rings.number_field.totallyreal_rel import (
    enumerate_totallyreal_fields_all,
    enumerate_totallyreal_fields_rel,
)
from sage.version import version as sage_version


CLUSTER_ID = "clu-002719"


def type_name(value: object) -> str:
    cls = type(value)
    return f"{cls.__module__}.{cls.__qualname__}"


def normalized(value: Any) -> Any:
    """Convert Sage values into an exact, JSON-stable observation."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(key): normalized(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normalized(item) for item in value]
    return str(value)


def token(value: str) -> None:
    if not os.environ.get("M2_FEASIBILITY_TRACE_TOKEN"):
        return
    setter = ctypes.CDLL(None).m2_trace_set_token
    setter.argtypes = [ctypes.c_char_p]
    setter.restype = None
    setter(value.encode("ascii"))


def absolute_composite() -> dict[str, Any]:
    x = polygen(ZZ, "x")
    left = NumberField(x**2 - 2, "a")
    right = NumberField(x**2 - 3, "b")
    values = left.composite_fields(right, "c", both_maps=True)
    return {
        "count": len(values),
        "rows": [
            {
                "degree": int(field.degree()),
                "polynomial": str(field.defining_polynomial()),
                "leftImage": str(left_map(left.gen())),
                "rightImage": str(right_map(right.gen())),
                "generatorCoefficient": str(coefficient),
            }
            for field, left_map, right_map, coefficient in values
        ],
    }


def relative_composite() -> dict[str, Any]:
    x = polygen(ZZ, "x")
    left = NumberField([x**2 + 5, x**2 - 2], names=("a", "b"))
    right = NumberField([x**2 + 5, x**2 - 3], names=("c", "d"))
    values = left.composite_fields(right, "e", both_maps=True)
    return {
        "count": len(values),
        "rows": [
            {
                "absoluteDegree": int(field.absolute_degree()),
                "polynomial": str(field.absolute_polynomial()),
                "leftGeneratorImages": [str(left_map(g)) for g in left.gens()],
                "rightGeneratorImages": [str(right_map(g)) for g in right.gens()],
                "generatorCoefficient": coefficient,
            }
            for field, left_map, right_map, coefficient in values
        ],
    }


def p_adic_bound() -> int:
    x = polygen(ZZ, "x")
    field = NumberField(x**3 - 3, "xi")
    group = field.S_unit_group(S=tuple(field.primes_above(3)))
    return int(p_adic_LLL_bound(group, group.roots_of_unity(), 100))


def p_adic_bound_one_prime() -> dict[str, Any]:
    x = polygen(ZZ, "x")
    field = NumberField(x**3 - 3, "a")
    a = field.gen()
    prime = field.primes_above(3)[0]
    bound, increase = p_adic_LLL_bound_one_prime(
        prime,
        9.4755766731093e17,
        [a**2 - 2],
        [185056824593551109742400 * a**2
         + 1389583284398773572269676 * a
         + 717897987691852588770249],
        field(-1),
        0.42578591347980,
        50,
    )
    return {"bound": int(bound), "increasePrecision": bool(increase)}


def primitive_totally_real() -> list[Any]:
    return [
        [int(discriminant), str(polynomial)]
        for discriminant, polynomial in enumerate_totallyreal_fields_prim(
            2, 10, return_pari_objects=False
        )
    ]


def weed_totally_real() -> dict[str, Any]:
    values = [[5, pari("x^2-3*x+1")], [5, pari("x^2-5")]]
    size = weed_fields(values)
    return {"size": int(size), "rows": [[int(d), str(f)] for d, f in values]}


def relative_totally_real() -> Any:
    x = polygen(ZZ, "x")
    field = NumberField(x**2 - 2, "t")
    return enumerate_totallyreal_fields_rel(
        field, 2, 2000, return_seqs=True
    )


def all_totally_real() -> list[Any]:
    return [
        [int(discriminant), str(polynomial)]
        for discriminant, polynomial in enumerate_totallyreal_fields_all(
            2, 10, return_pari_objects=False
        )
    ]


CASES: list[tuple[str, str, Callable[[], Any]]] = [
    ("op-d30b6941974fbfb78c207b1e", "absolute-composite", absolute_composite),
    ("op-861bf00ae4389ec3d5aa03f7", "relative-composite", relative_composite),
    ("op-61479065df34cb43685a274a", "p-adic-lll-bound", p_adic_bound),
    (
        "op-df9e33cb5c868cc09e31d1ed",
        "p-adic-lll-bound-one-prime",
        p_adic_bound_one_prime,
    ),
    (
        "op-be1d1e9728a5f81dfece519f",
        "primitive-totally-real",
        primitive_totally_real,
    ),
    ("op-b914a69ae03d24d1d02c5968", "weed-totally-real", weed_totally_real),
    (
        "op-58c7ddabde52c9026b680432",
        "relative-totally-real",
        relative_totally_real,
    ),
    ("op-22dbf15f1e4d92689f66bc17", "all-totally-real", all_totally_real),
]


def capture() -> dict[str, Any]:
    cases = []
    for operation_id, name, callback in CASES:
        token(operation_id)
        wall = time.perf_counter_ns()
        cpu = time.process_time_ns()
        try:
            result = callback()
            outcome = {
                "status": "returned",
                "type": type_name(result),
                "value": normalized(result),
            }
        except Exception as error:
            outcome = {
                "status": "raised",
                "type": type_name(error),
                "message": str(error),
            }
        cases.append(
            {
                "operationId": operation_id,
                "case": name,
                "outcome": outcome,
                "wallNanoseconds": time.perf_counter_ns() - wall,
                "cpuNanoseconds": time.process_time_ns() - cpu,
            }
        )
    token("complete")
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-semantic-oracle",
        "clusterId": CLUSTER_ID,
        "runtime": {
            "sageVersion": sage_version,
            "pythonVersion": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "caseContract": {
            "oneCasePerSelectedOperation": True,
            "comparisonAuthority": "exact status, normalized value or exact error type/message",
            "timingsAreInformational": True,
        },
        "cases": cases,
        "resources": {"maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
        "captureScriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def semantic_view(value: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {key: row[key] for key in ("operationId", "case", "outcome")}
        for row in value["cases"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("sage-oracle.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    observed = capture()
    if args.check:
        expected = json.loads(args.output.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise SystemExit("Sage semantic oracle drift")
    else:
        args.output.write_text(json.dumps(observed, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

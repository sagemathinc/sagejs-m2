#!/usr/bin/env python3
"""Capture a pinned Sage 10.9 semantic oracle for all selected methods."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import platform
import resource
import sys
import time
from pathlib import Path

from sage.all import I, QQ, SR, binomial, cos, exp, gamma, hypergeometric, sin, var
from sage.version import version as sage_version


CASES = [
    ("op-229204a383eeedab73fb0575", "is_square", "SR(4).is_square()"),
    ("op-255bdf342aacae53f2155473", "arcsin", "x.arcsin()"),
    (
        "op-26b13562a2e4b96091113ad6",
        "rational_simplify",
        "((x**2 - 1)/(x - 1)).rational_simplify()",
    ),
    ("op-27451077fd7a4a64880606e8", "roots", "(x**2 - 1).roots(x)"),
    ("op-27924479d8ab3a1c96e9378a", "log", "x.log()"),
    ("op-27c4ccec67b76252b1c90ee3", "plot", "x.plot((x, 0, 1))"),
    (
        "op-29c73d393acbd414ca71273b",
        "gamma_normalize",
        "(gamma(x + 1)/gamma(x)).gamma_normalize()",
    ),
    (
        "op-2b295490e1e5af83257599fd",
        "simplify_rectform",
        "exp(I*x).simplify_rectform()",
    ),
    ("op-2c06aa104a4bfc8e997be175", "lcm", "(x**2 - 1).lcm(x**2 - x)"),
    (
        "op-2d216359d85264c9f1e8b408",
        "unit_content_primitive",
        "(6*x + 12).unit_content_primitive(x)",
    ),
    (
        "op-2dc9bcb7411d0dcf6199b7f4",
        "is_terminating_series",
        "hypergeometric([1, -3], [2], x).is_terminating_series()",
    ),
    (
        "op-2e7f49af689b6faeb1aedfb3",
        "numerator_denominator",
        "((x + 1)/(x - 1)).numerator_denominator()",
    ),
    ("op-2e8cb54db72c5a2097e71499", "tanh", "x.tanh()"),
    (
        "op-2ef2c92ec1628a4e64ebba25",
        "hypergeometric_simplify",
        "hypergeometric([1, 1], [2], x).hypergeometric_simplify()",
    ),
    ("op-2fac0d15053472d82b18e1c4", "test_relation", "(x < x + 1).test_relation()"),
    ("op-30017366d3889463d30466e6", "nintegrate", "x.nintegrate(x, 0, 1)"),
    ("op-30230cdfb6ecc9bc0542e184", "is_symbol", "x.is_symbol()"),
    ("op-306f4c1b7fdc81e99347f587", "to_gamma", "binomial(x, 2).to_gamma()"),
    (
        "op-32a36b461950686ed223479d",
        "compositional_inverse",
        "sin(x).function(x).compositional_inverse()",
    ),
    (
        "op-333b12298099ad74041127bb",
        "simplify",
        "(sin(x)**2 + cos(x)**2).simplify()",
    ),
    ("op-3363b3003c34019c4b465847", "rectform", "exp(I*x).rectform()"),
    ("op-34341785510b50f8715a07a7", "solve", "(x**2 - 1).solve(x)"),
    ("op-34882c4e7888b329fff40512", "content", "(6*x + 12).content(x)"),
    ("op-37fa1341dab418ef46765713", "arctan2", "x.arctan2(y)"),
    (
        "op-389fa7497a1a574f4741f4b8",
        "resultant",
        "(x**2 + y).resultant(x + y, x)",
    ),
    (
        "op-38ea6142ee92f8e4aad2ff14",
        "polynomial",
        "(x**2 + 2*x + 1).polynomial(QQ)",
    ),
    ("op-3b5bc1807113c46f541e0f4e", "is_callable", "x.is_callable()"),
]


def type_name(value: object) -> str:
    kind = type(value)
    return f"{kind.__module__}.{kind.__qualname__}"


def trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def capture() -> dict[str, object]:
    trace_token()
    x, y = var("x y")
    namespace = dict(globals()) | {"x": x, "y": y}
    cases = []
    for operation_id, method, source in CASES:
        wall0 = time.perf_counter_ns()
        cpu0 = time.process_time_ns()
        try:
            value = eval(source, namespace)
            outcome = {
                "status": "returned",
                "type": type_name(value),
                "repr": repr(value),
                "reprSha256": hashlib.sha256(repr(value).encode()).hexdigest(),
            }
        except Exception as error:  # pinned oracle records public failure semantics too
            outcome = {
                "status": "raised",
                "type": type_name(error),
                "message": str(error),
            }
        cases.append(
            {
                "operationId": operation_id,
                "method": method,
                "source": source,
                "outcome": outcome,
                "cpuNanoseconds": time.process_time_ns() - cpu0,
                "wallNanoseconds": time.perf_counter_ns() - wall0,
            }
        )
    usage = resource.getrusage(resource.RUSAGE_SELF)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-semantic-oracle",
        "clusterId": "clu-000260",
        "runtime": {
            "sageVersion": sage_version,
            "pythonVersion": platform.python_version(),
            "executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "inputs": {
            "captureScriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "caseContract": {
            "caseCount": len(CASES),
            "oneCasePerSelectedOperation": True,
            "comparisonAuthority": "exact outcome status, Python type, repr, and error text",
            "timingsAreInformational": True,
        },
        "cases": cases,
        "resources": {"maxRssKilobytes": usage.ru_maxrss},
    }


def semantic_view(receipt: dict[str, object]) -> list[dict[str, object]]:
    return [
        {
            "operationId": case["operationId"],
            "method": case["method"],
            "source": case["source"],
            "outcome": case["outcome"],
        }
        for case in receipt["cases"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("sage-10.9-oracle.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    observed = capture()
    if args.check:
        expected = json.loads(args.output.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise SystemExit("pinned Sage semantic oracle drift")
        return 0
    args.output.write_text(json.dumps(observed, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

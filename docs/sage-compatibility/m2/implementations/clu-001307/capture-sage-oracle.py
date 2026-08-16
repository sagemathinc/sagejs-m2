#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 facts for the plot-misc M2 cluster."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from sage.all import CDF, I, cos, fast_callable, sqrt, var
from sage.plot.misc import (
    FastCallablePlotWrapper,
    get_matplotlib_linestyle,
    setup_for_eval_on_grid,
    unify_arguments,
)


def normalized(value: object) -> object:
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, list):
        return [normalized(item) for item in value]
    if isinstance(value, tuple):
        return [normalized(item) for item in value]
    if isinstance(value, dict):
        return {key: normalized(item) for key, item in value.items()}
    return value


def canonical(value: object) -> bytes:
    return (
        json.dumps(normalized(value), sort_keys=True, separators=(",", ":")) + "\n"
    ).encode()


def error_fact(callback: object) -> dict[str, str]:
    try:
        callback()  # type: ignore[operator]
    except Exception as error:  # noqa: BLE001 - the exception is oracle data
        return {"type": type(error).__name__, "message": str(error)}
    raise AssertionError("oracle case did not raise")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    x, y, z = var("x y z")
    f = (x + y - z).function(x, y)
    g = (x + y).function(x, y)
    h = (-y).function(y)

    class DuckCallable:
        def is_callable(self) -> bool:
            return True

        def arguments(self) -> tuple[object, ...]:
            return (x,)

        def variables(self) -> tuple[object, ...]:
            return (x, y)

    style_inputs = [
        (":", "short"),
        (":", "long"),
        ("", "short"),
        ("", "long"),
        (None, "short"),
        ("default", "short"),
        ("defaultdashed", "long"),
        ("steps--", "short"),
        ("steps-predashed", "long"),
        ("steps-middotted", "long"),
        ("steps-post-.", "short"),
        ("solid", "bad"),
    ]
    styles = [
        {
            "linestyle": linestyle,
            "returnType": return_type,
            "result": get_matplotlib_linestyle(linestyle, return_type),
        }
        for linestyle, return_type in style_inputs
    ]

    unify_cases = []
    for name, functions in [
        ("callable-and-free", (f, g, h)),
        ("callable-only", (g, h)),
        ("callable-plus-symbol", (f, z)),
        ("plain-expressions", (x + y, x - y)),
        ("single-expression", x + y),
        ("duck-lookalike", DuckCallable()),
        ("constant", 5),
    ]:
        variables, free_variables = unify_arguments(functions)
        unify_cases.append(
            {
                "name": name,
                "variables": [str(value) for value in variables],
                "freeVariables": [str(value) for value in free_variables],
            }
        )

    prepared, ranges, returned_variables = setup_for_eval_on_grid(
        x + y,
        [(x, -1, 1), (y, -1, 1)],
        plot_points=[4, 9],
        return_vars=True,
    )
    reversed_prepared, reversed_ranges, reversed_variables = setup_for_eval_on_grid(
        x + y,
        [(y, 1, -1), (x, -1, 1)],
        plot_points=5,
        return_vars=True,
    )
    mixed_prepared, mixed_ranges = setup_for_eval_on_grid(
        [lambda value: value * value, cos],
        [(-1, 1)],
        plot_points=9,
    )
    constant_prepared, constant_ranges = setup_for_eval_on_grid(
        5, [(0, 2)], plot_points=3
    )

    identity = FastCallablePlotWrapper(
        fast_callable(x, vars=[x], domain=CDF), imag_tol=1e-8
    )
    square_root = FastCallablePlotWrapper(
        fast_callable(sqrt(x), vars=[x], domain=CDF), imag_tol=1e-8
    )

    facts = {
        "styles": styles,
        "invalidStyle": error_fact(
            lambda: get_matplotlib_linestyle("isthissage", "long")
        ),
        "nonStringStyle": error_fact(
            lambda: get_matplotlib_linestyle(3, "short")
        ),
        "unifyArguments": unify_cases,
        "grid": {
            "explicit": {
                "ranges": ranges,
                "variables": [str(value) for value in returned_variables],
                "valueAtQuarter": prepared(0.25, 0.25),
            },
            "reversed": {
                "ranges": reversed_ranges,
                "variables": [str(value) for value in reversed_variables],
                "valueAtQuarter": reversed_prepared(0.25, 0.25),
            },
            "mixed": {
                "ranges": mixed_ranges,
                "valuesAtQuarter": [function(0.25) for function in mixed_prepared],
                "typeNames": [type(function).__name__ for function in mixed_prepared],
            },
            "constant": {
                "ranges": constant_ranges,
                "valueAtQuarter": constant_prepared(0.25),
            },
            "errors": {
                "plotPointsLength": error_fact(
                    lambda: setup_for_eval_on_grid(
                        x + y,
                        [(x, -1, 1), (y, -1, 1)],
                        plot_points=[4, 9, 10],
                    )
                ),
                "mixedRangeForms": error_fact(
                    lambda: setup_for_eval_on_grid(
                        x + y, [(1, -1), (y, -1, 1)]
                    )
                ),
                "overlongRange": error_fact(
                    lambda: setup_for_eval_on_grid(
                        x + y, [(x, 1, 2), (y, 0, 1, 0.2)]
                    )
                ),
                "duplicateVariables": error_fact(
                    lambda: setup_for_eval_on_grid(
                        x + y, [(x, 1, -1), (x, -1, 1)]
                    )
                ),
                "zeroRange": error_fact(
                    lambda: setup_for_eval_on_grid(
                        x + y, [(x, 1, 1), (y, -1, 1)]
                    )
                ),
            },
        },
        "wrapper": {
            "real": identity(1),
            "smallImaginary": identity(I * 1e-9),
            "largeImaginaryIsNaN": str(identity(I * 1e-7)) == "nan",
            "negativeSquareRootIsNaN": str(square_root(-1)) == "nan",
        },
    }
    document = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-oracle",
        "clusterId": "clu-001307",
        "sageVersion": "10.9",
        "source": "src/sage/plot/misc.py",
        "sourceSha256": "b3612ffbb1eb4ac8841e2c5b93ff4e19350a68e070dcea7920700c6c52665b41",
        "facts": facts,
        "factsSha256": hashlib.sha256(canonical(facts)).hexdigest(),
    }
    payload = json.dumps(document, indent=2, sort_keys=True) + "\n"
    if args.check:
        if args.output.read_text() != payload:
            raise SystemExit("oracle fixture differs from exact Sage 10.9 capture")
        return
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(payload)


if __name__ == "__main__":
    main()

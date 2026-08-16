#!/usr/bin/env python3
"""Run one isolated Sage 10.9 semantic or resource probe for ``clu-003390``."""

from __future__ import annotations

import argparse
import ast
import hashlib
import inspect
import json
import resource
import statistics
import time
from pathlib import Path
from typing import Any, Callable


def emit(case_id: str, observation: dict[str, Any], started: int) -> None:
    usage = resource.getrusage(resource.RUSAGE_SELF)
    print(
        json.dumps(
            {
                "schemaVersion": 1,
                "caseId": case_id,
                "wallNanoseconds": time.perf_counter_ns() - started,
                "maxRssKilobytes": usage.ru_maxrss,
                "userCpuSeconds": usage.ru_utime,
                "systemCpuSeconds": usage.ru_stime,
                "observation": observation,
            },
            sort_keys=True,
            separators=(",", ":"),
        ),
        flush=True,
    )


def fixture() -> tuple[Any, Any, Any, Any, Any]:
    from sage.all import LazyCombinatorialSpecies, QQ

    parent = LazyCombinatorialSpecies(QQ, names=("X",))
    (generator,) = parent._first_ngens(1)
    sets = parent.Sets()
    nonempty_sets = sets.restrict(1)
    cycles = parent.Cycles()
    return parent, generator, sets, nonempty_sets, cycles


def selected_workflow() -> dict[str, Any]:
    parent, generator, sets, nonempty_sets, cycles = fixture()
    products = [
        nonempty_sets.arithmetic_product(nonempty_sets),
        cycles.arithmetic_product(nonempty_sets),
        cycles.arithmetic_product(cycles),
    ]
    return {
        "assignmentTypes": {
            "parent": type(parent).__name__,
            "generator": type(generator).__name__,
            "sets": type(sets).__name__,
            "restrictedSets": type(nonempty_sets).__name__,
            "cycles": type(cycles).__name__,
        },
        "assignmentRepresentations": {
            "parent": repr(parent),
            "generator": repr(generator),
            "sets": repr(sets),
            "restrictedSets": repr(nonempty_sets),
            "cycles": repr(cycles),
        },
        "selectedExpressionOutputs": [repr(value) for value in products],
        "resultTypes": [type(value).__name__ for value in products],
        "resultParents": [repr(value.parent()) for value in products],
        "coefficientsZeroThroughSix": [
            [repr(value[index]) for index in range(7)] for value in products
        ],
    }


def algebraic_invariants() -> dict[str, Any]:
    parent, generator, _sets, nonempty_sets, cycles = fixture()
    left = cycles.arithmetic_product(nonempty_sets)
    right = nonempty_sets.arithmetic_product(cycles)
    square = (generator**2).arithmetic_product(generator**2)
    return {
        "commutedRepresentations": [repr(left), repr(right)],
        "commutedCoefficientsEqual": [
            bool(left[index] == right[index]) for index in range(7)
        ],
        "squareProduct": repr(square),
        "squareCoefficientsZeroThroughSix": [repr(square[index]) for index in range(7)],
        "resultArity": left.parent()._arity,
        "baseRing": repr(left.base_ring()),
        "parent": repr(parent),
    }


def error_contract() -> dict[str, Any]:
    from sage.all import LazyCombinatorialSpecies, QQ

    observations = []
    multivariate = LazyCombinatorialSpecies(QQ, names=("X", "Y"))
    x, _y = multivariate._first_ngens(2)
    for case_id, action in [
        ("multisort", lambda: x.arithmetic_product(x)),
        ("wrong-other", lambda: fixture()[3].arithmetic_product(3)),
    ]:
        try:
            value = action()
            observations.append(
                {"id": case_id, "status": "returned", "repr": repr(value)}
            )
        except BaseException as error:
            observations.append(
                {
                    "id": case_id,
                    "status": "raised",
                    "type": type(error).__name__,
                    "message": str(error),
                }
            )
    return {"cases": observations}


def source_analysis() -> dict[str, Any]:
    from sage.all import LazyCombinatorialSpecies  # noqa: F401
    import sage.rings.lazy_species as module

    source_path = Path(inspect.getsourcefile(module) or "").resolve()
    payload = source_path.read_bytes()
    tree = ast.parse(payload)
    imports = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    method_source = inspect.getsource(
        module.LazyCombinatorialSpeciesElement.arithmetic_product
    )
    implementation_source = inspect.getsource(module.ArithmeticProductSpeciesElement)
    return {
        "modulePathSuffix": "src/sage/rings/lazy_species.py",
        "moduleBytes": len(payload),
        "moduleSha256": hashlib.sha256(payload).hexdigest(),
        "directImports": sorted(imports),
        "directImportCount": len(imports),
        "selectedMethodSha256": hashlib.sha256(method_source.encode()).hexdigest(),
        "implementationClassSha256": hashlib.sha256(
            implementation_source.encode()
        ).hexdigest(),
        "implementationTokens": {
            token: token in implementation_source
            for token in [
                "divisors(n)",
                "permutation_group()",
                "D1.gap().DirectProduct(D2)",
                "libgap.Cartesian",
                "libgap.ActionHomomorphism",
                "libgap.Image",
                "PermutationGroup(gap_group=libgap.Image(hom))",
                "Stream_function",
            ]
        },
    }


def benchmark() -> dict[str, Any]:
    def measure(
        make_value: Callable[[Any, Any], Any], repeats: int = 7
    ) -> dict[str, Any]:
        samples = []
        output = None
        for index in range(repeats + 2):
            _parent, _generator, _sets, nonempty_sets, cycles = fixture()
            started = time.perf_counter_ns()
            output = repr(make_value(nonempty_sets, cycles))
            elapsed = time.perf_counter_ns() - started
            if index >= 2:
                samples.append(elapsed)
        return {
            "samplesNanoseconds": samples,
            "medianNanoseconds": int(statistics.median(samples)),
            "madNanoseconds": int(
                statistics.median(
                    [abs(value - statistics.median(samples)) for value in samples]
                )
            ),
            "output": output,
        }

    return {
        "protocol": {
            "warmups": 2,
            "measuredRepetitions": 7,
            "clock": "time.perf_counter_ns",
            "qualifier": "Sage telemetry for resource forecasting, not a Sage.js performance claim",
        },
        "cases": {
            "Ep-arithmetic-Ep": measure(lambda ep, _c: ep.arithmetic_product(ep)),
            "C-arithmetic-Ep": measure(lambda ep, c: c.arithmetic_product(ep)),
            "C-arithmetic-C": measure(lambda _ep, c: c.arithmetic_product(c)),
        },
    }


CASES: dict[str, Callable[[], dict[str, Any]]] = {
    "selected-workflow": selected_workflow,
    "algebraic-invariants": algebraic_invariants,
    "error-contract": error_contract,
    "source-analysis": source_analysis,
    "benchmark": benchmark,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=sorted(CASES), required=True)
    args = parser.parse_args()
    started = time.perf_counter_ns()
    emit(args.case, CASES[args.case](), started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

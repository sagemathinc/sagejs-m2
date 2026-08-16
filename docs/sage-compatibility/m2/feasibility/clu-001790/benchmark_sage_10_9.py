#!/usr/bin/env python3
"""Benchmark representative selected toric protocol semantics in Sage 10.9."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import resource
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

from sage.all import (
    Cone,
    FaceFan,
    FanMorphism,
    Polyhedron,
    ToricLattice,
    ToricVariety,
    ZZ,
    matrix,
    toric_varieties,
)
from sage.schemes.toric.ideal import ToricIdeal
from sage.version import version as sage_version


CLUSTER_ID = "clu-001790"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha256(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def toric_invariants(rows: list[list[int]]) -> dict[str, Any]:
    A = matrix(ZZ, rows)
    ideal = ToricIdeal(A)
    kernel = ideal.ker()
    basis = kernel.basis_matrix()
    kernel_product = A * basis.transpose()
    binomials = []
    for generator in ideal.gens():
        exponents = [list(map(int, exponent)) for exponent in generator.exponents()]
        if len(exponents) != 2:
            raise AssertionError("toric generator is not binomial")
        difference = matrix(ZZ, [exponents[0]]) - matrix(ZZ, [exponents[1]])
        product = A * difference.transpose()
        if product != 0:
            raise AssertionError("toric binomial exponent difference is outside ker(A)")
        binomials.append(
            {
                "repr": repr(generator),
                "exponents": exponents,
                "kernelProduct": list(map(int, product.column(0))),
            }
        )
    if kernel_product != 0 or kernel.rank() != A.ncols() - A.rank():
        raise AssertionError("integer-kernel rank/product invariant failed")
    return {
        "matrix": [list(map(int, row)) for row in A.rows()],
        "rank": int(A.rank()),
        "nvariables": int(ideal.nvariables()),
        "kernelRank": int(kernel.rank()),
        "kernelBasis": [list(map(int, row)) for row in basis.rows()],
        "kernelProduct": [list(map(int, row)) for row in kernel_product.rows()],
        "generatorCount": int(ideal.ngens()),
        "binomials": binomials,
    }


def divisor_and_chow() -> dict[str, Any]:
    variety = toric_varieties.P1xP1()
    lattice = variety.Kaehler_cone().lattice()
    chow = toric_varieties.P2().Chow_group().degree(2).module()
    return {
        "latticeRank": int(lattice.rank()),
        "basis": [repr(value) for value in lattice.basis()],
        "repr": repr(lattice),
        "latex": lattice._latex_(),
        "chowInvariants": list(map(int, chow.invariants())),
        "chowModuleRepr": repr(chow),
    }


def fiber_dimensions() -> dict[str, Any]:
    domain = toric_varieties.P1xP1()
    codomain = toric_varieties.P1()
    morphism = domain.hom(matrix([[1], [0]]), codomain)
    dimensions = [int(morphism.fiber_dimension(cone)) for cone in codomain.fan()]
    if dimensions != [1, 1]:
        raise AssertionError("projection fiber dimensions violate the rank-one kernel invariant")
    return {
        "latticeMapRank": 1,
        "genericKernelRank": 1,
        "rayFiberDimensions": dimensions,
    }


def polynomial_map() -> dict[str, Any]:
    polytope = Polyhedron(
        [
            (-3, 0, -1, -1),
            (-1, 2, -1, -1),
            (0, -1, 0, 0),
            (0, 0, 0, 1),
            (0, 0, 1, 0),
            (0, 1, 0, 0),
            (0, 2, -1, -1),
            (1, 0, 0, 0),
            (2, 0, -1, -1),
        ]
    )
    coarse_fan = FaceFan(polytope, lattice=ToricLattice(4))
    projective_plane = toric_varieties.P2()
    projection = matrix([[0, 0], [1, 0], [0, 0], [0, 1]])
    fan_morphism = FanMorphism(projection, coarse_fan, projective_plane.fan(), subdivide=True)
    fibration = ToricVariety(fan_morphism.domain_fan()).hom(fan_morphism, projective_plane)
    fiber = fibration.fiber_component(Cone([(0, 1, 0, 0)])).embedding_morphism()
    result = fiber.as_polynomial_map()
    coordinates = [repr(value) for value in result.defining_polynomials()]
    if len(coordinates) != 15 or result.domain().dimension() != 2 or result.codomain().dimension() != 4:
        raise AssertionError("polynomial-map dimension/coordinate invariant failed")
    return {
        "domainDimension": int(result.domain().dimension()),
        "codomainDimension": int(result.codomain().dimension()),
        "coordinates": coordinates,
    }


CASES: list[tuple[str, Callable[[], dict[str, Any]]]] = [
    ("toric-small", lambda: toric_invariants([[1, 1, 1], [0, 1, 2]])),
    ("toric-twisted-cubic", lambda: toric_invariants([[3, 2, 1, 0], [0, 1, 2, 3]])),
    (
        "toric-family-d8",
        lambda: toric_invariants([[1, 1, 1, 1, 1], [0, 1, 1, 0, 0], [0, 0, 1, 1, 8]]),
    ),
    (
        "toric-selected-long-4x8",
        lambda: toric_invariants(
            [
                [15, 4, 14, 19, 2, 1, 10, 17],
                [18, 11, 13, 5, 16, 16, 8, 19],
                [11, 7, 8, 19, 15, 18, 14, 6],
                [17, 10, 13, 17, 16, 14, 15, 18],
            ]
        ),
    ),
    ("divisor-chow", divisor_and_chow),
    ("fiber-dimensions", fiber_dimensions),
    ("fiber-polynomial-map", polynomial_map),
]


def capture(repeats: int) -> dict[str, Any]:
    records = []
    for case_id, function in CASES:
        warmup = function()
        expected = canonical_sha256(warmup)
        walls = []
        cpus = []
        rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        for _ in range(repeats):
            wall0 = time.perf_counter_ns()
            cpu0 = time.process_time_ns()
            result = function()
            cpus.append(time.process_time_ns() - cpu0)
            walls.append(time.perf_counter_ns() - wall0)
            if canonical_sha256(result) != expected:
                raise AssertionError(f"nondeterministic semantic checksum: {case_id}")
        records.append(
            {
                "caseId": case_id,
                "repeats": repeats,
                "semanticOutput": warmup,
                "semanticSha256": expected,
                "wallNanoseconds": walls,
                "cpuNanoseconds": cpus,
                "medianWallNanoseconds": int(statistics.median(walls)),
                "medianCpuNanoseconds": int(statistics.median(cpus)),
                "maxRssKilobytesBefore": rss_before,
                "maxRssKilobytesAfter": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-benchmark-and-invariant-receipt",
        "clusterId": CLUSTER_ID,
        "runtime": {
            "sageVersion": sage_version,
            "pythonVersion": platform.python_version(),
            "executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "inputs": {"benchmarkScriptSha256": sha256(Path(__file__))},
        "contract": {
            "warmupsPerCase": 1,
            "measuredRepeatsPerCase": repeats,
            "timings": "Informational Sage 10.9 baseline; no Sage.js implementation exists to compare.",
            "invariants": (
                "All toric generators are binomials whose exponent differences lie in ker(A); integer "
                "kernel rank equals ncols-rank; projection and polynomial-map dimensions are checked."
            ),
        },
        "cases": records,
        "gates": {
            "allSevenCasesMeasured": len(records) == 7,
            "allSemanticChecksumsBound": all(len(row["semanticSha256"]) == 64 for row in records),
            "allCasesRepeated": all(row["repeats"] == repeats for row in records),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("benchmark-sage-10.9.json"))
    args = parser.parse_args()
    value = capture(args.repeats)
    if not all(value["gates"].values()):
        raise RuntimeError(value["gates"])
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

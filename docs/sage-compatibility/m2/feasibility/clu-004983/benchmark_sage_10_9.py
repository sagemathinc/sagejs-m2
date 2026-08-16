#!/usr/bin/env python3
"""Benchmark bounded modular-form operations on Sage 10.9."""

from __future__ import annotations

import hashlib
import json
import resource
import sys
import time
from pathlib import Path

from sage.all import ZZ
from sage.modular.modform.constructor import CuspForms, EisensteinForms
from sage.modular.modform.eis_series import eisenstein_series_qexp
from sage.modular.modform.l_series_gross_zagier_coeffs import bqf_theta_series
from sage.modular.modform.vm_basis import delta_qexp


def measure(
    family: str, size_name: str, size: int, callable_: object
) -> dict[str, object]:
    start_cpu = time.process_time_ns()
    start_wall = time.perf_counter_ns()
    result = callable_()
    wall = time.perf_counter_ns() - start_wall
    cpu = time.process_time_ns() - start_cpu
    text = repr(result)
    return {
        "family": family,
        size_name: size,
        "wallNanoseconds": wall,
        "cpuNanoseconds": cpu,
        "peakRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "resultType": type(result).__name__,
        "resultSha256": hashlib.sha256(text.encode()).hexdigest(),
        "resultPreview": text[:240].replace("\n", " "),
    }


def modular_space_summary(level: int) -> tuple[int, int, int]:
    eisenstein = EisensteinForms(level, 2)
    cuspidal = CuspForms(level, 2)
    symbols = cuspidal.modular_symbols(sign=1)
    return eisenstein.dimension(), cuspidal.dimension(), symbols.dimension()


def main() -> int:
    output = Path(sys.argv[1])
    rows = []
    for precision in (32, 128, 512, 2048):
        rows.append(
            measure(
                "eisenstein-qexp",
                "precision",
                precision,
                lambda value=precision: eisenstein_series_qexp(
                    12, value, ZZ, normalization="integral"
                ),
            )
        )
        rows.append(
            measure(
                "delta-qexp",
                "precision",
                precision,
                lambda value=precision: delta_qexp(value),
            )
        )
    for bound in (100, 500, 2000, 5000):
        rows.append(
            measure(
                "binary-theta",
                "bound",
                bound,
                lambda value=bound: bqf_theta_series([2, 1, 5], value),
            )
        )
    for level in (11, 14, 15, 20):
        rows.append(
            measure(
                "modular-form-space",
                "level",
                level,
                lambda value=level: modular_space_summary(value),
            )
        )
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-bounded-resource-ladders",
        "clusterId": "clu-004983",
        "target": {
            "version": "10.9",
            "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        },
        "ladders": rows,
        "policy": {
            "determinism": "fixed weights/forms/levels, isolated fresh Sage state, exact result hashes",
            "families": [
                "eisenstein-qexp",
                "delta-qexp",
                "binary-theta",
                "modular-form-space",
            ],
            "precisions": [32, 128, 512, 2048],
            "thetaBounds": [100, 500, 2000, 5000],
            "levels": [11, 14, 15, 20],
            "maximumPrecision": 2048,
            "maximumThetaBound": 5000,
            "maximumLevel": 20,
            "sampleCountPerCell": 1,
            "timeoutSeconds": 180,
        },
    }
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

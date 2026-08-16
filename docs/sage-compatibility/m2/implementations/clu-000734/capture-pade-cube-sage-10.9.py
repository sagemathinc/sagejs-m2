"""Capture the exhaustive small Padé cube for Sage 10.9."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from pathlib import Path

from sage.all import QQ, PowerSeriesRing
from sage.version import version as sage_version


def capture():
    ring = PowerSeriesRing(QQ, "t", default_prec=5)
    cases = []
    for coefficients in itertools.product((-1, 0, 1), repeat=5):
        series = ring(coefficients).add_bigoh(5)
        determinant = coefficients[2] ** 2 - coefficients[1] * coefficients[3]
        cases.append(
            {
                "coefficients": list(coefficients),
                "nonsingular": determinant != 0,
                "result": str(series.pade(2, 2)),
            }
        )
    encoded_cases = json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
    return {
        "schemaVersion": 1,
        "clusterId": "clu-000734",
        "sageVersion": sage_version,
        "numeratorDegree": 2,
        "denominatorDegree": 2,
        "coefficientSet": [-1, 0, 1],
        "caseCount": len(cases),
        "nonsingularCount": sum(case["nonsingular"] for case in cases),
        "casesSha256": hashlib.sha256(encoded_cases).hexdigest(),
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", type=Path)
    arguments = parser.parse_args()
    encoded = json.dumps(capture(), indent=2, sort_keys=True) + "\n"
    if arguments.check is not None:
        assert arguments.check.read_text() == encoded
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()

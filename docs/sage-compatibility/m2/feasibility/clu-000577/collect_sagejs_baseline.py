#!/usr/bin/env python3
"""Collect the narrow Sage.js baseline without executing an implementation."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def receipt(path: Path) -> dict[str, object]:
    data = path.read_bytes()
    return {
        "path": str(path.relative_to(ROOT)),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    implementation = ROOT / "src/baselib/elliptic_curves.py"
    focused_test = ROOT / "test/elliptic-curves.cjs"
    source = implementation.read_text()
    tests = focused_test.read_text()
    value = {
        "artifactKind": "sagejs-m2-cremona-baseline",
        "schemaVersion": 1,
        "clusterId": "clu-000577",
        "receipts": [receipt(implementation), receipt(focused_test)],
        "observations": {
            "cremonaDatabaseClassPresent": "class CremonaDatabase_class:" in source,
            "selectedMethodPresent": "def data_from_coefficients(" in source,
            "sqliteResourcePresent": "cremona_mini.db" in source,
            "labelConstructorUsesHardCodedTable": (
                "if key not in _CREMONA_CURVES:" in source
                and "record = _CREMONA_CURVES[key]" in source
            ),
            "optionalLabel100467a2Bundled": '"100467a2"' in source,
            "currentBundledConductors": [37],
            "focusedTestExercisesCurvesAndAllcurves": (
                "db.curves(37)" in tests and "db.allcurves(37)" in tests
            ),
            "focusedTestExercisesSelectedMethod": "data_from_coefficients" in tests,
            "focusedTestExercisesOptionalLabel100467a2": "100467a2" in tests,
        },
        "conclusion": (
            "Sage.js exposes a hard-coded conductor-37 CremonaDatabase subset, but "
            "does not expose the selected data_from_coefficients method or a mini/full "
            "Cremona data resource; string construction routes only through its hard-coded "
            "table and does not contain optional label 100467a2."
        ),
    }
    rendered = json.dumps(value, indent=2, sort_keys=True) + "\n"
    path = HERE / "sagejs-baseline.json"
    if options.check:
        if not path.exists() or path.read_text() != rendered:
            raise SystemExit("stale generated artifact: sagejs-baseline.json")
    else:
        path.write_text(rendered)


if __name__ == "__main__":
    main()

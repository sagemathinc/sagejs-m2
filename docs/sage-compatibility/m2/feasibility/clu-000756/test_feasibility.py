#!/usr/bin/env python3
"""Fail-closed checks for the ``clu-000756`` feasibility record."""

import json
import subprocess
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent


def main() -> int:
    for generator in ("generate_scope.py", "capture_source_authority.py", "generate_assessment.py"):
        subprocess.run([sys.executable, str(HERE / generator), "--check"], check=True)
    assessment = json.loads((HERE / "assessment.json").read_text())
    assert assessment["decision"] == "bounded-feasibility"
    assert all(assessment["gates"].values()), assessment["gates"]
    assert assessment["scope"] == {"module": "sage.tests.benchmark", "occurrences": 82, "operations": 28}
    ids = assessment["packagePlan"]["assignedOperationIds"]
    assert len(ids) == len(set(ids)) == 28
    low, high = assessment["packagePlan"]["totalPersonDays"]
    assert 40 <= low <= high <= 120
    packages = assessment["packagePlan"]["packages"]
    assert {row["id"] for row in packages} == {
        "runtime-measurement", "mathematical-prerequisites", "benchmark-framework",
        "native-benchmark-methods", "open-provider-adapters",
        "optional-provider-adapters", "portfolio-validation",
    }
    assert assessment["platformContract"]["required"] == [
        "linux-x64", "linux-arm64", "windows-x64", "macos-arm64"
    ]
    assert set(assessment["resourceContract"]) == {"measurement", "limits", "largeRuns"}
    print("clu-000756 feasibility checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

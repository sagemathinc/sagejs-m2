#!/usr/bin/env python3
"""Generate the closed bounded-feasibility assessment for ``clu-001054``."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
EXPECTED_LIMITATIONS = {"maxima-unmeasured", "implementation-platform-receipts-pending"}
REVIEWED_FILES = {
    "assessment.source.json", "audit_prerequisites.py", "benchmark-sage-10.9.json", "benchmark_sage_10_9.py", "capture_sage_10_9.py", "generate_assessment.py", "generate_scope.py", "measure_providers.py", "prerequisite-audit.json", "provider-measurement.json", "sage-10.9-oracle.json", "scope.json", "test_feasibility.py"
}


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}


def forecast(packages: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages) or any(dep not in by_id for row in packages for dep in row["dependsOn"]):
        raise ValueError("invalid package graph")
    visiting: set[str] = set()
    memo: dict[str, tuple[int, int]] = {}

    def visit(name: str) -> tuple[int, int]:
        if name in memo:
            return memo[name]
        if name in visiting:
            raise ValueError("cyclic package graph")
        visiting.add(name)
        row = by_id[name]
        predecessors = [visit(dep) for dep in row["dependsOn"]]
        low, high = row["effortBandPersonDays"]
        memo[name] = (low + max((x[0] for x in predecessors), default=0), high + max((x[1] for x in predecessors), default=0))
        visiting.remove(name)
        return memo[name]

    paths = [visit(name) for name in by_id]
    return {
        "packageCount": len(packages), "dependencyIdsClosed": True, "acyclic": True,
        "totalPersonDays": {"low": sum(row["effortBandPersonDays"][0] for row in packages), "high": sum(row["effortBandPersonDays"][1] for row in packages)},
        "criticalPathPersonDays": {"low": max(x[0] for x in paths), "high": max(x[1] for x in paths)},
    }


def resolve_packages(packages: list[dict[str, Any]], scope: dict[str, Any]) -> list[dict[str, Any]]:
    by_name = {row["publicName"]: row for row in scope["operations"]}
    output = []
    for package in packages:
        if set(package["publicNames"]) - set(by_name):
            raise ValueError("unknown selected name")
        rows = [by_name[name] for name in package["publicNames"]]
        output.append({**package, "operationIds": sorted(row["id"] for row in rows), "occurrenceIds": sorted(item for row in rows for item in row["occurrenceIds"])})
    return output


def review_is_current(review: dict[str, Any]) -> bool:
    commit = review.get("reviewedCommit")
    if not isinstance(commit, str) or len(commit) != 40:
        return False
    try:
        subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=REPO, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except subprocess.CalledProcessError:
        return False
    hashes = review.get("reviewedFileSha256")
    limits = review.get("acceptedLimitations", [])
    return review.get("currentDecision") == "accepted" and review.get("disposition") == "bounded-feasibility" and bool(review.get("reviewer")) and isinstance(hashes, dict) and set(hashes) == REVIEWED_FILES and all(hashes[name] == sha256(HERE / name) for name in REVIEWED_FILES) and {row.get("id") for row in limits} == EXPECTED_LIMITATIONS and all(row.get("status") == "accepted-qualified-limitation" for row in limits) and all(row.get("status") == "resolved" for row in review.get("findings", []))


def exact_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {"type": "object", "additionalProperties": False, "required": list(value), "properties": {key: exact_schema(item) for key, item in value.items()}}
    if isinstance(value, list):
        result: dict[str, Any] = {"type": "array", "minItems": len(value), "maxItems": len(value), "items": False}
        if value:
            result["prefixItems"] = [exact_schema(item) for item in value]
        return result
    return {"const": value}


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source, scope, oracle = load("assessment.source.json"), load("scope.json"), load("sage-10.9-oracle.json")
    benchmark, providers = load("benchmark-sage-10.9.json"), load("provider-measurement.json")
    prerequisites, review = load("prerequisite-audit.json"), load("review-receipt.json")
    packages = resolve_packages(source["workPackages"], scope)
    operations = [item for row in packages for item in row["operationIds"]]
    occurrences = [item for row in packages for item in row["occurrenceIds"]]
    forecast_value = forecast(packages)
    gates = {
        "exactScope": scope["counts"]["operations"] == scope["counts"]["occurrences"] == 15 and all(scope["gates"].values()),
        "oracleComplete": len(oracle["surface"]) == len(oracle["cases"]) == 15 and all(oracle["invariants"].values()),
        "benchmarkLaddersComplete": len(benchmark["rows"]) == 16 and all(row["invariantPassed"] for row in benchmark["rows"]),
        "providerFrameQualified": providers["status"] == "passed" and providers["selectedProviderCalls"] == {} and providers["collector"]["coveredProviders"] == ["gap", "pari", "singular"],
        "prerequisiteGapMeasured": prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"] is False and all(prerequisites["gates"].values()),
        "packageDagClosed": forecast_value["dependencyIdsClosed"] and forecast_value["acyclic"],
        "operationPartitionExact": len(operations) == len(set(operations)) == 15 and set(operations) == {row["id"] for row in scope["operations"]},
        "occurrencePartitionExact": len(occurrences) == len(set(occurrences)) == 15 and set(occurrences) == {row["id"] for row in scope["occurrences"]},
        "fourPlatformFallbackPlanned": all(all(term in row["platformAndFallback"].lower() for term in ("ordinary", "python", "linux x64", "linux arm64", "windows x64", "macos arm64")) for row in packages),
        "reviewedDispositionCandidate": review_is_current(review),
    }
    result = {
        **{key: value for key, value in source.items() if key != "workPackages"},
        "reviewState": "independently-reviewed-awaiting-integration" if gates["reviewedDispositionCandidate"] else source["reviewState"],
        "workPackages": packages,
        "effort": {**source["effort"], "implementationForecast": forecast_value},
        "compatibilityGap": prerequisites["decision"],
        "resourceObservations": {"oracleWallNanoseconds": oracle["telemetry"]["wallNanoseconds"], "oraclePeakRssKilobytes": oracle["telemetry"]["maxRssKilobytes"], "benchmarkPeakRssKilobytes": benchmark["resources"]["maxRssKilobytes"], "largestMeasuredCase": max(benchmark["rows"], key=lambda row: row["medianNanoseconds"]), "largeArtifactsCommitted": False},
        "implementationReceipts": {"status": "not-run-no-complete-sagejs-implementation", "platforms": {"linux-x64": "feasibility evidence only", "linux-arm64": "pending", "windows-x64-native": "pending", "macos-arm64": "pending"}, "fallback": "source-identical ordinary Python; providers forbidden"},
        "measurementReceipts": {"scope": receipt("scope.json"), "oracle": receipt("sage-10.9-oracle.json"), "benchmark": receipt("benchmark-sage-10.9.json"), "providers": receipt("provider-measurement.json"), "prerequisites": receipt("prerequisite-audit.json"), "review": receipt("review-receipt.json"), "generators": {"scope": receipt("generate_scope.py"), "assessment": receipt("generate_assessment.py"), "oracle": receipt("capture_sage_10_9.py"), "benchmark": receipt("benchmark_sage_10_9.py"), "providers": receipt("measure_providers.py"), "prerequisites": receipt("audit_prerequisites.py")}},
        "gates": gates,
    }
    return result, {"$schema": "https://json-schema.org/draft/2020-12/schema", **exact_schema(result)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    for path, value in ((HERE / "assessment.json", assessment), (HERE / "assessment.schema.json", schema)):
        encoded = json.dumps(value, indent=2, sort_keys=True) + "\n"
        if args.check:
            if not path.is_file() or path.read_text() != encoded:
                raise SystemExit(f"stale generated file: {path}")
        else:
            path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

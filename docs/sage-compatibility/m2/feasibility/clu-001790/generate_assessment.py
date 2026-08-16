#!/usr/bin/env python3
"""Generate the fail-closed bounded-feasibility assessment for clu-001790."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
EXPECTED_LIMITATIONS = {
    "implementation-platform-receipts-pending",
    "native-symbol-frame-gap-pari-singular-only",
    "no-sagejs-performance-comparison",
    "process-phase-attribution-bounded",
}
REVIEWED_FILES = {
    "README.md",
    "assessment.source.json",
    "audit_prerequisites.py",
    "benchmark-sage-10.9.json",
    "benchmark_sage_10_9.py",
    "capture_sage_10_9.py",
    "capture_source_provenance.py",
    "generate_assessment.py",
    "generate_scope.py",
    "measure_providers.py",
    "prerequisite-audit.json",
    "provider-measurement.json",
    "run_selected_doctests.py",
    "sage-10.9-oracle.json",
    "scope.json",
    "selected-doctest-execution.json",
    "source-provenance.json",
    "test_feasibility.py",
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
    if len(by_id) != len(packages):
        raise ValueError("duplicate package id")
    if any(dep not in by_id for row in packages for dep in row["dependsOn"]):
        raise ValueError("unknown package dependency")
    visiting: set[str] = set()
    memo: dict[str, tuple[int, int]] = {}

    def visit(package_id: str) -> tuple[int, int]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise ValueError("cyclic package graph")
        visiting.add(package_id)
        row = by_id[package_id]
        predecessors = [visit(dep) for dep in row["dependsOn"]]
        low, high = row["effortBandPersonDays"]
        value = (
            low + max((item[0] for item in predecessors), default=0),
            high + max((item[1] for item in predecessors), default=0),
        )
        visiting.remove(package_id)
        memo[package_id] = value
        return value

    paths = [visit(package_id) for package_id in by_id]
    return {
        "packageCount": len(packages),
        "dependencyIdsClosed": True,
        "acyclic": True,
        "totalPersonDays": {
            "low": sum(row["effortBandPersonDays"][0] for row in packages),
            "high": sum(row["effortBandPersonDays"][1] for row in packages),
        },
        "criticalPathPersonDays": {
            "low": max(value[0] for value in paths),
            "high": max(value[1] for value in paths),
        },
        "perPackageCumulativePathPersonDays": {
            key: {"low": value[0], "high": value[1]} for key, value in sorted(memo.items())
        },
    }


def resolve_packages(source: list[dict[str, Any]], scope: dict[str, Any]) -> list[dict[str, Any]]:
    by_name = {row["doctestName"]: row for row in scope["operations"]}
    output = []
    for package in source:
        missing = set(package["publicNames"]) - set(by_name)
        if missing:
            raise ValueError(f"unknown selected doctest names: {sorted(missing)}")
        operations = [by_name[name] for name in package["publicNames"]]
        output.append(
            {
                **package,
                "operationIds": sorted(row["id"] for row in operations),
                "occurrenceIds": sorted(item for row in operations for item in row["occurrenceIds"]),
            }
        )
    return output


def review_is_current(review: dict[str, Any]) -> bool:
    commit = review.get("reviewedCommit")
    if not isinstance(commit, str) or len(commit) != 40:
        return False
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
            cwd=REPO,
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        return False
    hashes = review.get("reviewedFileSha256")
    limitations = review.get("acceptedLimitations", [])
    return (
        review.get("currentDecision") == "accepted"
        and review.get("disposition") == "bounded-feasibility"
        and bool(review.get("reviewer"))
        and isinstance(hashes, dict)
        and set(hashes) == REVIEWED_FILES
        and all(hashes[name] == sha256(HERE / name) for name in REVIEWED_FILES)
        and {row.get("id") for row in limitations} == EXPECTED_LIMITATIONS
        and all(row.get("status") == "accepted-qualified-limitation" for row in limitations)
        and all(row.get("status") == "resolved" for row in review.get("findings", []))
    )


def exact_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: exact_schema(item) for key, item in value.items()},
        }
    if isinstance(value, list):
        schema: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            schema["prefixItems"] = [exact_schema(item) for item in value]
        return schema
    return {"const": value}


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = load("assessment.source.json")
    scope = load("scope.json")
    oracle = load("sage-10.9-oracle.json")
    selected = load("selected-doctest-execution.json")
    benchmark = load("benchmark-sage-10.9.json")
    providers = load("provider-measurement.json")
    prerequisites = load("prerequisite-audit.json")
    provenance = load("source-provenance.json")
    review = load("review-receipt.json")
    packages = resolve_packages(source["workPackages"], scope)
    assigned_operations = [item for row in packages for item in row["operationIds"]]
    assigned_occurrences = [item for row in packages for item in row["occurrenceIds"]]
    operation_ids = {row["id"] for row in scope["operations"]}
    occurrence_ids = {row["id"] for row in scope["occurrences"]}
    forecast_value = forecast(packages)
    artifact_names = [
        "scope.json",
        "sage-10.9-oracle.json",
        "selected-doctest-execution.json",
        "benchmark-sage-10.9.json",
        "provider-measurement.json",
        "prerequisite-audit.json",
        "source-provenance.json",
    ]
    max_artifact = max((receipt(name) for name in artifact_names), key=lambda row: row["bytes"])
    gates = {
        "exactScope": scope["counts"]["operations"] == 17
        and scope["counts"]["occurrences"] == 108
        and scope["counts"]["assignments"] == 108
        and all(scope["gates"].values()),
        "oracleFrameComplete": len(oracle["selectedExamples"]) == 108
        and {row["operationId"] for row in oracle["selectedExamples"]} == operation_ids
        and all(oracle["gates"].values()),
        "exactSelectedReplayPassed": selected["executionContract"]["selectedOccurrenceCount"] == 108
        and selected["executionContract"]["selectedOperationCount"] == 17
        and all(selected["gates"].values()),
        "benchmarkAndInvariantsComplete": len(benchmark["cases"]) == 7
        and all(benchmark["gates"].values()),
        "providerFrameQualified": providers["status"] == "passed"
        and providers["exactSelectedSemanticsMatched"] is True
        and providers["selectedProviderCalls"] == {}
        and providers["collector"]["coveredNativeProviders"] == ["gap", "pari", "singular"]
        and providers["selectedAdditionalProcessExecutions"]
        == {"$EXTERNAL/sh": 2, "$SAGE_PREFIX/bin/poly-6d.x": 2},
        "sourceSpansComplete": len(provenance["selectedOwnerSpans"]) == 17
        and all(provenance["gates"].values()),
        "prerequisiteGapMeasured": prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"] is False
        and prerequisites["sagejs"]["canonicalPathsPresent"] == []
        and prerequisites["sagejs"]["capabilities"]["toricVarietyFoundation"] is False,
        "packageDagClosed": forecast_value["dependencyIdsClosed"] and forecast_value["acyclic"],
        "operationPartitionExact": len(assigned_operations) == len(set(assigned_operations))
        and set(assigned_operations) == operation_ids,
        "occurrencePartitionExact": len(assigned_occurrences) == len(set(assigned_occurrences))
        and set(assigned_occurrences) == occurrence_ids,
        "fourPlatformFallbackPlanned": all(
            all(
                term in row["platformAndFallback"].lower()
                for term in ("ordinary", "python", "linux x64", "linux arm64", "windows x64", "macos arm64")
            )
            for row in packages
        ),
        "resourceArtifactCeilingBound": max_artifact["bytes"] < 2 * 1024 * 1024,
        "reviewedDispositionCandidate": review_is_current(review),
    }
    largest = max(benchmark["cases"], key=lambda row: row["medianWallNanoseconds"])
    result = {
        **{key: value for key, value in source.items() if key != "workPackages"},
        "reviewState": (
            "independently-reviewed-awaiting-integration"
            if gates["reviewedDispositionCandidate"]
            else source["reviewState"]
        ),
        "workPackages": packages,
        "effort": {**source["effort"], "implementationForecast": forecast_value},
        "compatibilityGap": prerequisites["decision"],
        "resourceObservations": {
            "selectedReplayPeakRssKilobytes": selected["resources"]["maxRssKilobytes"],
            "benchmarkPeakRssKilobytes": max(row["maxRssKilobytesAfter"] for row in benchmark["cases"]),
            "largestMeasuredCase": {
                "caseId": largest["caseId"],
                "medianWallNanoseconds": largest["medianWallNanoseconds"],
                "medianCpuNanoseconds": largest["medianCpuNanoseconds"],
                "maxRssKilobytesAfter": largest["maxRssKilobytesAfter"],
                "semanticSha256": largest["semanticSha256"],
            },
            "largestCommittedEvidenceArtifact": max_artifact,
            "largeArtifactsCommitted": False,
        },
        "implementationReceipts": {
            "status": "not-run-no-complete-sagejs-implementation",
            "platforms": {
                "linux-x64": "feasibility evidence only; implementation receipt pending",
                "linux-arm64": "implementation receipt pending",
                "windows-x64-native": "implementation receipt pending",
                "macos-arm64": "implementation receipt pending",
            },
            "fallback": "source-identical ordinary CPython-parseable Python; Sage/Singular/PALP/process fallback forbidden",
        },
        "measurementReceipts": {
            "scope": receipt("scope.json"),
            "oracle": receipt("sage-10.9-oracle.json"),
            "selectedExecution": receipt("selected-doctest-execution.json"),
            "benchmark": receipt("benchmark-sage-10.9.json"),
            "providers": receipt("provider-measurement.json"),
            "prerequisites": receipt("prerequisite-audit.json"),
            "sourceProvenance": receipt("source-provenance.json"),
            "review": receipt("review-receipt.json"),
            "generators": {
                "scope": receipt("generate_scope.py"),
                "assessment": receipt("generate_assessment.py"),
                "oracle": receipt("capture_sage_10_9.py"),
                "selectedExecution": receipt("run_selected_doctests.py"),
                "benchmark": receipt("benchmark_sage_10_9.py"),
                "providers": receipt("measure_providers.py"),
                "prerequisites": receipt("audit_prerequisites.py"),
                "sourceProvenance": receipt("capture_source_provenance.py"),
            },
        },
        "gates": gates,
    }
    return result, {"$schema": "https://json-schema.org/draft/2020-12/schema", **exact_schema(result)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2, sort_keys=True) + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True) + "\n",
    }
    for path, encoded in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text() != encoded:
                raise SystemExit(f"stale generated file: {path}")
        else:
            path.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

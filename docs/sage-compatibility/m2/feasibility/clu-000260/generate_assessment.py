#!/usr/bin/env python3
"""Generate the fail-closed bounded-feasibility assessment for ``clu-000260``."""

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
    "pynac-ginac-boundary-uncovered",
    "one-case-per-operation-oracle",
    "implementation-platform-receipts-pending",
}
REVIEWED_FILES = {
    "assessment.source.json",
    "audit_prerequisites.py",
    "benchmark-sage-10.9.json",
    "benchmark_sage_10_9.py",
    "capture_sage_10_9.py",
    "capture_sagejs_prerequisite.py",
    "capture_source_provenance.py",
    "generate_assessment.py",
    "generate_scope.py",
    "measure_providers.py",
    "prerequisite-audit.json",
    "provider-measurement.json",
    "sage-10.9-oracle.json",
    "sagejs-prerequisite-observation.json",
    "scope.json",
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
    }


def resolve_packages(source: list[dict[str, Any]], scope: dict[str, Any]) -> list[dict[str, Any]]:
    by_name = {row["publicName"]: row for row in scope["operations"]}
    output = []
    for package in source:
        missing = set(package["publicNames"]) - set(by_name)
        if missing:
            raise ValueError(f"unknown public names: {sorted(missing)}")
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
    oracle_ids = {row["operationId"] for row in oracle["cases"]}
    forecast_value = forecast(packages)
    gates = {
        "exactScope": scope["counts"]["operations"] == 27
        and scope["counts"]["occurrences"] == 27
        and all(scope["gates"].values()),
        "oracleComplete": len(oracle["cases"]) == 27
        and oracle_ids == operation_ids
        and all(row["outcome"]["status"] == "returned" for row in oracle["cases"]),
        "benchmarkLaddersComplete": len(benchmark["rows"]) == 20
        and all(row["determinismInvariantPassed"] for row in benchmark["rows"]),
        "providerFrameQualified": providers["status"] == "passed"
        and providers["semanticOracleMatched"] is True
        and providers["selectedProviderCalls"] == {}
        and providers["collector"]["coveredNativeProviders"] == ["gap", "pari", "singular"]
        and sum(providers["processExecutions"].values()) == 6,
        "sourceSpansComplete": len(provenance["methods"]) == 27 and all(provenance["gates"].values()),
        "prerequisiteGapMeasured": prerequisites["decision"]["completeSurfaceImplementableInClaimedPaths"] is False
        and prerequisites["sagejs"]["sameNameSelectedMethods"] == ["simplify"]
        and prerequisites["sagejs"]["sameNameMethodSemanticObservation"]["exactSemanticMatch"] is False
        and len(prerequisites["sagejs"]["missingSelectedMethods"]) == 26,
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
        "reviewedDispositionCandidate": review_is_current(review),
    }
    oracle_wall = sum(row["wallNanoseconds"] for row in oracle["cases"])
    result = {
        **{key: value for key, value in source.items() if key != "workPackages"},
        "reviewState": "independently-reviewed-awaiting-integration"
        if gates["reviewedDispositionCandidate"]
        else source["reviewState"],
        "workPackages": packages,
        "effort": {**source["effort"], "implementationForecast": forecast_value},
        "compatibilityGap": prerequisites["decision"],
        "resourceObservations": {
            "oracleWallNanoseconds": oracle_wall,
            "oraclePeakRssKilobytes": oracle["resources"]["maxRssKilobytes"],
            "benchmarkPeakRssKilobytes": benchmark["resources"]["maxRssKilobytes"],
            "largestMeasuredCase": max(benchmark["rows"], key=lambda row: row["medianWallNanoseconds"]),
            "largeArtifactsCommitted": False,
        },
        "implementationReceipts": {
            "status": "not-run-no-complete-sagejs-implementation",
            "platforms": {
                "linux-x64": "feasibility evidence only",
                "linux-arm64": "implementation receipt pending",
                "windows-x64-native": "implementation receipt pending",
                "macos-arm64": "implementation receipt pending",
            },
            "fallback": "source-identical ordinary CPython-parseable Python; provider fallback forbidden",
        },
        "measurementReceipts": {
            "scope": receipt("scope.json"),
            "oracle": receipt("sage-10.9-oracle.json"),
            "benchmark": receipt("benchmark-sage-10.9.json"),
            "providers": receipt("provider-measurement.json"),
            "prerequisites": receipt("prerequisite-audit.json"),
            "sagejsPrerequisiteObservation": receipt("sagejs-prerequisite-observation.json"),
            "sourceProvenance": receipt("source-provenance.json"),
            "review": receipt("review-receipt.json"),
            "generators": {
                "scope": receipt("generate_scope.py"),
                "assessment": receipt("generate_assessment.py"),
                "oracle": receipt("capture_sage_10_9.py"),
                "sagejsPrerequisiteObservation": receipt("capture_sagejs_prerequisite.py"),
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

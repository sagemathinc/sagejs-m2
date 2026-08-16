#!/usr/bin/env python3
"""Receipt-bind and validate the clu-003110 bounded-feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": digest(path)}


def critical_path(packages: list[dict[str, Any]], bound: str) -> tuple[int, list[str]]:
    by_id = {row["id"]: row for row in packages}
    visiting: set[str] = set()
    memo: dict[str, tuple[int, list[str]]] = {}

    def visit(package_id: str) -> tuple[int, list[str]]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting or package_id not in by_id:
            raise RuntimeError(f"invalid package dependency {package_id}")
        visiting.add(package_id)
        predecessor = (0, [])
        for dependency in by_id[package_id]["dependsOn"]:
            candidate = visit(dependency)
            if candidate[0] > predecessor[0]:
                predecessor = candidate
        visiting.remove(package_id)
        result = (
            predecessor[0] + by_id[package_id]["estimateImplementerDays"][bound],
            [*predecessor[1], package_id],
        )
        memo[package_id] = result
        return result

    return max((visit(package_id) for package_id in by_id), key=lambda row: row[0])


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
        }
        if value:
            schema["prefixItems"] = [exact_schema(item) for item in value]
        return schema
    return {"const": value}


def generate() -> dict[str, Any]:
    source = load("assessment-source.json")
    scope = load("scope.json")
    semantic = load("measurement.json")
    providers = load("provider-measurement.json")
    sagejs = load("sagejs-measurement.json")
    sage_benchmark = load("sage-benchmark.json")
    sagejs_benchmark = load("sagejs-benchmark.json")
    review = load("review-receipt.json")
    packages = source["workPackages"]
    for package in packages:
        package["benchmarkLadder"] = source["packagePolicy"]["benchmarkLadder"]
        package["resourceEnvelope"] = source["packagePolicy"][
            "resourceEnvelopePerLargestCase"
        ]
        package["platformPolicy"] = source["packagePolicy"]["platformPolicy"]
        package["verificationPlan"] = {
            "independentOracle": "Pinned Sage 10.9 output fixtures are offline inputs; package certificates are checked without importing Sage or a forbidden whole CAS.",
            "invariants": package["deliverables"],
            "outputEquivalence": [
                "canonical dimensions, parents, entries, polynomials, modules, booleans and errors",
                "dynamic fallback and any declared native route return equal normalized outputs",
            ],
        }
        package["acceptanceReceipt"] = {
            "id": "receipt:" + package["id"],
            "operations": package["operations"],
            "requiredEvidence": [
                "correctness-oracle",
                "certificate-validation",
                "benchmark-resource",
                "linux-x64",
                "native-windows-x64",
                "forced-dynamic-fallback",
                "provider-audit",
            ],
        }
    operations = {name.rsplit(".", 1)[-1] for name in (row["publicName"] for row in scope["operations"])}
    package_operations = {
        operation for package in packages for operation in package["operations"]
    }
    provider_totals: dict[str, int] = {}
    for result in providers["results"]:
        for provider, count in result["providerCalls"].items():
            provider_totals[provider] = provider_totals.get(provider, 0) + count
    low_path = critical_path(packages, "low")
    high_path = critical_path(packages, "high")
    total = {
        bound: sum(row["estimateImplementerDays"][bound] for row in packages)
        for bound in ("low", "high")
    }
    result = dict(source)
    result["artifactKind"] = "sagejs-m2-bounded-feasibility-assessment"
    result["evidenceReceipts"] = {
        name: receipt(filename)
        for name, filename in {
            "scope": "scope.json",
            "scopeGenerator": "generate_scope.py",
            "semantic": "measurement.json",
            "semanticRunner": "run_semantic_probes.py",
            "probe": "probe_case.py",
            "providers": "provider-measurement.json",
            "providerRunner": "run_provider_probes.py",
            "providerBuilder": "build_provider_interposer.py",
            "sagejs": "sagejs-measurement.json",
            "sagejsRunner": "measure_sagejs.cjs",
            "sageBenchmark": "sage-benchmark.json",
            "sageBenchmarkRunner": "benchmark_sage.py",
            "sagejsBenchmark": "sagejs-benchmark.json",
            "sagejsBenchmarkRunner": "benchmark_sagejs.cjs",
            "assessmentSource": "assessment-source.json",
            "independentReview": "review-receipt.json",
        }.items()
    }
    result["measuredFacts"] = {
        "operationCount": scope["counts"]["operations"],
        "occurrenceCount": scope["counts"]["occurrences"],
        "staticClueCount": scope["counts"]["staticClues"],
        "staticCluesByProvider": scope["counts"]["staticCluesByProvider"],
        "sageCaseCount": len(semantic["results"]),
        "sageOperationsExecuted": semantic["operations"],
        "slowestCaseNanoseconds": max(
            row["observation"]["timing"]["caseNanoseconds"]
            for row in semantic["results"]
        ),
        "peakRssKilobytes": max(
            row["observation"]["maxRssKilobytes"] for row in semantic["results"]
        ),
        "providerCalls": dict(sorted(provider_totals.items())),
        "sagejsPresentOperations": sorted(
            name for name, present in sagejs["surfaces"].items() if present
        ),
        "sagejsMissingOperations": sorted(
            name for name, present in sagejs["surfaces"].items() if not present
        ),
        "benchmark": {
            "caseIds": [row["caseId"] for row in sage_benchmark["results"]],
            "sageMedianWallNanoseconds": {
                row["caseId"]: row["medianWallNanoseconds"]
                for row in sage_benchmark["results"]
            },
            "sagejsMedianWallNanoseconds": {
                row["caseId"]: row["medianWallNanoseconds"]
                for row in sagejs_benchmark["results"]
            },
            "equalNormalizedOutputCases": sorted(
                left["caseId"]
                for left, right in zip(
                    sage_benchmark["results"], sagejs_benchmark["results"]
                )
                if left["caseId"] == right["caseId"]
                and left["outputSha256"] == right["outputSha256"]
            ),
            "qualifier": "Calibration only: hosts and timing scopes differ, so no cross-runtime speed ratio is inferred.",
        },
    }
    result["effort"] = {
        "derivedTotalImplementerDays": total,
        "forecastCriticalPathImplementerDays": {
            "low": low_path[0],
            "high": high_path[0],
        },
        "criticalPathPackageIds": {"low": low_path[1], "high": high_path[1]},
        "estimationQualifier": "Implementer-days are package-planning bounds, not elapsed-time promises; integration review and native Windows queue time are excluded."
    }
    result["gates"] = {
        "exactClusterBound": scope["clusterId"] == "clu-003110"
        and len(operations) == 17,
        "allOperationsAccounted": operations == package_operations,
        "allOccurrencesAccounted": scope["counts"]["occurrences"] == 17,
        "allStaticCluesAccounted": scope["counts"]["staticClues"] == 58
        and sum(scope["counts"]["staticCluesByProvider"].values()) == 58,
        "sageOracleComplete": len(semantic["results"]) == 7
        and all(row["status"] == "passed" for row in semantic["results"])
        and set(semantic["operations"]) == operations,
        "exactProviderTraceComplete": len(providers["results"]) == 7
        and providers["collectorCoverage"]["coveredProviders"]
        == ["flint", "fplll", "gmp", "ntl", "pari", "singular"]
        and provider_totals.get("pari") == 237
        and provider_totals.get("singular") == 56,
        "sagejsGapMeasured": all(sagejs["gates"].values())
        and len(result["measuredFacts"]["sagejsPresentOperations"]) == 9
        and len(result["measuredFacts"]["sagejsMissingOperations"]) == 8,
        "compatibilityGapPreserved": source["compatibilityGap"]["status"]
        == "preserved-not-implemented",
        "benchmarkResourceCaptured": len(sage_benchmark["results"]) == 4
        and len(sagejs_benchmark["results"]) == 4
        and result["measuredFacts"]["benchmark"]["caseIds"]
        == [row["caseId"] for row in sagejs_benchmark["results"]]
        and result["measuredFacts"]["benchmark"]["equalNormalizedOutputCases"]
        == ["charpoly-16x16", "transpose-64x96"]
        and sage_benchmark["maxRssKilobytes"] > 0
        and sagejs_benchmark["resourceObservation"]["maxRSS"] > 0,
        "finitePackagesClosed": all(
            set(row["dependsOn"]).issubset({item["id"] for item in packages})
            and row["estimateImplementerDays"]["low"] > 0
            and row["estimateImplementerDays"]["high"]
            >= row["estimateImplementerDays"]["low"]
            and row["benchmarkLadder"]["dimensions"]
            and row["verificationPlan"]["invariants"]
            and row["platformPolicy"]["nativeWindowsX64"] == "required"
            and row["platformPolicy"]["dynamicFallback"].startswith("required")
            for row in packages
        ),
        "forbiddenWholeCasRejected": source["providerPolicy"]["runtimeDecision"]
        == "reject-forbidden-whole-cas-runtime-and-fallback",
        "reviewedDispositionCandidate": review["currentDecision"] == "accepted"
        and review["receiptReview"]["status"] == "accepted",
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = generate()
    assessment = json.dumps(result, indent=2, sort_keys=True) + "\n"
    schema = json.dumps(
        {"$schema": "https://json-schema.org/draft/2020-12/schema", **exact_schema(result)},
        indent=2,
        sort_keys=True,
    ) + "\n"
    outputs = {
        HERE / "assessment.json": assessment,
        HERE / "assessment.schema.json": schema,
    }
    if args.check:
        for path, expected in outputs.items():
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                raise SystemExit(f"stale generated assessment artifact: {path}")
        print("validated clu-003110 bounded-feasibility assessment")
        return 0
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

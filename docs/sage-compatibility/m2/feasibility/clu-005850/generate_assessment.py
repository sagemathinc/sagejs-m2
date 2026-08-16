#!/usr/bin/env python3
"""Generate the receipt-bound ``clu-005850`` feasibility assessment."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    data = path.read_bytes()
    return {
        "path": name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def critical_path(packages: list[dict[str, Any]], bound: str) -> tuple[int, list[str]]:
    by_id = {row["id"]: row for row in packages}
    active: set[str] = set()
    memo: dict[str, tuple[int, list[str]]] = {}

    def visit(package_id: str) -> tuple[int, list[str]]:
        if package_id in memo:
            return memo[package_id]
        if package_id in active or package_id not in by_id:
            raise RuntimeError(f"invalid package dependency: {package_id}")
        active.add(package_id)
        predecessor = (0, [])
        for dependency in by_id[package_id]["dependsOn"]:
            candidate = visit(dependency)
            if candidate[0] > predecessor[0]:
                predecessor = candidate
        active.remove(package_id)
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
    authority = load("source-authority.json")
    sage = load("sage-10.9.json")
    providers = load("provider-measurement.json")
    sagejs = load("sagejs-baseline.json")
    review = load("review-receipt.json")
    selected = set(scope["selectedPublicNames"])
    packages = copy.deepcopy(source["workPackages"])
    package_ids = {row["id"] for row in packages}
    package_operations = []
    for package in packages:
        operation_names = package.pop("operationNames")
        operation_prefixes = package.pop("operationPrefixes")
        operations = sorted(
            name
            for name in selected
            if name in operation_names
            or any(name.startswith(prefix) for prefix in operation_prefixes)
        )
        package["operations"] = operations
        package_operations.extend(operations)
        package["benchmarkLadder"] = source["packagePolicy"]["benchmarkLadder"]
        package["resourceEnvelope"] = source["packagePolicy"][
            "resourceEnvelopePerLargestCase"
        ]
        package["platformPolicy"] = source["packagePolicy"]["platformPolicy"]
        package["verificationPlan"] = {
            "independentOracle": "Pinned Sage 10.9 fixtures and certificates are offline inputs, never runtime dependencies.",
            "invariants": package["deliverables"],
            "outputEquivalence": [
                "parents, types, representations, coefficient mappings, warnings, and errors normalize equally",
                "dynamic fallback and any declared native/provider route return equal normalized outputs",
                "serialization constructors round-trip values, parents, precision, and version semantics",
            ],
        }
        package["acceptanceReceipt"] = {
            "id": "receipt:" + package["id"],
            "operations": operations,
            "requiredEvidence": [
                "sage-10.9-differential",
                "provider-boundary",
                "benchmark-resource",
                "linux-x64",
                "linux-arm64",
                "native-windows-x64",
                "macos-arm64",
                "forced-dynamic-fallback",
            ],
        }

    bounds: dict[str, list[tuple[int, int, str]]] = {}
    for name, row in authority["selectedDefinitions"].items():
        bounds.setdefault(row["sourcePath"], []).append(
            (row["lineStart"], row["lineEnd"], name)
        )
    direct_clues = []
    for clue in scope["staticHistoricalClues"]:
        matches = [
            name
            for low, high, name in bounds.get(clue["path"], [])
            if low <= clue["line"] <= high
        ]
        if matches:
            direct_clues.append(
                {
                    "clueId": clue["clueId"],
                    "providerId": clue["providerId"],
                    "selectedDefinitions": matches,
                }
            )
    direct_counts = Counter(row["providerId"] for row in direct_clues)
    provider_totals: Counter[str] = Counter()
    for row in providers["results"]:
        provider_totals.update(row["providerCalls"])
    sage_runs = sage["runs"]
    result_hashes = {
        name: sorted(
            {
                case["resultSha256"]
                for run in sage_runs
                for case in run["cases"]
                if case["publicName"] == name
            }
        )
        for name in selected
    }
    benchmark = []
    for implementation in ("polydict", "libsingular"):
        for terms in (8, 32, 128, 512):
            observations = [
                row
                for run in sage_runs
                for row in run["benchmark"]
                if row["implementation"] == implementation and row["terms"] == terms
            ]
            elapsed = [row["elapsedNanoseconds"] for row in observations]
            hashes = sorted({row["outputSha256"] for row in observations})
            benchmark.append(
                {
                    "implementation": implementation,
                    "terms": terms,
                    "samples": len(observations),
                    "minimumNanoseconds": min(elapsed),
                    "medianNanoseconds": int(statistics.median(elapsed)),
                    "maximumNanoseconds": max(elapsed),
                    "stableOutputSha256": hashes[0] if len(hashes) == 1 else None,
                }
            )
    sagejs_runs = sagejs["runs"]
    baseline = sagejs_runs[0]["result"]
    low_path = critical_path(packages, "low")
    high_path = critical_path(packages, "high")
    result = copy.deepcopy(source)
    result["artifactKind"] = "sagejs-m2-bounded-feasibility-assessment"
    result["workPackages"] = packages
    result["evidenceReceipts"] = {
        name: receipt(filename)
        for name, filename in {
            "scope": "scope.json",
            "scopeGenerator": "generate_scope.py",
            "sourceAuthority": "source-authority.json",
            "sourceCollector": "collect_source_authority.py",
            "sageOracle": "sage-10.9.json",
            "sageProbe": "probe_case.py",
            "sageRunner": "run_sage_probes.py",
            "providers": "provider-measurement.json",
            "providerRunner": "run_provider_probes.py",
            "providerBuilder": "build_provider_interposer.py",
            "sagejsBaseline": "sagejs-baseline.json",
            "sagejsProbe": "probe_sagejs.py",
            "sagejsRunner": "run_sagejs_probe.py",
            "assessmentSource": "assessment-source.json",
            "independentReview": "review-receipt.json",
        }.items()
    }
    result["measuredFacts"] = {
        "operationCount": len(selected),
        "occurrenceCount": sum(
            len(row["occurrences"]) for row in scope["operationBindings"]
        ),
        "sourceFileCount": len(authority["files"]),
        "selectedDefinitionCount": len(authority["selectedDefinitions"]),
        "staticClues": {
            "total": scope["clueSummary"]["total"],
            "byProvider": scope["clueSummary"]["byProvider"],
            "insideSelectedDefinitions": len(direct_clues),
            "insideSelectedDefinitionsByProvider": dict(sorted(direct_counts.items())),
            "moduleNeighborOnly": scope["clueSummary"]["total"] - len(direct_clues),
            "directClues": direct_clues,
        },
        "sageOracle": {
            "freshProcessRuns": len(sage_runs),
            "casesPerRun": [len(run["cases"]) for run in sage_runs],
            "stableResultSha256": {
                name: hashes[0] if len(hashes) == 1 else None
                for name, hashes in sorted(result_hashes.items())
            },
            "peakRssKilobytes": max(run["maxRssKilobytes"] for run in sage_runs),
            "benchmark": benchmark,
        },
        "providers": {
            "evidenceKind": providers["evidenceKind"],
            "coveredSymbolsByProvider": providers["interposer"]["symbolsByProvider"],
            "selectedCallTotals": dict(sorted(provider_totals.items())),
            "operationsWithSingularCalls": sorted(
                row["publicName"]
                for row in providers["results"]
                if row["providerCalls"].get("singular")
            ),
            "operationsWithNtlCalls": sorted(
                row["publicName"]
                for row in providers["results"]
                if row["providerCalls"].get("ntl")
            ),
            "operationsWithMpfrCalls": sorted(
                row["publicName"]
                for row in providers["results"]
                if row["providerCalls"].get("mpfr")
            ),
        },
        "sagejsBaseline": {
            "freshProcessRuns": len(sagejs_runs),
            "stableResultSha256": sorted({run["resultSha256"] for run in sagejs_runs}),
            "medianElapsedNanoseconds": int(
                statistics.median(run["elapsedNanoseconds"] for run in sagejs_runs)
            ),
            "peakChildRssKilobytes": max(
                run["maxChildRssKilobytes"] for run in sagejs_runs
            ),
            "moduleStatuses": baseline["moduleImports"],
            "selectedStatuses": baseline["selectedSurface"],
            "prerequisites": baseline["prerequisites"],
            "multivariateConstruction": baseline["multivariateConstruction"],
            "unifiedMultivariate": baseline["unifiedMultivariate"],
            "runtimeCommit": sagejs["execution"]["sagejsCommit"],
            "nativeAddon": sagejs["execution"]["nativeAddon"],
        },
        "measurementQualifier": "Sage and Sage.js ran on the same compute-vm, but Sage.js lacks the selected surface; no cross-runtime speed ratio is inferred.",
    }
    result["effort"] = {
        "derivedTotalImplementerDays": {
            bound: sum(row["estimateImplementerDays"][bound] for row in packages)
            for bound in ("low", "high")
        },
        "forecastCriticalPathImplementerDays": {
            "low": low_path[0],
            "high": high_path[0],
        },
        "criticalPathPackageIds": {"low": low_path[1], "high": high_path[1]},
        "estimationQualifier": "Implementer-days are finite package bounds, not elapsed-time promises; platform queue and independent review are excluded.",
    }
    result["gates"] = {
        "exactScopeBound": len(selected) == 29
        and result["measuredFacts"]["occurrenceCount"] == 29
        and all(scope["gates"].values()),
        "pilotNeighborNotMisreported": not scope["workflowScopeFinding"][
            "selectedSurfaceExercised"
        ],
        "exactSourceBound": set(authority["selectedDefinitions"]) == selected
        and len(authority["files"]) == 8,
        "allCluesDisposed": result["measuredFacts"]["staticClues"][
            "insideSelectedDefinitions"
        ]
        == 58
        and result["measuredFacts"]["staticClues"]["moduleNeighborOnly"] == 521
        and direct_counts == {"singular": 58},
        "sageOracleCompleteAndStable": len(sage_runs) == 5
        and all(len(run["cases"]) == 29 for run in sage_runs)
        and all(len(hashes) == 1 for hashes in result_hashes.values())
        and sage["probe"] == receipt("probe_case.py"),
        "benchmarkLadderStable": len(benchmark) == 8
        and all(row["samples"] == 5 and row["stableOutputSha256"] for row in benchmark),
        "providerTraceComplete": len(providers["results"]) == 29
        and providers["inputs"]["probe"] == receipt("probe_case.py")
        and dict(sorted(provider_totals.items()))
        == {"gmp": 1859, "mpfr": 2116, "ntl": 130, "singular": 13},
        "sagejsBaselineStable": len(sagejs_runs) == 5
        and len(result["measuredFacts"]["sagejsBaseline"]["stableResultSha256"]) == 1
        and sagejs["probe"] == receipt("probe_sagejs.py")
        and sagejs["scope"] == receipt("scope.json"),
        "sagejsGapReproduced": all(
            row["status"] == "missing" for row in baseline["moduleImports"].values()
        )
        and all(
            row["status"] == "missing" for row in baseline["selectedSurface"].values()
        )
        and baseline["multivariateConstruction"]["namesList"]["status"] == "present"
        and sum(
            row["status"] == "present"
            for row in baseline["unifiedMultivariate"].values()
        )
        == 1,
        "operationsAccountedExactlyOnce": set(package_operations) == selected
        and len(package_operations) == len(selected),
        "finitePackagesClosed": all(
            set(row["dependsOn"]).issubset(package_ids)
            and row["estimateImplementerDays"]["low"] > 0
            and row["estimateImplementerDays"]["high"]
            >= row["estimateImplementerDays"]["low"]
            and row["platformPolicy"]["nativeWindowsX64"] == "required"
            and row["platformPolicy"]["dynamicFallback"].startswith("required")
            for row in packages
        ),
        "forbiddenWholeCasRejected": source["providerPolicy"]["runtimeDecision"]
        == "reject-forbidden-whole-cas-runtime-and-fallback",
        "compatibilityGapPreserved": source["compatibilityGap"]["status"]
        == "preserved-not-implemented",
        "independentlyReviewed": review["decision"] == "approved"
        and review["reviewedCommit"] == "e26297913cced99d0b69bfb39f09c75870cd6528"
        and not review["blockers"],
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(result, indent=2, sort_keys=True) + "\n",
        HERE / "assessment.schema.json": json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                **exact_schema(result),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
    }
    if args.check:
        for path, expected in outputs.items():
            if not path.exists() or path.read_text() != expected:
                raise SystemExit(f"stale generated artifact: {path}")
        print("validated clu-005850 bounded-feasibility assessment")
        return 0
    for path, content in outputs.items():
        path.write_text(content)
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

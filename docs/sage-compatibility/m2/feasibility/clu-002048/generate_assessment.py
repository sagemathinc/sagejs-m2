#!/usr/bin/env python3
"""Generate the closed receipt-bound ``clu-002048`` assessment."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import statistics
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def receipt(name: str) -> dict[str, Any]:
    data = (HERE / name).read_bytes()
    return {
        "path": name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def exact_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: exact_schema(item) for key, item in value.items()},
        }
    if isinstance(value, list):
        result: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
        }
        if value:
            result["prefixItems"] = [exact_schema(item) for item in value]
        return result
    return {"const": value}


def critical_path(packages: list[dict[str, Any]], bound: str) -> tuple[int, list[str]]:
    by_id = {row["id"]: row for row in packages}
    memo: dict[str, tuple[int, list[str]]] = {}
    active: set[str] = set()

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

    return max((visit(package_id) for package_id in by_id), key=lambda item: item[0])


def generate() -> dict[str, Any]:
    source = load("assessment-source.json")
    scope = load("scope.json")
    sage = load("sage-10.9.json")
    providers = load("provider-assessment.json")
    sagejs = load("sagejs-baseline.json")
    review = load("review-receipt.json")
    bindings = scope["operationBindings"]
    operations = {row["operation"]["doctestName"]: row for row in bindings}
    packages = copy.deepcopy(source["workPackages"])
    explicitly_owned = {
        name for package in packages for name in package["operationNames"]
    }
    assigned_names: list[str] = []
    assigned_occurrences: list[str] = []
    assigned_clues: list[str] = []
    for package in packages:
        operation_names = package.pop("operationNames")
        operation_suffixes = package.pop("operationSuffixes")
        names = sorted(
            name
            for name in operations
            if name in operation_names
            or (
                name not in explicitly_owned
                and any(name.endswith(suffix) for suffix in operation_suffixes)
            )
        )
        package["operations"] = [
            {
                "operationId": operations[name]["operation"]["id"],
                "doctestName": name,
                "occurrenceIds": [row["id"] for row in operations[name]["occurrences"]],
            }
            for name in names
        ]
        assigned_names.extend(names)
        assigned_occurrences.extend(
            occurrence
            for row in package["operations"]
            for occurrence in row["occurrenceIds"]
        )
        if package["id"].endswith("wp7-weil-msolve"):
            package["providerClueIds"] = scope["clueSets"]["focusedMsolve"]
        elif package["id"].endswith("wp8-provider-packaging"):
            package["providerClueIds"] = scope["clueSets"]["historicalSingular"]
        else:
            package["providerClueIds"] = []
        assigned_clues.extend(package["providerClueIds"])
        package["benchmarkLadder"] = source["packagePolicy"]["benchmarkLadder"]
        package["resourceEnvelope"] = source["packagePolicy"][
            "resourceEnvelopePerLargestCase"
        ]
        package["platformPolicy"] = source["packagePolicy"]["platformPolicy"]
        package["acceptanceReceipt"] = {
            "requiredEvidence": [
                "pinned-sage-10.9-differential",
                "independent-invariants",
                "provider-capability-and-forced-off",
                "benchmark-resource",
                "linux-x64",
                "linux-arm64",
                "native-windows-x64",
                "macos-arm64",
            ]
        }

    expected_names = set(operations)
    expected_occurrences = {
        row["id"] for binding in bindings for row in binding["occurrences"]
    }
    expected_clues = {row["clueId"] for row in scope["providerClues"]}
    result_hashes = {
        name: sorted(
            {
                case["resultSha256"]
                for run in sage["runs"]
                for case in run["cases"]
                if case["doctestName"] == name
            }
        )
        for name in expected_names
    }
    benchmark = []
    for count in (2, 4, 8, 16):
        rows = [
            row
            for run in sage["runs"]
            for row in run["benchmark"]
            if row["generatorCount"] == count
        ]
        elapsed = [row["elapsedNanoseconds"] for row in rows]
        hashes = sorted({row["outputSha256"] for row in rows})
        benchmark.append(
            {
                "generatorCount": count,
                "samples": len(rows),
                "minimumNanoseconds": min(elapsed),
                "medianNanoseconds": int(statistics.median(elapsed)),
                "maximumNanoseconds": max(elapsed),
                "stableOutputSha256": hashes[0] if len(hashes) == 1 else None,
            }
        )
    baseline_runs = sagejs["runs"]
    baseline = baseline_runs[0]["result"]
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
            "sageOracle": "sage-10.9.json",
            "sageProbe": "probe_case.py",
            "sageRunner": "run_sage_probes.py",
            "providers": "provider-assessment.json",
            "providerGenerator": "generate_provider_assessment.py",
            "sagejsBaseline": "sagejs-baseline.json",
            "sagejsProbe": "probe_sagejs.py",
            "sagejsRunner": "run_sagejs_probe.py",
            "assessmentSource": "assessment-source.json",
            "independentReview": "review-receipt.json",
        }.items()
    }
    result["measuredFacts"] = {
        "operationCount": len(expected_names),
        "occurrenceCount": len(expected_occurrences),
        "providerClues": scope["clueSummary"],
        "pinnedSources": sage["sources"],
        "sageOracle": {
            "freshProcessRuns": len(sage["runs"]),
            "casesPerRun": [len(run["cases"]) for run in sage["runs"]],
            "stableResultSha256": {
                name: hashes[0] if len(hashes) == 1 else None
                for name, hashes in sorted(result_hashes.items())
            },
            "fullLongDoctest": sage["fullLongDoctest"],
            "peakChildRssKilobytes": max(
                run["maxChildRssKilobytes"] for run in sage["runs"]
            ),
            "benchmark": benchmark,
        },
        "providerAssessment": {
            "rowCount": len(providers["rows"]),
            "pilotDynamicEvidence": providers["pilotDynamicEvidence"],
            "contracts": providers["providerContracts"],
        },
        "sagejsBaseline": {
            "freshProcessRuns": len(baseline_runs),
            "stableResultSha256": sorted(
                {run["resultSha256"] for run in baseline_runs}
            ),
            "runtimeCommit": sagejs["execution"]["sagejsCommit"],
            "sourceReceipts": sagejs["sourceReceipts"],
            "moduleStatuses": baseline["moduleImports"],
            "selectedStatuses": baseline["selectedSurface"],
            "prerequisites": baseline["prerequisites"],
        },
        "measurementQualifier": "Pinned Sage and current Sage.js were measured on Linux x64. Sage.js lacks the selected surface, so no cross-runtime speed ratio is inferred; the committed ladder sizes the future acceptance work only.",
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
        "qualifier": "Finite implementer-day bounds exclude CI queue time and independent acceptance review.",
    }
    result["gates"] = {
        "exactScopeBound": all(scope["gates"].values()),
        "allOperationsAccountedExactlyOnce": len(assigned_names)
        == len(set(assigned_names))
        == 30
        and set(assigned_names) == expected_names,
        "allOccurrencesAccountedExactlyOnce": len(assigned_occurrences)
        == len(set(assigned_occurrences))
        == 376
        and set(assigned_occurrences) == expected_occurrences,
        "allProviderCluesAccountedExactlyOnce": len(assigned_clues)
        == len(set(assigned_clues))
        == 581
        and set(assigned_clues) == expected_clues,
        "providerAssessmentClosed": all(providers["gates"].values()),
        "sageOracleCompleteStableAndBound": len(sage["runs"]) == 5
        and all(len(run["cases"]) == 30 for run in sage["runs"])
        and all(len(hashes) == 1 for hashes in result_hashes.values())
        and all(
            case["result"]["status"] == "returned"
            for run in sage["runs"]
            for case in run["cases"]
        )
        and sage["probe"] == receipt("probe_case.py"),
        "fullPinnedDoctestPassed": sage["fullLongDoctest"]["status"] == "passed"
        and sage["fullLongDoctest"]["tests"] == 2352,
        "benchmarkStable": len(benchmark) == 4
        and all(row["samples"] == 5 and row["stableOutputSha256"] for row in benchmark),
        "sagejsBaselineStableAndBound": len(baseline_runs) == 5
        and len({run["resultSha256"] for run in baseline_runs}) == 1
        and sagejs["probe"] == receipt("probe_sagejs.py")
        and sagejs["scope"] == receipt("scope.json"),
        "sagejsGapAndPrerequisitesReproduced": all(
            row["status"] == "missing" for row in baseline["moduleImports"].values()
        )
        and all(
            row["status"] == "missing" for row in baseline["selectedSurface"].values()
        )
        and all(
            baseline["prerequisites"][name]["status"] == "present"
            for name in (
                "multivariateRing",
                "multivariateElement",
                "polynomialIdeal",
                "groebnerBasis",
                "idealMembership",
            )
        )
        and baseline["prerequisites"]["noncommutativeFreeAlgebra"]["status"]
        == "failed",
        "finitePackagesAndFourPlatformsClosed": all(
            row["estimateImplementerDays"]["low"] > 0
            and row["estimateImplementerDays"]["high"]
            >= row["estimateImplementerDays"]["low"]
            and row["platformPolicy"]["nativeWindowsX64"] == "required"
            and row["platformPolicy"]["dynamicFallback"]
            == "required and forced in tests"
            for row in packages
        ),
        "noPartialImplementationMisreported": not result["implementedInThisLane"]
        and result["compatibilityGap"]["status"] == "preserved-not-implemented",
        "independentlyReviewed": review["decision"] == "approved"
        and isinstance(review["reviewedCommit"], str)
        and len(review["reviewedCommit"]) == 40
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
        return 0
    for path, content in outputs.items():
        path.write_text(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

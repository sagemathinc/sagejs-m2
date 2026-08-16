#!/usr/bin/env python3
"""Receipt-bind the ``clu-000777`` bounded-feasibility assessment."""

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
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    data = path.read_bytes()
    return {
        "path": name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def critical_path(packages: list[dict[str, Any]], bound: str) -> tuple[int, list[str]]:
    by_id = {package["id"]: package for package in packages}
    visiting: set[str] = set()
    memo: dict[str, tuple[int, list[str]]] = {}

    def visit(package_id: str) -> tuple[int, list[str]]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting or package_id not in by_id:
            raise RuntimeError(f"invalid package dependency: {package_id}")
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


def benchmark_summary(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keys = [(row["workload"], row["size"]) for row in runs[0]["benchmark"]]
    output = []
    for workload, size in keys:
        observations = [
            row
            for run in runs
            for row in run["benchmark"]
            if row["workload"] == workload and row["size"] == size
        ]
        elapsed = [row["elapsedNanoseconds"] for row in observations]
        hashes = sorted({row["outputSha256"] for row in observations})
        output.append(
            {
                "workload": workload,
                "size": size,
                "samples": len(observations),
                "minimumNanoseconds": min(elapsed),
                "medianNanoseconds": int(statistics.median(elapsed)),
                "maximumNanoseconds": max(elapsed),
                "stableOutputSha256": hashes[0] if len(hashes) == 1 else None,
            }
        )
    return output


def generate() -> dict[str, Any]:
    source = load("assessment-source.json")
    scope = load("scope.json")
    authority = load("source-authority.json")
    sage = load("sage-10.9.json")
    sagejs = load("sagejs-baseline.json")
    review = load("review-receipt.json")
    packages = copy.deepcopy(source["workPackages"])
    package_ids = {package["id"] for package in packages}
    selected = set(scope["selectedMethodNames"])
    package_operations = [
        operation for package in packages for operation in package["operations"]
    ]

    for package in packages:
        package["benchmarkLadder"] = source["packagePolicy"]["benchmarkLadder"]
        package["resourceEnvelope"] = source["packagePolicy"][
            "resourceEnvelopePerLargestCase"
        ]
        package["platformPolicy"] = source["packagePolicy"]["platformPolicy"]
        package["verificationPlan"] = {
            "independentOracle": "Pinned Sage 10.9 normalized fixtures are offline inputs and are never a Sage.js runtime dependency.",
            "invariants": package["deliverables"],
            "outputEquivalence": [
                "parents, shapes, entries, degrees, shifts, booleans, and public errors normalize equally",
                "transformations, annihilation, determinant, remainder, and normal-form certificates verify independently",
                "dynamic fallback and any source-transparent native route return equal normalized outputs",
            ],
        }
        package["acceptanceReceipt"] = {
            "id": f"receipt:{package['id']}",
            "operations": package["operations"],
            "requiredEvidence": [
                "sage-10.9-differential",
                "certificate-validation",
                "benchmark-resource-ladder",
                "linux-x64",
                "linux-arm64",
                "native-windows-x64",
                "macos-arm64",
                "forced-dynamic-fallback",
                "forbidden-provider-audit",
            ],
        }

    sage_runs = sage["runs"]
    sagejs_runs = sagejs["runs"]
    operation_hashes = {
        operation: sorted(
            {
                case["resultSha256"]
                for run in sage_runs
                for case in run["cases"]
                if case["operation"] == operation
            }
        )
        for operation in selected
    }
    benchmark = benchmark_summary(sage_runs)
    low_path = critical_path(packages, "low")
    high_path = critical_path(packages, "high")
    total = {
        bound: sum(package["estimateImplementerDays"][bound] for package in packages)
        for bound in ("low", "high")
    }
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
            len(binding["occurrences"]) for binding in scope["operationBindings"]
        ),
        "pilotSelectedOperationCount": 0,
        "source": authority["source"],
        "selectedDefinitionCount": len(authority["selectedDefinitions"]),
        "allClassMethodCount": authority["allClassMethodCount"],
        "selectedSourceDependencies": {
            name: row["lexicalClassMethodReferences"]
            for name, row in authority["selectedDefinitions"].items()
        },
        "wholeCasLexicalMentions": authority["staticWholeCasMentions"],
        "sageOracle": {
            "freshProcessRuns": len(sage_runs),
            "casesPerRun": [len(run["cases"]) for run in sage_runs],
            "stableOperationResultSha256": {
                operation: hashes[0] if len(hashes) == 1 else None
                for operation, hashes in sorted(operation_hashes.items())
            },
            "peakRssKilobytes": max(run["maxRssKilobytes"] for run in sage_runs),
            "providerCalls": sorted(
                {
                    provider
                    for run in sage_runs
                    for case in run["cases"]
                    for provider in case["providerCalls"]
                }
            ),
            "providerImportDeltas": sorted(
                {
                    module
                    for run in sage_runs
                    for case in run["cases"]
                    for module in case["providerModulesImported"]
                }
            ),
            "profilingQualifier": "Python profiling does not expose internal frames of the Cython implementation; direct case dispatch, exact source boundaries, frozen provider clues, imports, and visible calls are combined.",
            "benchmark": benchmark,
        },
        "sagejsBaseline": {
            "freshProcessRuns": len(sagejs_runs),
            "stableResultSha256": sorted({run["resultSha256"] for run in sagejs_runs}),
            "medianProcessElapsedNanoseconds": int(
                statistics.median(run["elapsedNanoseconds"] for run in sagejs_runs)
            ),
            "peakChildRssKilobytes": max(
                run["maxChildRssKilobytes"] for run in sagejs_runs
            ),
            "moduleImportStatus": sagejs_runs[0]["result"]["moduleImport"]["status"],
            "constructionStatus": sagejs_runs[0]["result"]["construction"]["status"],
            "constructionAttempts": sagejs_runs[0]["result"]["constructionAttempts"],
            "methodStatuses": sagejs_runs[0]["result"]["methods"],
        },
        "measurementQualifier": "Sage 10.9 timings and the Sage.js baseline were captured on the same compute-vm but exercise different work because Sage.js cannot construct a polynomial matrix; no cross-runtime speed ratio is inferred.",
    }
    result["effort"] = {
        "derivedTotalImplementerDays": total,
        "forecastCriticalPathImplementerDays": {
            "low": low_path[0],
            "high": high_path[0],
        },
        "criticalPathPackageIds": {"low": low_path[1], "high": high_path[1]},
        "estimationQualifier": "Implementer-days are package-planning bounds, not elapsed-time promises; independent review and platform queue time are excluded.",
    }
    result["gates"] = {
        "exactClusterBound": scope["clusterId"] == "clu-000777",
        "allOperationsAndOccurrencesBound": len(selected) == 15
        and result["measuredFacts"]["occurrenceCount"] == 15
        and all(scope["gates"].values()),
        "pilotNeighborNotMisreported": not scope["workflowScopeFinding"][
            "selectedSurfaceExercised"
        ]
        and result["measuredFacts"]["pilotSelectedOperationCount"] == 0,
        "exactSageSourceBound": authority["source"]["sha256"]
        == "b52dd76b9557f2fb822dfa1fb86e648edf60aad4171d87ff1d4ab54efc5a5412"
        and set(authority["selectedDefinitions"]) == selected,
        "sageOracleCompleteAndStable": len(sage_runs) == 5
        and all(len(run["cases"]) == 15 for run in sage_runs)
        and all(len(hashes) == 1 for hashes in operation_hashes.values()),
        "sageOracleReceiptsExact": sage["probe"] == receipt("probe_case.py")
        and sage["sourceAuthority"] == receipt("source-authority.json"),
        "selectedProviderEvidenceFailClosed": not result["measuredFacts"]["sageOracle"][
            "providerCalls"
        ]
        and not result["measuredFacts"]["sageOracle"]["providerImportDeltas"]
        and not scope["staticHistoricalClues"],
        "wholeCasLexicalMentionsDisposed": len(authority["staticWholeCasMentions"]) == 6
        and {row["provider"] for row in authority["staticWholeCasMentions"]}
        == {"pari", "singular"},
        "benchmarkSizeLadderCaptured": [
            row["size"] for row in benchmark if row["workload"] == "structural-suite"
        ]
        == [1, 2, 4, 8, 16]
        and all(row["samples"] == 5 and row["stableOutputSha256"] for row in benchmark),
        "sagejsBaselineCompleteAndStable": len(sagejs_runs) == 5
        and len(result["measuredFacts"]["sagejsBaseline"]["stableResultSha256"]) == 1
        and sagejs["probe"] == receipt("probe_sagejs.py"),
        "representationBlockerReproduced": result["measuredFacts"]["sagejsBaseline"][
            "moduleImportStatus"
        ]
        == "missing"
        and result["measuredFacts"]["sagejsBaseline"]["constructionStatus"] == "failed"
        and all(
            row["status"] == "failed"
            for row in result["measuredFacts"]["sagejsBaseline"][
                "constructionAttempts"
            ].values()
        )
        and all(
            row["status"] == "unreachable-without-construction"
            for row in result["measuredFacts"]["sagejsBaseline"][
                "methodStatuses"
            ].values()
        ),
        "allOperationsAccountedExactlyOnce": set(package_operations) == selected
        and len(package_operations) == len(selected),
        "finitePackagesClosed": all(
            set(package["dependsOn"]).issubset(package_ids)
            and package["estimateImplementerDays"]["low"] > 0
            and package["estimateImplementerDays"]["high"]
            >= package["estimateImplementerDays"]["low"]
            and package["verificationPlan"]["invariants"]
            and package["platformPolicy"]["nativeWindowsX64"] == "required"
            and package["platformPolicy"]["dynamicFallback"].startswith("required")
            for package in packages
        ),
        "forbiddenWholeCasRejected": source["providerPolicy"]["runtimeDecision"]
        == "reject-forbidden-whole-cas-runtime-and-fallback",
        "compatibilityGapPreserved": source["compatibilityGap"]["status"]
        == "preserved-not-implemented",
        "independentlyReviewed": review["decision"] == "approved"
        and review["reviewedCommit"] == "85b22fa3e67c90c3214df6dadc4b9bdca4de8e14"
        and not review["blockers"],
    }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = generate()
    assessment = json.dumps(result, indent=2, sort_keys=True) + "\n"
    schema = (
        json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                **exact_schema(result),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    outputs = {
        HERE / "assessment.json": assessment,
        HERE / "assessment.schema.json": schema,
    }
    if args.check:
        for path, expected in outputs.items():
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                raise SystemExit(f"stale generated artifact: {path}")
        print("validated clu-000777 bounded-feasibility assessment")
        return 0
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

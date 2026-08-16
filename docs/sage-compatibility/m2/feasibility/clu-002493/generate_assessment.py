#!/usr/bin/env python3
"""Generate the receipt-bound ``clu-002493`` feasibility assessment."""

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
    return json.loads((HERE / name).read_text(encoding="utf-8"))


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
        schema: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
        }
        if value:
            schema["prefixItems"] = [exact_schema(item) for item in value]
        return schema
    return {"const": value}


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


def benchmark_summary(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    identities = []
    for row in runs[0]["benchmark"]:
        identity = {
            key: value
            for key, value in row.items()
            if key not in {"elapsedNanoseconds", "outputSha256"}
        }
        identities.append(identity)
    output = []
    for identity in identities:
        observations = [
            row
            for run in runs
            for row in run["benchmark"]
            if all(row.get(key) == value for key, value in identity.items())
        ]
        elapsed = [row["elapsedNanoseconds"] for row in observations]
        hashes = sorted({row["outputSha256"] for row in observations})
        output.append(
            {
                **identity,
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
    providers = load("provider-measurement.json")
    sagejs = load("sagejs-baseline.json")
    review = load("review-receipt.json")
    selected = set(scope["selectedPublicNames"])
    packages = copy.deepcopy(source["workPackages"])
    package_ids = {row["id"] for row in packages}
    package_operations = [name for row in packages for name in row["operations"]]
    for package in packages:
        package["benchmarkLadder"] = source["packagePolicy"]["benchmarkLadder"]
        package["resourceEnvelope"] = source["packagePolicy"][
            "resourceEnvelopePerLargestCase"
        ]
        package["platformPolicy"] = source["packagePolicy"]["platformPolicy"]
        package["verificationPlan"] = {
            "independentOracle": "Pinned normalized Sage fixtures are offline evidence, never a Sage.js runtime dependency.",
            "invariants": package["deliverables"],
            "outputEquivalence": [
                "types, parents, ordering, entries, booleans, warnings, existence values, and public errors normalize equally",
                "blocks, pairs, differences, holes, groups, orthogonality, spreads, and resolvability pass independent certificates",
                "the forced dynamic body and every optional accelerated route return equal normalized results",
            ],
        }
        package["acceptanceReceipt"] = {
            "id": "receipt:" + package["id"],
            "operations": package["operations"],
            "requiredEvidence": [
                "sage-10.9-differential",
                "independent-certificate",
                "provider-boundary",
                "benchmark-resource-ladder",
                "linux-x64",
                "linux-arm64",
                "native-windows-x64",
                "macos-arm64",
                "forced-dynamic-fallback",
            ],
        }

    sage_runs = sage["runs"]
    operation_hashes = {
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
    benchmark = benchmark_summary(sage_runs)
    provider_operations: dict[str, set[str]] = {}
    for row in providers["results"]:
        for provider, calls in row["providerCalls"].items():
            if calls:
                provider_operations.setdefault(provider, set()).add(row["publicName"])
    provider_totals_by_repetition = []
    for repetition in range(
        providers["measurementSemantics"]["repetitionsPerPublicName"]
    ):
        totals: Counter[str] = Counter()
        for row in providers["results"]:
            if row["repetition"] == repetition:
                totals.update(row["providerCalls"])
        provider_totals_by_repetition.append(dict(sorted(totals.items())))
    variable_count_operations = [
        row["publicName"]
        for row in providers["boundarySummary"]
        if any(
            bounds["minimum"] != bounds["maximum"]
            for bounds in row["providerCountRanges"].values()
        )
    ]
    sagejs_runs = sagejs["runs"]
    baseline = sagejs_runs[0]["result"]
    low_path = critical_path(packages, "low")
    high_path = critical_path(packages, "high")
    clue_dispositions = Counter(
        row["disposition"] for row in authority["staticClueDispositions"]
    )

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
        "pilotWorkflow": scope["workflowScopeFinding"],
        "staticClues": {
            "total": scope["clueSummary"]["total"],
            "byProvider": scope["clueSummary"]["byProvider"],
            "dispositions": dict(sorted(clue_dispositions.items())),
            "insideSelectedDefinitions": sum(
                bool(row["selectedDefinitions"])
                for row in authority["staticClueDispositions"]
            ),
        },
        "sageOracle": {
            "freshProcessRuns": len(sage_runs),
            "casesPerRun": [len(run["cases"]) for run in sage_runs],
            "stableResultSha256": {
                name: hashes[0] if len(hashes) == 1 else None
                for name, hashes in sorted(operation_hashes.items())
            },
            "peakRssKilobytes": max(run["maxRssKilobytes"] for run in sage_runs),
            "higmanSimsObservedResults": [
                case["result"]
                for run in sage_runs
                for case in run["cases"]
                if case["publicName"].endswith(".HigmanSimsDesign")
            ],
            "benchmark": benchmark,
        },
        "providers": {
            "evidenceKind": providers["evidenceKind"],
            "linuxArchitecture": providers["interposer"]["architecture"],
            "coveredSymbols": providers["interposer"]["symbolCount"],
            "coveredSymbolsByProvider": providers["interposer"]["symbolsByProvider"],
            "symbolFrameSha256": providers["interposer"]["symbolFrameSha256"],
            "totalsByRepetition": provider_totals_by_repetition,
            "selectedOperationsByProvider": {
                provider: sorted(names)
                for provider, names in sorted(provider_operations.items())
            },
            "perOperationCountRanges": {
                row["publicName"]: row["providerCountRanges"]
                for row in providers["boundarySummary"]
            },
            "variableCountOperations": variable_count_operations,
            "acceptanceSignal": providers["measurementSemantics"]["acceptanceSignal"],
            "countQualification": providers["measurementSemantics"]["diagnosticOnly"],
            "qualification": "Linux x86_64 ELF interposition measures selected Sage calls only; stable semantic hashes and provider/native-function presence are accepted, while exact allocator-sensitive counts are diagnostic ranges and are not a four-platform Sage.js provider receipt.",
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
            "moduleStatuses": baseline["modules"],
            "symbolStatuses": baseline["symbols"],
            "prerequisites": baseline["prerequisites"],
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
        "exactSourceBound": authority["sageGitCommit"]
        == "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
        and set(authority["selectedDefinitions"]) == selected
        and len(authority["files"]) == 12
        and all(authority["gates"].values()),
        "allCluesDisposedAsNeighbors": scope["clueSummary"]
        == {"total": 58, "byProvider": {"gap": 58}}
        and clue_dispositions == {"selected-module-neighbor": 58}
        and result["measuredFacts"]["staticClues"]["insideSelectedDefinitions"] == 0,
        "sageOracleCompleteAndStable": len(sage_runs) == 5
        and all(len(run["cases"]) == 29 for run in sage_runs)
        and all(len(hashes) == 1 for hashes in operation_hashes.values())
        and sage["probe"] == receipt("probe_case.py")
        and sage["sourceAuthority"] == receipt("source-authority.json"),
        "higmanSimsAuthorityFailsClosed": all(
            row
            == {
                "message": source["authorityQualification"]["exactObservedFailure"],
                "status": "error",
                "type": "RuntimeError",
            }
            for row in result["measuredFacts"]["sageOracle"][
                "higmanSimsObservedResults"
            ]
        ),
        "benchmarkLaddersStable": len(benchmark) == 8
        and all(row["samples"] == 5 and row["stableOutputSha256"] for row in benchmark),
        "providerTraceCompleteAndVariabilitySafe": providers["schemaVersion"] == 2
        and providers["measurementSemantics"]["repetitionsPerPublicName"] == 5
        and len(providers["results"]) == 145
        and all(
            len(
                {
                    row["publicName"]
                    for row in providers["results"]
                    if row["repetition"] == repetition
                }
            )
            == 29
            for repetition in range(5)
        )
        and len(providers["boundarySummary"]) == 29
        and all(
            row["providerPresenceStable"]
            and row["nativeFunctionPresenceStable"]
            and len(row["semanticResultSha256"]) == 1
            for row in providers["boundarySummary"]
        )
        and providers["inputs"]["probe"] == receipt("probe_case.py")
        and {provider: len(names) for provider, names in provider_operations.items()}
        == {"gap": 1, "gmp": 17, "ntl": 1, "pari": 4, "singular": 2},
        "sagejsBaselineStable": len(sagejs_runs) == 5
        and len(result["measuredFacts"]["sagejsBaseline"]["stableResultSha256"]) == 1
        and sagejs["probe"] == receipt("probe_sagejs.py"),
        "sagejsGapReproduced": len(baseline["modules"]) == 12
        and all(row["status"] == "missing" for row in baseline["modules"].values())
        and len(baseline["symbols"]) == 29
        and all(row["status"] == "missing" for row in baseline["symbols"].values())
        and all(
            row["status"] == "present" for row in baseline["prerequisites"].values()
        ),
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
        and review["reviewedCommit"] == "2c91fea9fa392047cac6393035ec0b6e7566c058"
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
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                raise SystemExit(f"stale generated artifact: {path}")
        print("validated clu-002493 bounded-feasibility assessment")
        return 0
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

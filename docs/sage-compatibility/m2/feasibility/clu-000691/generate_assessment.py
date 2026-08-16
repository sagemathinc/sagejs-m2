#!/usr/bin/env python3
"""Generate the receipt-bound randstate bounded-feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
CLUSTER_ID = "clu-000691"


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def receipt(name: str) -> dict[str, Any]:
    data = (HERE / name).read_bytes()
    return {
        "path": name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def exact_schema(value: Any, title: str) -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://sagejs.org/schemas/{CLUSTER_ID}-{title}.json",
        "title": title,
        "const": value,
    }


def critical_path(packages: list[dict[str, Any]], key: str) -> int:
    remaining = {package["id"]: package for package in packages}
    totals: dict[str, int] = {}
    while remaining:
        progressed = False
        for package_id, package in list(remaining.items()):
            if all(dependency in totals for dependency in package["dependsOn"]):
                totals[package_id] = package["effortPersonDays"][key] + max(
                    (totals[dependency] for dependency in package["dependsOn"]),
                    default=0,
                )
                del remaining[package_id]
                progressed = True
        if not progressed:
            raise RuntimeError("work-package graph has a cycle or missing dependency")
    return max(totals.values())


def generate() -> dict[str, Any]:
    scope = load("scope.json")
    oracle = load("sage-10.9.json")
    baseline = load("sagejs-baseline.json")
    source = load("assessment-source.json")
    operations = set(scope["reviewedCluster"]["operationIds"])
    occurrences = set(scope["reviewedCluster"]["occurrenceIds"])
    packages = source["workPackages"]
    package_operations = {
        operation_id for package in packages for operation_id in package["operationIds"]
    }
    if package_operations != operations:
        raise RuntimeError("work packages do not exactly cover selected operations")
    operation_occurrences = {
        operation["id"]: set(operation["occurrenceIds"])
        for operation in scope["operations"]
    }
    package_occurrences = {
        occurrence_id
        for package in packages
        for operation_id in package["operationIds"]
        for occurrence_id in operation_occurrences[operation_id]
    }
    if package_occurrences != occurrences:
        raise RuntimeError("work packages do not exactly cover selected occurrences")

    core_values = [run["core"] for run in oracle["runs"]]
    provider_values = [run["providers"] for run in oracle["runs"]]
    deterministic = all(value == core_values[0] for value in core_values[1:])
    providers_deterministic = all(
        value == provider_values[0] for value in provider_values[1:]
    )
    provider_status = {
        name: value.get("status", "available")
        for name, value in provider_values[0].items()
    }
    benchmarks: dict[str, dict[str, Any]] = {}
    for name in oracle["runs"][0]["benchmarks"]:
        samples = [
            elapsed
            for run in oracle["runs"]
            for elapsed in run["benchmarks"][name]["elapsedNanoseconds"]
        ]
        benchmarks[name] = {
            "samples": len(samples),
            "medianNanoseconds": statistics.median(samples),
            "minimumNanoseconds": min(samples),
            "maximumNanoseconds": max(samples),
        }

    total = {
        key: sum(package["effortPersonDays"][key] for package in packages)
        for key in ("low", "high")
    }
    critical = {key: critical_path(packages, key) for key in ("low", "high")}
    gates = {
        "exactScope25Operations": len(operations) == 25,
        "exactScope150Occurrences": len(occurrences) == 150,
        "allOccurrencesRunnable": scope["counts"]["runnableOccurrences"] == 150,
        "fiveFreshOracleProcesses": len(oracle["runs"]) == 5,
        "oracleBindsCurrentProbe": oracle["probe"] == receipt("probe_case.py"),
        "deterministicCoreSemantics": deterministic,
        "deterministicProviderSemantics": providers_deterministic,
        "allMeasuredProvidersAvailable": all(
            status == "available" for status in provider_status.values()
        ),
        "contextNormalExitIsolated": core_values[0]["contextIsolation"][
            "matchesReference"
        ],
        "contextExceptionalExitRestored": core_values[0]["contextIsolation"][
            "restoredAfterException"
        ],
        "currentSageJsModuleAbsent": not baseline["observations"][
            "sageMiscRandstateModulePresent"
        ],
        "currentPublicStreamConflicts": baseline["observations"][
            "currentPublicRandomStreamConflictsWithSage109"
        ],
        "workPackagesCoverEveryOperation": package_operations == operations,
        "workPackagesCoverEveryOccurrence": package_occurrences == occurrences,
        "boundedPlanAcyclic": critical["high"] > 0,
    }
    if not all(gates.values()):
        failed = [name for name, value in gates.items() if not value]
        raise RuntimeError(f"assessment gates failed: {failed}")

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "clusterId": CLUSTER_ID,
        "finalDisposition": "bounded-feasibility-candidate",
        "implementationDecision": {
            "implementedInThisLane": False,
            "reason": "The full selected state/provider surface crosses shared runtime and optional provider ownership; an evidence-only lane cannot safely change it atomically.",
        },
        "scope": {
            "operationIds": sorted(operations),
            "occurrenceIds": sorted(occurrences),
            "counts": scope["counts"],
        },
        "sage109Evidence": {
            "probeRuns": len(oracle["runs"]),
            "coreDeterministic": deterministic,
            "providersDeterministic": providers_deterministic,
            "providerStatus": provider_status,
            "core": core_values[0],
            "providers": provider_values[0],
            "benchmarks": benchmarks,
        },
        "sageJsGap": baseline["observations"],
        "decisionReasons": source["decisionReasons"],
        "forbiddenShortcuts": source["forbiddenShortcuts"],
        "providerContracts": source["providerContracts"],
        "workPackages": packages,
        "planning": {
            "totalPersonDays": total,
            "criticalPathPersonDays": critical,
        },
        "acceptance": source["acceptance"],
        "gates": gates,
        "receipts": [
            receipt("README.md"),
            receipt("scope.json"),
            receipt("scope.schema.json"),
            receipt("sage-10.9.json"),
            receipt("sagejs-baseline.json"),
            receipt("assessment-source.json"),
            receipt("generate_scope.py"),
            receipt("probe_case.py"),
            receipt("run_sage_probes.py"),
            receipt("collect_sagejs_baseline.py"),
            receipt("generate_assessment.py"),
            receipt("test_feasibility.py"),
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    value = generate()
    outputs = {
        "assessment.json": value,
        "sage-10.9.schema.json": exact_schema(
            load("sage-10.9.json"), "sage-10.9-oracle-v1"
        ),
        "sagejs-baseline.schema.json": exact_schema(
            load("sagejs-baseline.json"), "sagejs-baseline-v1"
        ),
        "assessment-source.schema.json": exact_schema(
            load("assessment-source.json"), "assessment-source-v1"
        ),
        "assessment.schema.json": exact_schema(value, "assessment-v1"),
    }
    for name, document in outputs.items():
        rendered = json.dumps(document, indent=2, sort_keys=True) + "\n"
        path = HERE / name
        if options.check:
            if path.read_text() != rendered:
                raise SystemExit(f"{name} is stale")
        else:
            path.write_text(rendered)


if __name__ == "__main__":
    main()

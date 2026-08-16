#!/usr/bin/env python3
"""Generate the receipt-bound Cremona feasibility assessment and closed schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {
        "path": name,
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def schema_for(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "required": list(value),
            "properties": {key: schema_for(item) for key, item in value.items()},
            "additionalProperties": False,
        }
    if isinstance(value, list):
        return {
            "type": "array",
            "prefixItems": [schema_for(item) for item in value],
            "items": False,
            "minItems": len(value),
            "maxItems": len(value),
        }
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    return {"type": "string"}


def critical_path(packages: list[dict[str, Any]], bound: str) -> tuple[int, list[str]]:
    by_id = {package["id"]: package for package in packages}
    visiting: set[str] = set()
    memo: dict[str, tuple[int, list[str]]] = {}

    def visit(package_id: str) -> tuple[int, list[str]]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise RuntimeError("cyclic work-package dependency")
        if package_id not in by_id:
            raise RuntimeError(f"unknown work-package dependency: {package_id}")
        visiting.add(package_id)
        predecessor = (0, [])
        for dependency in by_id[package_id]["dependsOn"]:
            candidate = visit(dependency)
            if candidate[0] > predecessor[0]:
                predecessor = candidate
        visiting.remove(package_id)
        result = (
            predecessor[0] + by_id[package_id]["estimatePersonDays"][bound],
            [*predecessor[1], package_id],
        )
        memo[package_id] = result
        return result

    return max((visit(package_id) for package_id in by_id), key=lambda item: item[0])


def build() -> dict[str, Any]:
    scope = load("scope.json")
    oracle = load("sage-10.9.json")
    data = load("data-source.json")
    baseline = load("sagejs-baseline.json")
    source = load("assessment-source.json")

    selected_operations = set(scope["selection"]["operationIds"])
    selected_occurrences = set(scope["selection"]["occurrenceIds"])
    package_ids = {package["id"] for package in source["workPackages"]}
    package_operations = {
        operation
        for package in source["workPackages"]
        for operation in package["operationIds"]
    }
    package_occurrences = {
        occurrence
        for package in source["workPackages"]
        for occurrence in package["occurrenceIds"]
    }
    implementation_occurrences = {
        occurrence
        for package in source["workPackages"]
        if package["kind"] == "implementation"
        for occurrence in package["occurrenceIds"]
    }
    dependencies_closed = all(
        set(package["dependsOn"]).issubset(package_ids)
        for package in source["workPackages"]
    )
    modes = {run["mode"] for run in oracle["runs"]}
    mini_runs = [run for run in oracle["runs"] if run["mode"] == "standard-mini-data"]
    full_runs = [run for run in oracle["runs"] if run["mode"] == "full-optional-data"]
    exact_fields = {
        "conductor": 1953,
        "cremona_label": "1953c1",
        "rank": 1,
        "torsion_order": 2,
    }
    semantic_consistent = all(
        run["selected"]["fields"] == exact_fields
        and run["selected"]["tupleEquivalent"]
        and run["selected"]["generatorEquivalent"]
        and run["selected"]["missing"]
        == {
            "type": "RuntimeError",
            "message": (
                "There is no elliptic curve with coefficients [0, 0, 0, 0, 0] "
                "in the database"
            ),
        }
        for run in oracle["runs"]
    )
    optional_consistent = all(
        run["optional"] is not None
        and run["optional"]["ainvs"] == [0, 0, 1, 0, -93459427]
        and run["optional"]["containsGens"] is True
        for run in full_runs
    )
    optional_label_consistent = all(
        run["labelLookup"]
        == {
            "label": "100467a2",
            "ainvs": [0, 0, 1, 0, -93459427],
            "exception": None,
        }
        for run in full_runs
    )
    mini_label_absence_consistent = all(
        run["labelLookup"]
        == {
            "label": "100467a2",
            "ainvs": None,
            "exception": {
                "type": "ValueError",
                "message": (
                    "There is no elliptic curve with label 100467a2 in the default "
                    "database; try installing the optional package "
                    "database_cremona_ellcurve which contains the complete Cremona "
                    "database"
                ),
            },
        }
        for run in mini_runs
    )
    provider_free = all(
        run["providerObservation"]["profiledCalls"] == {}
        and run["providerObservation"]["providerModulesImportedDuringSelection"] == []
        and run["providerObservation"]["providerModulesLoadedBeforeSelection"]
        == run["providerObservation"]["providerModulesLoadedAfterSelection"]
        for run in oracle["runs"]
    )
    data_consistent = all(
        run["database"]["sha256"]
        == data[
            "standardMiniData"
            if run["mode"] == "standard-mini-data"
            else "optionalFullData"
        ]["databaseSha256"]
        and run["database"]["curveRows"]
        == data[
            "standardMiniData"
            if run["mode"] == "standard-mini-data"
            else "optionalFullData"
        ]["curveRows"]
        for run in oracle["runs"]
    )
    low_path = critical_path(source["workPackages"], "low")
    high_path = critical_path(source["workPackages"], "high")
    total_low = sum(
        package["estimatePersonDays"]["low"] for package in source["workPackages"]
    )
    total_high = sum(
        package["estimatePersonDays"]["high"] for package in source["workPackages"]
    )

    gates = {
        "exactOperationSet": package_operations == selected_operations,
        "exactOccurrenceSet": package_occurrences == selected_occurrences,
        "implementationPackagesCoverExactOccurrenceSet": (
            implementation_occurrences == selected_occurrences
        ),
        "finiteAcyclicWorkPackageDag": dependencies_closed
        and len(package_ids) == len(source["workPackages"]),
        "fiveFreshRunsPerDataMode": len(mini_runs) == 5 and len(full_runs) == 5,
        "bothDataModesObserved": modes == {"standard-mini-data", "full-optional-data"},
        "selectedSemanticsConsistent": semantic_consistent,
        "optionalGeneratorSemanticsConsistent": optional_consistent,
        "optionalLabelConstructorSemanticsConsistent": optional_label_consistent,
        "miniLabelAbsenceSemanticsObserved": mini_label_absence_consistent,
        "databaseReceiptsConsistent": data_consistent,
        "selectedProviderBoundaryClean": provider_free,
        "allHistoricalCluesDispositioned": (
            len(scope["historicalClueDispositions"]) == 4
            and scope["clueConclusion"]["allUnobservedInCompletedWorkflow"]
            and scope["clueConclusion"]["exactSelectedCallsitesObserved"] == 0
        ),
        "sageJsGapDemonstrated": (
            baseline["observations"]["cremonaDatabaseClassPresent"]
            and not baseline["observations"]["selectedMethodPresent"]
            and not baseline["observations"]["sqliteResourcePresent"]
            and baseline["observations"]["labelConstructorUsesHardCodedTable"]
            and not baseline["observations"]["optionalLabel100467a2Bundled"]
            and not baseline["observations"][
                "focusedTestExercisesOptionalLabel100467a2"
            ]
        ),
        "planningTotalsDerived": (
            total_low
            == source["implementationDecision"]["estimatedTotalPersonDays"]["low"]
            and total_high
            == source["implementationDecision"]["estimatedTotalPersonDays"]["high"]
            and low_path[0]
            == source["implementationDecision"]["estimatedCriticalPathPersonDays"][
                "low"
            ]
            and high_path[0]
            == source["implementationDecision"]["estimatedCriticalPathPersonDays"][
                "high"
            ]
        ),
    }
    if not all(gates.values()):
        failed = [name for name, passed in gates.items() if not passed]
        raise RuntimeError("assessment gate failure: " + ", ".join(failed))

    return {
        "artifactKind": "sagejs-m2-cremona-bounded-feasibility-assessment",
        "schemaVersion": 1,
        "clusterId": "clu-000577",
        "finalDisposition": source["candidateDisposition"],
        "scope": {
            "operationIds": sorted(selected_operations),
            "occurrenceIds": scope["selection"]["occurrenceIds"],
            "operationCount": len(selected_operations),
            "occurrenceCount": len(selected_occurrences),
        },
        "evidenceSummary": {
            "sageVersion": sorted({run["sageVersion"] for run in oracle["runs"]}),
            "freshRuns": len(oracle["runs"]),
            "modes": sorted(modes),
            "miniDatabase": {
                "bytes": data["standardMiniData"]["databaseBytes"],
                "sha256": data["standardMiniData"]["databaseSha256"],
                "curveRows": data["standardMiniData"]["curveRows"],
                "classRows": data["standardMiniData"]["classRows"],
            },
            "fullDatabase": {
                "archiveBytes": data["optionalFullData"]["packageTarballBytes"],
                "archiveSha256": data["optionalFullData"]["packageTarballSha256"],
                "databaseBytes": data["optionalFullData"]["databaseBytes"],
                "databaseSha256": data["optionalFullData"]["databaseSha256"],
                "curveRows": data["optionalFullData"]["curveRows"],
                "classRows": data["optionalFullData"]["classRows"],
            },
            "selectedResult": exact_fields,
            "optionalSelectedResult": data["optionalFullData"][
                "selectedOptionalRecord"
            ],
            "providerCalls": 0,
            "providerModulesImported": [],
            "preloadedProviderModulesExplicitlyReported": True,
            "historicalPariClues": len(scope["historicalClueDispositions"]),
            "historicalCluesAtSelectedCallsite": 0,
            "pilotWorkflowExercisesSelectedOperation": scope["workflowScopeFinding"][
                "workflowExercisesSelectedOperation"
            ],
        },
        "implementationDecision": source["implementationDecision"],
        "architecture": source["architecture"],
        "workPackages": source["workPackages"],
        "derivedPlanning": {
            "totalPersonDays": {"low": total_low, "high": total_high},
            "criticalPathPersonDays": {
                "low": low_path[0],
                "high": high_path[0],
            },
            "criticalPathLow": low_path[1],
            "criticalPathHigh": high_path[1],
        },
        "benchmarkPlan": source["benchmarkPlan"],
        "platformPlan": source["platformPlan"],
        "implementationGates": [
            {
                "id": "data-license-and-regeneration",
                "status": "open",
                "closure": "Freeze notices, source instructions and byte-reproducible mini projection generation.",
            },
            {
                "id": "shared-resource-packaging",
                "status": "open",
                "closure": "Integrate checkout/npm/SEA resource accounting without colliding with graph and Conway resources.",
            },
            {
                "id": "portable-mini-fallback",
                "status": "open",
                "closure": "Differentially prove a browser/file-capability-off mini lookup over all 64,687 rows.",
            },
            {
                "id": "four-platform-receipts",
                "status": "open",
                "closure": "Record Linux x64, Linux arm64, macOS arm64 and native Windows x64 acceptance.",
            },
        ],
        "gates": gates,
        "receipts": [
            receipt("scope.json"),
            receipt("scope.schema.json"),
            receipt("sage-10.9.json"),
            receipt("data-source.json"),
            receipt("sagejs-baseline.json"),
            receipt("assessment-source.json"),
            receipt("probe_case.py"),
            receipt("run_sage_probes.py"),
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    options = parser.parse_args()
    value = build()
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2-cremona-bounded-feasibility-v1.json",
        **schema_for(value),
    }
    evidence_schemas = {
        "sage-10.9.schema.json": (
            "https://sagejs.org/schemas/m2-cremona-sage-10.9-oracle-v1.json",
            load("sage-10.9.json"),
        ),
        "data-source.schema.json": (
            "https://sagejs.org/schemas/m2-cremona-data-source-v1.json",
            load("data-source.json"),
        ),
        "sagejs-baseline.schema.json": (
            "https://sagejs.org/schemas/m2-cremona-baseline-v1.json",
            load("sagejs-baseline.json"),
        ),
        "assessment-source.schema.json": (
            "https://sagejs.org/schemas/m2-cremona-assessment-source-v1.json",
            load("assessment-source.json"),
        ),
    }
    outputs = {"assessment.json": value, "assessment.schema.json": schema}
    for name, (schema_id, document) in evidence_schemas.items():
        outputs[name] = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": schema_id,
            **schema_for(document),
        }
    for name, document in outputs.items():
        rendered = json.dumps(document, indent=2, sort_keys=True) + "\n"
        path = HERE / name
        if options.check:
            if not path.exists() or path.read_text() != rendered:
                raise SystemExit(f"stale generated artifact: {name}")
        else:
            path.write_text(rendered)


if __name__ == "__main__":
    main()

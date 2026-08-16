#!/usr/bin/env python3
"""Generate the closed bounded-feasibility assessment for ``clu-003390``."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}


def package_forecast(packages: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise RuntimeError("duplicate work-package id")
    for row in packages:
        missing = set(row["dependsOn"]) - set(by_id)
        if missing:
            raise RuntimeError(f"{row['id']} has missing dependencies: {missing}")

    visiting: set[str] = set()
    memo: dict[str, tuple[float, float]] = {}

    def critical(package_id: str) -> tuple[float, float]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise RuntimeError("work-package dependency cycle")
        visiting.add(package_id)
        row = by_id[package_id]
        paths = [critical(dependency) for dependency in row["dependsOn"]]
        preceding = (
            max((value[0] for value in paths), default=0),
            max((value[1] for value in paths), default=0),
        )
        low, high = row["effortBandPersonDays"]
        result = (preceding[0] + low, preceding[1] + high)
        visiting.remove(package_id)
        memo[package_id] = result
        return result

    paths = [critical(package_id) for package_id in by_id]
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


def is_ancestor(commit: str) -> bool:
    return (
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
            cwd=REPO,
            check=False,
        ).returncode
        == 0
    )


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = load("assessment.source.json")
    scope = load("scope.json")
    provider = load("provider-evidence.json")
    oracle = load("sage-10.9-oracle.json")
    sagejs = load("sagejs-measurement.json")
    review = load("review-receipt.json")

    packages = source["workPackages"]
    forecast = package_forecast(packages)
    operation_ids = {
        operation_id for row in packages for operation_id in row["operationIds"]
    }
    occurrence_ids = {
        occurrence_id for row in packages for occurrence_id in row["occurrenceIds"]
    }
    expected_occurrences = {row["id"] for row in scope["source"]["statements"]}
    case_by_id = {row["caseId"]: row for row in oracle["results"]}
    selected = case_by_id["selected-workflow"]["result"]["observation"]
    benchmark = case_by_id["benchmark"]["result"]["observation"]
    source_analysis = case_by_id["source-analysis"]["result"]["observation"]
    sagejs_by_id = {row["id"]: row for row in sagejs["probes"]}
    review_approved = (
        review["currentDecision"] == "approve"
        and review["reviewedCommit"] is not None
        and review["reviewer"] is not None
    )

    assessment = {
        **source,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "evidenceAuthority": {
            "clusterScope": "frozen reviewed M1 operation/occurrence authority and exact generated M2 workflow",
            "sageSemantics": "pinned Sage 10.9 commit 686dc1a8d420c2e0aabadd4f602d9a0aa4690c50 with fresh-process semantic and benchmark probes",
            "runtimeTrace": "pinned Linux x86-64 exact selected workflow with ELF provider-symbol interposition and Python boundary profiling",
            "sageJsGap": f"fresh isolated Sage.js kernels and source scan at {sagejs['target']['sagejsCommit']}",
            "limitations": [
                "Provider counts are Linux ELF boundary counts; they establish the Sage oracle route, not a portable Sage.js implementation.",
                "Historical static clues have module-level dynamic evidence, so focused source-control-flow dispositions are recorded separately for all 39 rows.",
                "The Sage benchmark is telemetry only; no comparative Sage.js performance claim exists without an implementation.",
                "Only Linux x64 feasibility evidence exists; all four implementation-platform receipts remain pending.",
            ],
        },
        "scopeReceipt": {
            "operationId": scope["operation"]["id"],
            "occurrenceIds": sorted(expected_occurrences),
            "statementLines": [row["line"] for row in scope["source"]["statements"]],
            "sourceSha256": scope["source"]["sourceSha256"],
            "workflowId": scope["workflow"]["id"],
            "historicalProviderClueIds": scope["historicalProviderClues"]["ids"],
        },
        "oracleReceipt": {
            "target": oracle["target"],
            "host": oracle["host"],
            "caseStatuses": {row["caseId"]: row["status"] for row in oracle["results"]},
            "selectedExpressionOutputs": selected["selectedExpressionOutputs"],
            "selectedCoefficientCount": sum(
                len(row) for row in selected["coefficientsZeroThroughSix"]
            ),
            "directImportCount": source_analysis["directImportCount"],
            "sourceBytes": source_analysis["moduleBytes"],
            "benchmarkMediansNanoseconds": {
                key: value["medianNanoseconds"]
                for key, value in benchmark["cases"].items()
            },
        },
        "measurementReceipt": {
            "workflow": provider["workflow"],
            "nativeProviderCalls": provider["nativeProviderCalls"],
            "staticClueDispositionCounts": {
                disposition: sum(
                    row["focusedDisposition"] == disposition
                    for row in provider["staticClueResolutions"]
                )
                for disposition in sorted(
                    {
                        row["focusedDisposition"]
                        for row in provider["staticClueResolutions"]
                    }
                )
            },
            "sageJs": {
                "target": sagejs["target"],
                "host": sagejs["host"],
                "probeStatuses": {
                    row["id"]: {
                        "status": row["status"],
                        "repr": row["repr"],
                        "errorClass": row["errorClass"],
                    }
                    for row in sagejs["probes"]
                },
                "sourceTerms": sagejs["sourceScan"]["terms"],
                "gates": sagejs["gates"],
            },
        },
        "staticClueResolutions": provider["staticClueResolutions"],
        "resourceObservations": {
            "oracleTraceHost": oracle["host"],
            "computeVm": {
                "cpuModel": "AMD EPYC 7B13",
                "logicalCpusObserved": 60,
                "ramBytesApproximate": 252_329_328_640,
                "homeCapacityBytesApproximate": 528_280_977_408,
                "homeAvailableBytesAtLaneStartApproximate": 490_700_800_000,
            },
            "sageOracleMaxRssKilobytes": max(
                row["result"]["maxRssKilobytes"] for row in oracle["results"]
            ),
            "pilotTraceMaxRssKilobytes": provider["workflow"]["maxRssKilobytesAfter"],
            "sageModuleBytes": source_analysis["moduleBytes"],
            "sageDirectImportCount": source_analysis["directImportCount"],
            "implementationBenchmarkRequired": False,
            "benchmarkReason": "No performance-motivated implementation exists; current measurements are forecast telemetry.",
            "largeBuildArtifactsCommitted": False,
        },
        "effort": {
            **source["effort"],
            "implementationForecast": forecast,
        },
        "evidenceReceipts": [
            receipt("scope.json"),
            receipt("provider-evidence.json"),
            receipt("sage-10.9-oracle.json"),
            receipt("sagejs-measurement.json"),
            receipt("assessment.source.json"),
            receipt("review-receipt.json"),
        ],
        "reviewReceipt": review,
        "gates": {
            "exactClusterScope": all(scope["gates"].values()),
            "pinnedOracleBound": all(oracle["gates"].values())
            and oracle["execution"]["probeSha256"]
            == sha256(HERE / "probe_sage_10_9.py"),
            "traceReceiptBound": provider["gates"]["exactWorkflowPassed"]
            and provider["gates"]["allSevenStatementsHashMatched"],
            "providerEvidenceQualified": provider["gates"]["providerCountsReconciled"]
            and provider["nativeProviderCalls"]["workflowByProvider"]
            == {"gap": 148832, "pari": 23, "singular": 1},
            "allStaticCluesResolved": provider["gates"]["allStaticCluesResolved"]
            and len(provider["staticClueResolutions"]) == 39,
            "sageJsGapFailsClosed": all(sagejs["gates"].values())
            and sagejs_by_id["exact-module-import"]["status"] == "exception"
            and sagejs_by_id["selected-workflow"]["status"] == "exception"
            and is_ancestor(sagejs["target"]["sagejsCommit"]),
            "finiteWorkPackageDag": forecast["dependencyIdsClosed"]
            and forecast["acyclic"],
            "selectedCoverageExact": operation_ids == {scope["operation"]["id"]}
            and occurrence_ids == expected_occurrences,
            "fourPlatformPlansPresent": set(
                source["implementationReceipts"]["platforms"]
            )
            == {"linux-x64", "linux-arm64", "windows-x64", "macos-arm64"}
            and all(row["platformPlan"] for row in packages),
            "sourceModeUnchanged": source["rejectedImplementation"]["sourceChangesMade"]
            is False,
            "reviewedDispositionCandidate": review_approved,
        },
        "generation": {
            "generator": "generate_assessment.py",
            "generatorSha256": sha256(HERE / "generate_assessment.py"),
            "sageJsEvidenceCommit": sagejs["target"]["sagejsCommit"],
        },
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schema/m2/clu-003390-assessment.schema.json",
        "$comment": "Exact closed schema generated from the deterministic assessment.",
        **exact_schema(assessment),
    }
    return assessment, schema


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2, sort_keys=True)
        + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True)
        + "\n",
    }
    if args.check:
        stale = [
            path.name
            for path, encoded in outputs.items()
            if not path.exists() or path.read_text(encoding="utf-8") != encoded
        ]
        if stale:
            raise SystemExit(f"generated assessment files are stale: {stale}")
    else:
        for path, encoded in outputs.items():
            path.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

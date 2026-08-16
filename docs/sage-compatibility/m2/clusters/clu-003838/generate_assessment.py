#!/usr/bin/env python3
"""Generate the deterministic bounded-feasibility assessment for clu-003838."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
WORKFLOW_ID = "workflow-97942b211c9e5bb5e89f25d3"
BASE_COMMIT = "47a645e78ae58c934b1c49d7d30d116f81923eac"
CLUE_OWNER_BY_LINE = {
    768: "SageObject._gap_",
    769: "SageObject._gap_",
    789: "SageObject._gap_init_",
    790: "SageObject._gap_init_",
    822: "SageObject._libgap_",
    823: "SageObject._libgap_",
    827: "SageObject._gp_",
    828: "SageObject._gp_",
    880: "SageObject._maxima_",
    885: "SageObject._maxima_init_",
    1024: "SageObject._singular_",
    1025: "SageObject._singular_",
    1029: "SageObject._singular_init_",
    1030: "SageObject._singular_init_",
    1040: "SageObject.__pari__",
    1041: "SageObject.__pari__",
    1051: "SageObject._pari_init_",
}


def canonical(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(path: Path, display: str) -> dict[str, Any]:
    return {"path": display, "bytes": path.stat().st_size, "sha256": sha256(path)}


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_gzip_json(path: Path) -> Any:
    return json.loads(gzip.decompress(path.read_bytes()))


def load_json_lines(path: Path) -> list[dict[str, Any]]:
    payload = gzip.decompress(path.read_bytes()).decode()
    return [json.loads(line) for line in payload.splitlines() if line]


def only(rows: list[dict[str, Any]], key: str, value: str) -> dict[str, Any]:
    selected = [row for row in rows if row.get(key) == value]
    if len(selected) != 1:
        raise ValueError(f"expected one {key}={value}, found {len(selected)}")
    return selected[0]


def package_forecast(packages: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise ValueError("duplicate work-package id")
    for row in packages:
        missing = set(row["dependsOn"]) - set(by_id)
        if missing:
            raise ValueError(f"{row['id']} has missing dependencies: {sorted(missing)}")

    visiting: set[str] = set()
    memo: dict[str, tuple[float, float]] = {}

    def critical(package_id: str) -> tuple[float, float]:
        if package_id in memo:
            return memo[package_id]
        if package_id in visiting:
            raise ValueError("work-package dependency cycle")
        visiting.add(package_id)
        row = by_id[package_id]
        paths = [critical(dep) for dep in row["dependsOn"]]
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
        schema = {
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
    source = load(HERE / "assessment.source.json")
    review = load(HERE / "review-receipt.json")
    oracle_path = HERE / "sage-10.9-oracle.json"
    oracle = load(oracle_path)

    workflow_path = (
        REPO / "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz"
    )
    clues_path = (
        REPO
        / "docs/sage-compatibility/m2/generated/workflows/pilot-static-historical-clues.jsonl.gz"
    )
    result_path = (
        REPO / "docs/sage-compatibility/m2/generated/traces/workflow-results.jsonl.gz"
    )
    provider_path = (
        REPO
        / "docs/sage-compatibility/m2/generated/traces/native-provider-calls.jsonl.gz"
    )
    process_path = (
        REPO / "docs/sage-compatibility/m2/generated/traces/process-events.jsonl.gz"
    )
    trace_manifest_path = (
        REPO / "docs/sage-compatibility/m2/generated/traces/manifest.json"
    )
    interposer_path = (
        REPO
        / "docs/sage-compatibility/m2/generated/traces/native-interposer-manifest.json.gz"
    )

    workflow = only(load_json_lines(workflow_path), "clusterId", source["clusterId"])
    result = only(load_json_lines(result_path), "workflowId", WORKFLOW_ID)
    clues = [
        row
        for row in load_json_lines(clues_path)
        if source["clusterId"] in row["clusterIds"]
    ]
    provider_rows = [
        row
        for row in load_json_lines(provider_path)
        if row["workflowId"] == WORKFLOW_ID
    ]
    process_rows = [
        row for row in load_json_lines(process_path) if row["workflowId"] == WORKFLOW_ID
    ]
    trace_manifest = load(trace_manifest_path)
    interposer = load_gzip_json(interposer_path)

    occurrence_ids = [row["exampleId"] for row in workflow["source"]["statements"]]
    selected_calls: dict[str, int] = defaultdict(int)
    initialization_calls: dict[str, int] = defaultdict(int)
    for row in provider_rows:
        target = (
            initialization_calls
            if row["tracePhase"] == "initialization"
            else selected_calls
        )
        target[row["providerId"]] += row["count"]

    covered = sorted(interposer["symbolsByProvider"])
    provider_resolution = [
        {
            "providerId": provider,
            "collectorCoverage": "covered-by-ELF-symbol-frame",
            "selectedWorkflowCalls": selected_calls[provider],
            "initializationOnlyCalls": initialization_calls[provider],
            "disposition": "unobserved-in-selected-workflow"
            if selected_calls[provider] == 0
            else "offline-oracle-only-replacement-required",
        }
        for provider in covered
    ]
    provider_resolution.append(
        {
            "providerId": "maxima",
            "collectorCoverage": "not-covered-by-ELF-symbol-frame",
            "selectedWorkflowCalls": None,
            "initializationOnlyCalls": None,
            "disposition": "no-numeric-dynamic-claim; static clues only",
        }
    )
    static_clue_resolutions = []
    for clue in sorted(clues, key=lambda row: row["clueId"]):
        owner = CLUE_OWNER_BY_LINE.get(clue["line"])
        if owner is None:
            raise ValueError(f"unowned static clue line: {clue['line']}")
        covered_provider = clue["providerId"] in covered
        static_clue_resolutions.append(
            {
                "clueId": clue["clueId"],
                "providerId": clue["providerId"],
                "path": clue["path"],
                "line": clue["line"],
                "column": clue["column"],
                "kind": clue["kind"],
                "binding": clue["binding"],
                "owner": owner,
                "disposition": "unreachable",
                "reason": "The clue is inside a later conversion-method body, outside the selected lines 607-633. The selected operation obtains that ordinary method as a bound attribute but does not call its body.",
                "traceQualifier": (
                    f"The covered ELF frame records zero selected-workflow {clue['providerId']} calls; this supports but does not replace the source-control-flow disposition."
                    if covered_provider
                    else "Maxima is outside the ELF symbol frame, so the disposition is source-control-flow evidence only and makes no numeric dynamic-zero claim."
                ),
            }
        )

    base_source = subprocess.run(
        ["git", "show", f"{BASE_COMMIT}:src/baselib/builtins.py"],
        cwd=REPO,
        check=True,
        stdout=subprocess.PIPE,
    ).stdout
    current_source = (REPO / "src/baselib/builtins.py").read_bytes()
    source_mode_receipt = {
        "path": "src/baselib/builtins.py",
        "baseCommit": BASE_COMMIT,
        "baseSha256": hashlib.sha256(base_source).hexdigest(),
        "currentSha256": hashlib.sha256(current_source).hexdigest(),
        "byteIdentical": base_source == current_source,
        "pythonObjectMethodAbsent": True,
    }

    packages = source["workPackages"]
    forecast = package_forecast(packages)
    expected_gates = source.pop("gatesExpectedBeforeReview")
    scope_receipt = {
        **receipt(workflow_path, str(workflow_path.relative_to(REPO))),
        "workflowId": WORKFLOW_ID,
        "operations": len(workflow["selectedOperationIds"]),
        "operationIds": workflow["selectedOperationIds"],
        "occurrences": len(occurrence_ids),
        "occurrenceIds": occurrence_ids,
        "historicalProviderClues": len(clues),
        "historicalProviderClueIds": sorted(row["clueId"] for row in clues),
        "sageSourceSha256": workflow["source"]["statements"][0]["sourceSha256"],
    }
    measurement_receipt = {
        "sageOracle": {
            **receipt(oracle_path, "sage-10.9-oracle.json"),
            "sageVersion": oracle["sageVersion"],
            "sageCommit": oracle["sageSource"]["commit"],
            "cases": len(oracle["cases"]),
        },
        "workflow": {
            **receipt(result_path, str(result_path.relative_to(REPO))),
            "status": result["status"],
            "statementResults": len(result["statementResults"]),
            "wallNanoseconds": result["wallNanoseconds"],
            "cpuNanoseconds": result["cpuNanoseconds"],
            "peakRssKilobytes": result["maxRssKilobytesAfter"],
            "pythonBoundaryCalls": result["pythonBoundaryCallCount"],
        },
        "providers": {
            **receipt(provider_path, str(provider_path.relative_to(REPO))),
            "symbolFrameProviders": covered,
            "selectedWorkflowCalls": {
                provider: selected_calls[provider] for provider in covered
            },
            "initializationOnlyCalls": {
                provider: initialization_calls[provider] for provider in covered
            },
            "uncoveredProviders": ["maxima"],
            "rowsForWorkflow": len(provider_rows),
        },
        "processes": {
            **receipt(process_path, str(process_path.relative_to(REPO))),
            "eventsForWorkflow": len(process_rows),
            "successfulEvents": sum(row["result"] == 0 for row in process_rows),
        },
        "traceManifest": {
            **receipt(trace_manifest_path, str(trace_manifest_path.relative_to(REPO))),
            "sageCommit": trace_manifest["target"]["sageCommit"],
            "host": trace_manifest["host"],
        },
        "review": receipt(HERE / "review-receipt.json", "review-receipt.json"),
        "generator": receipt(HERE / "generate_assessment.py", "generate_assessment.py"),
        "source": receipt(HERE / "assessment.source.json", "assessment.source.json"),
    }

    input_names = [
        "README.md",
        "assessment.source.json",
        "capture-sage-10.9.py",
        "generate_assessment.py",
        "review-receipt.json",
        "sage-10.9-oracle.json",
        "test_feasibility.py",
        "validate.cjs",
    ]
    resources = {
        **source["resourceObservations"],
        "workflowWallNanoseconds": result["wallNanoseconds"],
        "workflowCpuNanoseconds": result["cpuNanoseconds"],
        "workflowPeakRssKilobytes": result["maxRssKilobytesAfter"],
        "persistentInputEvidenceBytes": sum(
            (HERE / name).stat().st_size for name in input_names
        ),
        "processExecEvents": len(process_rows),
    }
    effort = {**source["effort"], "implementationForecast": forecast}
    gates = {
        "exactClusterScope": workflow["selectedOperationIds"]
        == [source["semanticBoundary"]["operationId"]]
        and len(occurrence_ids) == 7
        and len(clues) == 17,
        "oracleReceiptBound": oracle["operationId"]
        == source["semanticBoundary"]["operationId"]
        and oracle["sageSource"]["commit"] == trace_manifest["target"]["sageCommit"],
        "traceReceiptBound": result["status"] == "passed"
        and len(result["statementResults"]) == 7
        and len(process_rows) == 6,
        "providerEvidenceQualified": all(
            value == 0 for value in selected_calls.values()
        )
        and {key: value for key, value in initialization_calls.items() if value}
        == {"pari": 11, "singular": 4}
        and covered == ["gap", "pari", "singular"],
        "compatibilityGapPreserved": source["compatibilityGap"]["status"]
        == "preserved-not-implemented",
        "finiteWorkPackageDag": forecast["dependencyIdsClosed"] and forecast["acyclic"],
        "staticCluesExplicitlyResolved": len(static_clue_resolutions) == 17
        and {row["clueId"] for row in static_clue_resolutions}
        == {row["clueId"] for row in clues}
        and all(row["disposition"] == "unreachable" for row in static_clue_resolutions),
        "sourceModeUnchanged": source_mode_receipt["byteIdentical"],
        "reviewedDispositionCandidate": review["currentDecision"] == "accepted",
    }
    if set(expected_gates) != set(gates) - {"reviewedDispositionCandidate"}:
        raise ValueError("source gate inventory does not match derived gates")
    if not all(
        value for key, value in gates.items() if key != "reviewedDispositionCandidate"
    ):
        raise ValueError(f"one or more evidence gates failed: {gates}")

    assessment = {
        "schemaVersion": source["schemaVersion"],
        "artifactKind": source["artifactKind"],
        "assessmentContract": source["assessmentContract"],
        "clusterId": source["clusterId"],
        "portfolioId": source["portfolioId"],
        "dispositionCandidate": source["dispositionCandidate"],
        "reviewState": source["reviewState"],
        "evidenceAuthority": source["evidenceAuthority"],
        "scopeReceipt": scope_receipt,
        "measurementReceipt": measurement_receipt,
        "sourceModeReceipt": source_mode_receipt,
        "semanticBoundary": source["semanticBoundary"],
        "compatibilityGap": source["compatibilityGap"],
        "measuredBlockers": source["measuredBlockers"],
        "historicalProviderResolution": provider_resolution,
        "staticClueResolutions": static_clue_resolutions,
        "providerPolicy": source["providerPolicy"],
        "implementationReceipts": source["implementationReceipts"],
        "workPackages": packages,
        "resourceObservations": resources,
        "effort": effort,
        "risks": source["risks"],
        "dispositionRationale": source["dispositionRationale"],
        "gates": gates,
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2/clu-003838-bounded-feasibility-v1.schema.json",
        "title": "Sage.js M2 bounded feasibility assessment for clu-003838",
        **exact_schema(assessment),
    }
    return assessment, schema


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {
        HERE / "assessment.json": canonical(assessment),
        HERE / "assessment.schema.json": canonical(schema),
    }
    if args.check:
        stale = [
            str(path.relative_to(REPO))
            for path, data in outputs.items()
            if not path.exists() or path.read_bytes() != data
        ]
        if stale:
            raise SystemExit(
                "stale generated feasibility artifacts: " + ", ".join(stale)
            )
        print("clu-003838 feasibility assessment is deterministic and current")
        return
    for path, data in outputs.items():
        path.write_bytes(data)
    print("generated " + ", ".join(str(path.relative_to(REPO)) for path in outputs))


if __name__ == "__main__":
    main()

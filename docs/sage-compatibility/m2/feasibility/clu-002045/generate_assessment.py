#!/usr/bin/env python3
"""Generate the receipt-bound ``clu-002045`` feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}


def valid_commit(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 40
        and all(character in "0123456789abcdef" for character in value)
    )


def packages_are_closed(source: dict[str, Any], operation_ids: set[str]) -> bool:
    packages = source["workPackages"]
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        return False
    seen: set[str] = set()

    def visit(package_id: str, active: set[str]) -> bool:
        if package_id in active or package_id not in by_id:
            return False
        if package_id in seen:
            return True
        active.add(package_id)
        for dependency in by_id[package_id]["dependsOn"]:
            if not visit(dependency, active):
                return False
        active.remove(package_id)
        seen.add(package_id)
        return True

    if not all(visit(package_id, set()) for package_id in by_id):
        return False
    required = {
        "id",
        "title",
        "dependsOn",
        "deliverables",
        "oracle",
        "benchmark",
        "windowsPolicy",
        "effortImplementerDays",
        "resources",
    }
    if any(
        set(package) != required
        or not package["deliverables"]
        or not package["oracle"]
        or not package["benchmark"]
        or not package["windowsPolicy"]
        or package["effortImplementerDays"]["minimum"] <= 0
        or package["effortImplementerDays"]["maximum"]
        < package["effortImplementerDays"]["minimum"]
        for package in packages
    ):
        return False
    assignments = source["operationAssignments"]
    if {row["packageId"] for row in assignments} - set(by_id):
        return False
    assigned = [operation for row in assignments for operation in row["operationIds"]]
    return len(assigned) == len(set(assigned)) and set(assigned) == operation_ids


def derive_gates(
    source: dict[str, Any],
    scope: dict[str, Any],
    measurement: dict[str, Any],
    boundary: dict[str, Any],
    review: dict[str, Any],
    differential: dict[str, Any] | None = None,
) -> dict[str, bool]:
    if differential is None:
        differential = load("differential.json")
    sagejs_measurement = load("sagejs-measurement.json")
    operation_ids = {row["id"] for row in scope["operations"]}
    case_status = {row["caseId"]: row["status"] for row in measurement["results"]}
    expected_cases = {
        "factory-and-class",
        "field-properties",
        "construction-and-middle",
        "generator-and-element",
        "constants",
        "scientific-notation",
        "random-elements",
        "rectangular-semantics",
        "precision-enclosures",
    }
    assignment_days = source["effort"]["totalImplementerDays"]
    summed_minimum = sum(
        row["effortImplementerDays"]["minimum"] for row in source["workPackages"]
    )
    summed_maximum = sum(
        row["effortImplementerDays"]["maximum"] for row in source["workPackages"]
    )
    review_accepted = (
        review["currentDecision"] == "accepted"
        and review["scopeDecision"] == "approved"
        and review["semanticBoundaryDecision"] == "approved"
        and review["packageClosureDecision"] == "approved"
        and isinstance(review["reviewer"], str)
        and bool(review["reviewer"])
        and valid_commit(review["reviewedCommit"])
        and valid_commit(review["reviewedEvidenceCommit"])
    )
    return {
        "exactScopeBound": scope["counts"]
        == {
            "operations": 16,
            "occurrences": 16,
            "historicalProviderClues": 0,
            "focusedProviderClues": 0,
        }
        and all(scope["gates"].values()),
        "sageOracleComplete": measurement["summary"]["cases"] == 9
        and measurement["summary"]["passed"] == 9
        and set(case_status) == expected_cases
        and all(status == "passed" for status in case_status.values()),
        "everyOperationHasSemanticCase": set(source["semanticCaseCoverage"])
        == operation_ids
        and all(
            case_status.get(case_id) == "passed"
            for case_id in source["semanticCaseCoverage"].values()
        ),
        "representationBoundaryMeasured": boundary[
            "complexIntervalUndefinedArithmeticSymbols"
        ]["count"]
        == 54
        and boundary["complexIntervalUndefinedArithmeticSymbols"]["byPrefix"]
        == {"gmp": 1, "mpfi": 33, "mpfr": 20}
        and all(
            boundary["sageJsSourceFacts"][key]
            for key in (
                "realFieldClassPresent",
                "complexFieldClassPresent",
                "realIntervalFieldAbsent",
                "complexIntervalFieldAbsent",
                "nativeRealIsMpfrPoint",
                "nativeComplexIsMpcPoint",
                "pointConstructionUsesRoundToNearest",
                "adapterIncludesArb",
                "adapterIncludesAcb",
            )
        )
        and not boundary["conclusion"]["selectedParentSurfaceIsLeafImplementable"]
        and boundary["conclusion"]["ordinaryPythonWithinCurrentRuntimeIsSufficient"]
        and boundary["sageJsMpmathInterval"]["publicIvContext"]
        and boundary["sageJsMpmathInterval"]["directedEndpointArithmetic"]
        and boundary["sageJsMpmathInterval"]["rectangularComplexType"],
        "portableFallbackDifferential": differential["allOverlap"]
        and len(differential["rows"]) == 7,
        "providerFrameClosed": not source["providerPolicy"]["historicalClues"]
        and not source["providerPolicy"]["focusedClues"]
        and not source["providerPolicy"]["representativeWorkflowForbiddenProviderCalls"]
        and source["providerPolicy"]["semanticProbeProviderInstrumentation"]
        == "not collected; the nine semantic probes make no numeric zero-call claim"
        and not source["providerPolicy"]["forbiddenRuntimeEligible"],
        "workPackagesClosed": packages_are_closed(source, operation_ids)
        and assignment_days == {"minimum": summed_minimum, "maximum": summed_maximum},
        "resourceAndPlatformPlansComplete": all(
            row["resources"]["cpuCores"] > 0
            and row["resources"]["ramGiB"] > 0
            and row["resources"]["diskGiB"] > 0
            and row["resources"]["wallHours"] > 0
            and "Windows" in row["windowsPolicy"]
            for row in source["workPackages"]
        )
        and source["pilotResourceEnvelope"]["windowsCi"]["wallMinutes"] > 0
        and set(source["platformValidationPlans"])
        == {"linux-x64", "linux-arm64", "windows-x64", "macos-arm64"}
        and all(
            row["wallMinutes"] > 0 for row in source["platformValidationPlans"].values()
        ),
        "evidenceScriptsReceiptBound": measurement["inputs"]["runnerSha256"]
        == sha256(HERE / "run_measurements.py")
        and measurement["inputs"]["probeSha256"] == sha256(HERE / "probe_sage.py")
        and boundary["inputs"]["collectorSha256"]
        == sha256(HERE / "collect_boundary.py")
        and sagejs_measurement["inputs"]["probeSha256"]
        == sha256(HERE / "probe_sagejs.py")
        and valid_commit(sagejs_measurement["inputs"]["measuredCommit"])
        and sagejs_measurement["inputs"]["runtimeCommand"]
        == "bin/sagejs --python docs/sage-compatibility/m2/feasibility/clu-002045/probe_sagejs.py"
        and boundary["sageJsMpmathInterval"]["runtimeMeasurement"]["sha256"]
        == sha256(HERE / "sagejs-measurement.json")
        and differential["inputs"]["generatorSha256"]
        == sha256(HERE / "generate_differential.py")
        and differential["inputs"]["sageMeasurementSha256"]
        == sha256(HERE / "measurement.json")
        and differential["inputs"]["sageJsMeasurementSha256"]
        == sha256(HERE / "sagejs-measurement.json")
        and valid_commit(boundary["inputs"]["sageJsCommit"]),
        "reviewedDispositionCandidate": review_accepted,
    }


def build() -> dict[str, Any]:
    source = load("assessment-source.json")
    scope = load("scope.json")
    measurement = load("measurement.json")
    boundary = load("boundary.json")
    review = load("review-receipt.json")
    differential = load("differential.json")
    gates = derive_gates(source, scope, measurement, boundary, review, differential)
    result = {
        **source,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "reviewState": (
            "independently-reviewed-awaiting-integration"
            if gates["reviewedDispositionCandidate"]
            else (
                "independent-review-blocked"
                if review["currentDecision"] == "blocked"
                else "pending-independent-review"
            )
        ),
        "evidenceAuthority": {
            "sageSemantics": "pinned Sage 10.9 offline oracle on compute-vm",
            "scope": "frozen M1 reviewed cluster, canonical operations, and authoritative public-symbol occurrences",
            "representation": "installed Sage Cython source, ELF direct dependencies/undefined symbols, and current Sage.js source receipts",
            "providerClues": "exact selected-module static frame; zero historical and zero focused clues",
            "limitations": boundary["authority"]["limitations"],
        },
        "scopeReceipt": {**file_receipt("scope.json"), "counts": scope["counts"]},
        "measurementReceipt": {
            **file_receipt("measurement.json"),
            "cases": measurement["summary"]["cases"],
            "passed": measurement["summary"]["passed"],
            "totalWallNanoseconds": measurement["summary"]["totalWallNanoseconds"],
            "peakRssKilobytes": measurement["summary"]["peakRssKilobytes"],
        },
        "boundaryReceipt": {
            **file_receipt("boundary.json"),
            "measuredCommit": boundary["inputs"]["sageJsCommit"],
            "undefinedArithmeticSymbols": boundary[
                "complexIntervalUndefinedArithmeticSymbols"
            ]["count"],
        },
        "differentialReceipt": {
            **file_receipt("differential.json"),
            "rows": len(differential["rows"]),
            "allOverlap": differential["allOverlap"],
        },
        "reviewReceipt": {
            **file_receipt("review-receipt.json"),
            "decision": review["currentDecision"],
            "reviewer": review["reviewer"],
            "reviewedCommit": review["reviewedCommit"],
            "reviewedEvidenceCommit": review["reviewedEvidenceCommit"],
        },
        "gates": gates,
    }
    return result


def exact_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "required": list(value),
            "properties": {key: exact_schema(item) for key, item in value.items()},
            "additionalProperties": False,
        }
    if isinstance(value, list):
        schema = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
        }
        if value:
            schema["prefixItems"] = [exact_schema(item) for item in value]
        return schema
    if value is None:
        return {"type": "null"}
    return {"const": value}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment = build()
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2/clu-002045-assessment.schema.json",
        "title": "Exact clu-002045 bounded-feasibility assessment",
        **exact_schema(assessment),
    }
    outputs = {
        "assessment.json": json.dumps(assessment, indent=2) + "\n",
        "assessment.schema.json": json.dumps(schema, indent=2) + "\n",
    }
    if args.check:
        for name, expected in outputs.items():
            path = HERE / name
            if not path.is_file() or path.read_text(encoding="utf-8") != expected:
                raise SystemExit(f"stale generated artifact: {path}")
    else:
        for name, content in outputs.items():
            (HERE / name).write_text(content, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

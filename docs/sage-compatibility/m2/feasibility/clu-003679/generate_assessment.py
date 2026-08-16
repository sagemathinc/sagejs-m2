#!/usr/bin/env python3
"""Generate the bounded-feasibility assessment and exact structural schema."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
CLUSTER_ID = "clu-003679"


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(path: Path) -> dict[str, Any]:
    return {
        "path": path.relative_to(REPOSITORY).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


CASE_BY_OWNER = {
    "red_mfact": "primitive-arithmetic",
    "primitivize": "primitive-arithmetic",
    "evaluate": "primitive-arithmetic",
    "extend": "primitive-arithmetic",
    "_basic_lemma_vec": "primitive-arithmetic",
    "_basic_lemma": "primitive-arithmetic",
    "_reduced_ternary_form_eisenstein_with_matrix": "reduction",
    "_reduced_ternary_form_eisenstein_without_matrix": "reduction",
    "_find_zeros_mod_p_2": "provider-zero-two",
    "pseudorandom_primitive_zero_mod_p": "provider-pseudorandom",
    "_find_zeros_mod_p_odd": "provider-zero-expansion",
    "_find_zeros_mod_p": "provider-zero-wrapper",
    "_find_all_ternary_qf_by_level_disc": "form-enumeration",
    "_find_a_ternary_qf_by_level_disc": "form-enumeration",
    "_find_p_neighbor_from_vec": "p-neighbor",
}


REQUIRED_REVIEW_BINDINGS = {
    "docs/sage-compatibility/m2/feasibility/clu-003679/README.md",
    "docs/sage-compatibility/m2/feasibility/clu-003679/assessment-source.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/assessment.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/assessment.schema.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/generate_assessment.py",
    "docs/sage-compatibility/m2/feasibility/clu-003679/measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/provider-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/sagejs-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/scope.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/source-analysis.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/test_feasibility.py",
}
ALLOWED_POST_REVIEW_PATHS = {
    ".agents/tasks/m2-ternary-quadratic.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/assessment.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/assessment.schema.json",
    "docs/sage-compatibility/m2/feasibility/clu-003679/review-receipt.json",
}
REVIEW_SCOPE_PREFIX = "docs/sage-compatibility/m2/feasibility/clu-003679/"
REVIEW_TASK_PATH = ".agents/tasks/m2-ternary-quadratic.json"


def git_file(repo: Path, commit: str, path: str) -> bytes:
    return subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=repo)


def git_paths(repo: Path, *arguments: str) -> set[str]:
    output = subprocess.check_output(
        ["git", *arguments], cwd=repo, text=True, encoding="utf-8"
    )
    return {line for line in output.splitlines() if line}


def review_gate(review: dict[str, Any], repo: Path = REPOSITORY) -> bool:
    """Require an exact-tip, artifact-bound, multi-round independent approval."""
    try:
        if review.get("currentDecision") != "accepted":
            return False
        if review.get("reviewerRole") != "independent-non-owner":
            return False
        reviewer = review.get("reviewerTask")
        if not isinstance(reviewer, str) or not reviewer.startswith("/root/"):
            return False
        if reviewer == "/root/m2_ternary_quadratic":
            return False
        commit = review.get("reviewedEvidenceCommit")
        if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
            return False
        rounds = review.get("reviewRounds")
        if not isinstance(rounds, list) or len(rounds) < 2:
            return False
        if rounds[-1].get("decision") != "accepted" or rounds[-1].get("reviewedTip") != commit:
            return False
        if rounds[-1].get("findings") != []:
            return False
        validations = rounds[-1].get("validation")
        if not isinstance(validations, list) or len(validations) < 3:
            return False
        for round_receipt in rounds[:-1]:
            for finding in round_receipt.get("findings", []):
                if finding.get("status") not in {
                    "resolved-in-next-evidence-commit",
                    "withdrawn-by-reviewer",
                }:
                    return False
        bindings = review.get("evidenceBindings")
        if not isinstance(bindings, list):
            return False
        if {row.get("path") for row in bindings} != REQUIRED_REVIEW_BINDINGS:
            return False
        for binding in bindings:
            data = git_file(repo, commit, binding["path"])
            if len(data) != binding.get("bytes"):
                return False
            if hashlib.sha256(data).hexdigest() != binding.get("sha256"):
                return False
        if subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
            cwd=repo,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        ).returncode != 0:
            return False
        committed_changes = git_paths(repo, "diff", "--name-only", f"{commit}..HEAD")
        working_changes = git_paths(repo, "diff", "--name-only")
        staged_changes = git_paths(repo, "diff", "--cached", "--name-only")
        untracked = {
            line[3:]
            for line in git_paths(repo, "status", "--porcelain", "--untracked-files=all")
            if line.startswith("?? ")
        }
        lane_changes = {
            path
            for path in committed_changes | working_changes | staged_changes | untracked
            if path == REVIEW_TASK_PATH or path.startswith(REVIEW_SCOPE_PREFIX)
        }
        if not lane_changes.issubset(ALLOWED_POST_REVIEW_PATHS):
            return False
        return True
    except (KeyError, OSError, subprocess.CalledProcessError, TypeError):
        return False


def derive_effort(packages: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive additive totals and longest-path implementer bounds from the DAG."""
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise RuntimeError("duplicate package id")
    low_path: dict[str, int] = {}
    high_path: dict[str, int] = {}
    for package in packages:
        if any(dependency not in low_path for dependency in package["dependsOn"]):
            raise RuntimeError("packages are not in topological order")
        own_low, own_high = package["resourceEnvelope"]["implementerDays"]
        low_path[package["id"]] = own_low + max(
            (low_path[dependency] for dependency in package["dependsOn"]),
            default=0,
        )
        high_path[package["id"]] = own_high + max(
            (high_path[dependency] for dependency in package["dependsOn"]),
            default=0,
        )
    total_implementer = [
        sum(row["resourceEnvelope"]["implementerDays"][index] for row in packages)
        for index in (0, 1)
    ]
    total_integration = [
        sum(row["resourceEnvelope"]["integrationDays"][index] for row in packages)
        for index in (0, 1)
    ]
    total_compute = [
        sum(row["resourceEnvelope"]["computeHours"][index] for row in packages)
        for index in (0, 1)
    ]
    terminal_ids = {
        row["id"] for row in packages
    } - {
        dependency for row in packages for dependency in row["dependsOn"]
    }
    return {
        "forecastCriticalPathImplementerDays": [
            max(low_path[item] for item in terminal_ids),
            max(high_path[item] for item in terminal_ids),
        ],
        "forecastTotalImplementerDays": total_implementer,
        "forecastIntegrationDays": total_integration,
        "forecastComputeHours": total_compute,
        "derivation": "Additive totals are sums of package envelopes; critical bounds are the longest dependency-path sums to a terminal package, so parallel sibling packages are not added together.",
    }


def build() -> dict[str, Any]:
    source = load("assessment-source.json")
    scope = load("scope.json")
    measurement = load("measurement.json")
    providers = load("provider-measurement.json")
    source_analysis = load("source-analysis.json")
    sagejs = load("sagejs-measurement.json")
    review = load("review-receipt.json")
    review_accepted = review_gate(review, REPOSITORY)

    operations = {row["owner"].rsplit(".", 1)[-1]: row for row in scope["operations"]}
    if set(operations) != set(CASE_BY_OWNER):
        raise RuntimeError("provider operation frame is incomplete")
    provider_cases = {row["caseId"]: row for row in providers["results"]}
    if set(provider_cases) != set(CASE_BY_OWNER.values()):
        raise RuntimeError("provider case frame is incomplete")

    provider_resolutions = []
    for owner in sorted(operations):
        operation = operations[owner]
        case = provider_cases[CASE_BY_OWNER[owner]]
        mathematical_calls = sum(
            row["count"]
            for row in case["nativeFunctions"]
            if row["function"] == "Zn_issquare"
        )
        representation_calls = sum(
            row["count"]
            for row in case["nativeFunctions"]
            if row["function"] != "Zn_issquare"
        )
        provider_resolutions.append(
            {
                "operationId": operation["id"],
                "owner": operation["owner"],
                "probeCaseId": case["caseId"],
                "coveredProviderCalls": case["providerCalls"],
                "mathematicalPariCalls": mathematical_calls,
                "representationPariCalls": representation_calls,
                "nativeFunctions": case["nativeFunctions"],
                "nativeCallsites": case["nativeCallsites"],
                "disposition": (
                    "observed-offline-oracle-provider-replacement-required"
                    if case["providerCalls"]
                    else "covered-zero-in-completed-selected-semantic-group"
                ),
                "replacement": (
                    "ordinary-Python Euler criterion or existing Sage.js finite-field square test; CyPari clone/reference calls disappear with the PARI representation"
                    if case["providerCalls"]
                    else "ordinary-Python selected body; no covered whole-CAS role to replace"
                ),
                "certificate": (
                    "Euler criterion/residue witness plus Q(v)=0 and complete normalized p+1 projective-zero set"
                    if case["providerCalls"]
                    else "operation-specific independent certificate named by its work package"
                ),
            }
        )

    common_platform = source["platformPolicy"]
    packages = []
    assigned_operations: list[str] = []
    assigned_occurrences: list[str] = []
    for package_source in source["workPackageSources"]:
        owners = package_source["owners"]
        operation_ids = [operations[owner]["id"] for owner in owners]
        occurrence_ids = [
            occurrence["id"]
            for owner in owners
            for occurrence in operations[owner]["occurrences"]
        ]
        assigned_operations.extend(operation_ids)
        assigned_occurrences.extend(occurrence_ids)
        packages.append(
            {
                "id": package_source["id"],
                "title": package_source["title"],
                "dependsOn": package_source["dependsOn"],
                "owners": owners,
                "operationIds": operation_ids,
                "occurrenceIds": occurrence_ids,
                "deliverables": package_source["deliverables"],
                "oraclesAndCertificates": package_source["oraclesAndCertificates"],
                "benchmarkPlan": package_source["benchmarkPlan"],
                "platformPolicy": common_platform,
                "resourceEnvelope": package_source["resourceEnvelope"],
                "exitCriteria": package_source["exitCriteria"],
                "acceptanceReceipt": package_source["id"] + "-acceptance-v1",
            }
        )

    all_operation_ids = sorted(row["id"] for row in scope["operations"])
    all_occurrence_ids = sorted(
        occurrence["id"]
        for operation in scope["operations"]
        for occurrence in operation["occurrences"]
    )
    package_ids = {row["id"] for row in packages}
    graph_closed = all(
        dependency in package_ids
        for package in packages
        for dependency in package["dependsOn"]
    )
    order = {row["id"]: index for index, row in enumerate(packages)}
    graph_acyclic = graph_closed and all(
        order[dependency] < order[package["id"]]
        for package in packages
        for dependency in package["dependsOn"]
    )
    derived_effort = derive_effort(packages)
    for name in (
        "forecastCriticalPathImplementerDays",
        "forecastTotalImplementerDays",
        "forecastIntegrationDays",
        "forecastComputeHours",
    ):
        if source["effort"][name] != derived_effort[name]:
            raise RuntimeError(
                f"modeled effort does not match package derivation for {name}: "
                f"{source['effort'][name]} != {derived_effort[name]}"
            )

    semantic_results = {row["caseId"]: row for row in measurement["results"]}
    max_rss = max(
        row["observation"]["maxRssKilobytes"] for row in measurement["results"]
    )
    max_semantic_ns = max(
        row["observation"]["timing"]["caseNanoseconds"]
        for row in measurement["results"]
        if row["caseId"] != "benchmark"
    )
    benchmark = semantic_results["benchmark"]["observation"]["observations"]

    gates = {
        "exactClusterBound": scope["clusterId"] == CLUSTER_ID,
        "allOperationsAccounted": scope["counts"]["operations"] == 15,
        "allOccurrencesAccounted": scope["counts"]["occurrences"] == 111,
        "everyHistoricalClueResolved": scope["counts"]["historicalProviderClues"] == 0,
        "everyFocusedClueResolved": scope["counts"]["focusedProviderClues"] == 0,
        "everyOperationProviderResolved": len(provider_resolutions) == 15,
        "exactProviderOwnershipResolved": sum(
            row["mathematicalPariCalls"] for row in provider_resolutions
        )
        == 2,
        "semanticGroupsPassed": all(
            row["status"] == "passed" for row in measurement["results"]
        ),
        "allFrozenDoctestsPassed": measurement["doctest"]["status"] == "passed"
        and measurement["doctest"]["tests"] == 111,
        "sourceStructureBound": source_analysis["summary"]["operations"] == 15
        and source_analysis["target"]["sha256"]
        == scope["sourceFiles"][0]["sha256"],
        "sageJsGapMeasured": all(sagejs["gates"].values()),
        "selectedOperationsAssignedExactlyOnce": sorted(assigned_operations)
        == all_operation_ids,
        "selectedOccurrencesAssignedExactlyOnce": sorted(assigned_occurrences)
        == all_occurrence_ids,
        "packageGraphClosed": graph_closed,
        "packageGraphAcyclic": graph_acyclic,
        "finiteResourceEnvelopes": all(
            package["resourceEnvelope"]["peakRamGiB"] > 0
            and package["resourceEnvelope"]["scratchDiskGiB"] > 0
            and package["resourceEnvelope"]["persistentReceiptsMiB"] > 0
            for package in packages
        ),
        "effortTotalsDerivedFromPackages": all(
            source["effort"][name] == derived_effort[name]
            for name in (
                "forecastCriticalPathImplementerDays",
                "forecastTotalImplementerDays",
                "forecastIntegrationDays",
                "forecastComputeHours",
            )
        ),
        "platformFallbackComplete": all(
            package["platformPolicy"]["windowsX64"].startswith("required")
            and "ordinary CPython-parseable" in package["platformPolicy"]["fallback"]
            for package in packages
        ),
        "forbiddenWholeCasRejected": source["providerPolicy"]["runtimeDecision"]
        == "reject-all-forbidden-whole-cas-dependencies",
        "reviewedDispositionCandidate": review_accepted,
    }

    paths = [
        HERE / name
        for name in (
            "scope.json",
            "measurement.json",
            "provider-measurement.json",
            "source-analysis.json",
            "sagejs-measurement.json",
            "assessment-source.json",
            "review-receipt.json",
            "generate_scope.py",
            "probe_case.py",
            "run_measurements.py",
            "run_provider_probes.py",
            "collect_source_analysis.py",
            "measure_sagejs.cjs",
            "generate_assessment.py",
        )
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "clusterId": CLUSTER_ID,
        "portfolioId": source["portfolioId"],
        "dispositionCandidate": source["dispositionCandidate"],
        "reviewState": (
            "independently-reviewed-awaiting-integration"
            if review_accepted
            else source["reviewState"]
        ),
        "evidenceAuthority": source["evidenceAuthority"],
        "evidenceReceipts": [receipt(path) for path in paths],
        "scopeReceipt": {
            "operations": scope["counts"]["operations"],
            "occurrences": scope["counts"]["occurrences"],
            "historicalProviderClues": scope["counts"]["historicalProviderClues"],
            "focusedProviderClues": scope["counts"]["focusedProviderClues"],
            **receipt(HERE / "scope.json"),
        },
        "semanticMeasurement": {
            "groups": len(measurement["results"]),
            "passed": sum(row["status"] == "passed" for row in measurement["results"]),
            "doctestsPassed": measurement["doctest"]["tests"],
            "maximumSemanticCaseNanoseconds": max_semantic_ns,
            "maximumRssKilobytes": max_rss,
            "benchmarkLadders": benchmark,
            **receipt(HERE / "measurement.json"),
        },
        "sourceAnalysisReceipt": {
            "sourceBytes": source_analysis["target"]["bytes"],
            "sourceLines": source_analysis["target"]["lines"],
            "selectedNonblankLines": source_analysis["summary"]["selectedNonblankLines"],
            "cythonScalarDeclarations": source_analysis["summary"]["cythonScalarDeclarations"],
            "typedSignatures": source_analysis["summary"]["typedSignatures"],
            "cimports": source_analysis["summary"]["cimports"],
            "externalCDeclarations": source_analysis["summary"]["externalCDeclarations"],
            "pointerTokens": source_analysis["summary"]["pointerTokens"],
            "memoryviewTokens": source_analysis["summary"]["memoryviewTokens"],
            "portabilityConclusion": source_analysis["portabilityConclusion"],
            **receipt(HERE / "source-analysis.json"),
        },
        "sageJsGapReceipt": {
            "gates": sagejs["gates"],
            **receipt(HERE / "sagejs-measurement.json"),
        },
        "reviewReceipt": {
            "currentDecision": review["currentDecision"],
            "rounds": len(review["reviewRounds"]),
            "reviewerTask": review["reviewerTask"],
            "reviewerRole": review["reviewerRole"],
            "reviewedEvidenceCommit": review["reviewedEvidenceCommit"],
            "evidenceBindings": len(review["evidenceBindings"]),
            **receipt(HERE / "review-receipt.json"),
        },
        "semanticBoundary": source["semanticBoundary"],
        "compatibilityGap": source["compatibilityGap"],
        "measuredBlockers": source["measuredBlockers"],
        "staticProviderResolution": {
            "historicalClues": [],
            "focusedClues": [],
            "conclusion": scope["staticProviderClueResolution"]["conclusion"],
        },
        "dynamicProviderResolution": provider_resolutions,
        "providerPolicy": {
            **source["providerPolicy"],
            "collectorCoverage": providers["collectorCoverage"],
            "initializationCallsPerProcess": provider_cases[
                "primitive-arithmetic"
            ]["initializationProviderCalls"],
        },
        "workPackages": packages,
        "packageGraph": {
            "rootPackageIds": [
                package["id"] for package in packages if not package["dependsOn"]
            ],
            "terminalPackageIds": ["clu-003679-wp7-integration-platform"],
            "closed": graph_closed,
            "acyclic": graph_acyclic,
            "selectedOperationsAssignedExactlyOnce": sorted(assigned_operations)
            == all_operation_ids,
            "selectedOccurrencesAssignedExactlyOnce": sorted(assigned_occurrences)
            == all_occurrence_ids,
        },
        "benchmarkEnvelope": source["benchmarkEnvelope"],
        "resourceObservations": {
            "computeHost": {
                "hostname": measurement["host"]["hostname"],
                "architecture": measurement["host"]["machine"],
                "logicalCpus": measurement["host"]["logicalCpus"],
                "ramGiBProvided": 256,
                "persistentHomeGiBProvided": 400,
            },
            "measuredRuntime": {
                "maximumSemanticCaseNanoseconds": max_semantic_ns,
                "maximumRssKilobytes": max_rss,
                "completeDoctestReportedWallSeconds": measurement["doctest"][
                    "reportedWallSeconds"
                ],
                "providerProbeGroups": len(providers["results"]),
            },
            "measuredDiskBytes": {
                "sageInstalledPrefix": 5412056517,
                "pinnedSageSourceTree": 292127569,
                "remoteSageJsWorktree": 553383613,
                "retainedClusterArtifactsAtMeasurement": 51813,
                "persistentVolumeSize": 527295578112,
                "persistentVolumeAvailable": 495195635712,
            },
            "sufficiency": "The dedicated VM is ample for all Linux package ladders. Durable artifacts remain in GitHub because the VM has no backups; native Windows and other target receipts require their respective CI runners.",
        },
        "platformPolicy": source["platformPolicy"],
        "effort": {
            **source["effort"],
            **derived_effort,
        },
        "risks": source["risks"],
        "dispositionRationale": source["dispositionRationale"],
        "gates": gates,
    }


def schema_for(value: Any, key: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "required": sorted(value),
            "additionalProperties": False,
            "properties": {name: schema_for(item, name) for name, item in value.items()},
        }
    if isinstance(value, list):
        schema = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            schema["prefixItems"] = [schema_for(item, key) for item in value]
        return schema
    if isinstance(value, bool):
        return {"type": "boolean", "const": value}
    if isinstance(value, int):
        return {"type": "integer", "const": value}
    if isinstance(value, float):
        return {"type": "number", "const": value}
    if value is None:
        return {"type": "null", "const": None}
    return {"type": "string", "const": value}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment = build()
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "assessment.schema.json",
        "title": "clu-003679 bounded-feasibility assessment",
        **schema_for(assessment),
    }
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2) + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2) + "\n",
    }
    for path, rendered in outputs.items():
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != rendered:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

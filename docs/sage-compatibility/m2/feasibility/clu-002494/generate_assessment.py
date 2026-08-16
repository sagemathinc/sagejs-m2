#!/usr/bin/env python3
"""Generate the fail-closed bounded-feasibility assessment for ``clu-002494``."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
EVIDENCE = (
    "assessment-source.json",
    "scope.json",
    "source-authority.json",
    "prerequisite-audit.json",
    "sage-10.9-oracle.json",
    "provider-measurement.json",
    "sagejs-baseline.json",
)
REVIEWED_FILES = (
    "docs/sage-compatibility/m2/feasibility/clu-002494/assessment-source.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/assessment.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/assessment.schema.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/generate_assessment.py",
    "docs/sage-compatibility/m2/feasibility/clu-002494/prerequisite-audit.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/provider-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/sage-10.9-oracle.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/sagejs-baseline.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/scope.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/source-authority.json",
    "docs/sage-compatibility/m2/feasibility/clu-002494/test_feasibility.py",
)
EXPECTED_LIMITATIONS = (
    "one-direct-representative-per-selected-doctest-block-not-all-78-occurrences",
    "linux-x64-elf-provider-and-resource-evidence-only",
    "implementation-platform-receipts-pending",
)
EXPECTED_REVIEWER = "/root/m2_clu_002719"
EXPECTED_REVIEWER_ROLE = "independent-feasibility-reviewer"


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text())


def receipt(name: str) -> dict[str, Any]:
    data = (HERE / name).read_bytes()
    return {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def critical_path(packages: list[dict[str, Any]], bound: str) -> int:
    by_id = {row["id"]: row for row in packages}
    memo: dict[str, int] = {}
    visiting: set[str] = set()

    def visit(item: str) -> int:
        if item in memo:
            return memo[item]
        if item in visiting:
            raise RuntimeError("package dependency cycle")
        if item not in by_id:
            raise RuntimeError(f"unknown package dependency: {item}")
        visiting.add(item)
        row = by_id[item]
        prior = max((visit(parent) for parent in row["dependsOn"]), default=0)
        visiting.remove(item)
        memo[item] = prior + row["personDays"][bound]
        return memo[item]

    return max(visit(item) for item in by_id)


def oracle_result_digest(oracle: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(
            [[row["resultSha256"] for row in run["cases"]] for run in oracle["runs"]],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def git(*args: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(
        ["git", *args], cwd=HERE.parents[4], check=True, capture_output=True
    )
    return result.stdout if binary else result.stdout.decode().strip()


def review_is_current(review: dict[str, Any]) -> bool:
    if review.get("currentDecision") != "accepted":
        return False
    if review.get("reviewer") != EXPECTED_REVIEWER:
        return False
    if review.get("reviewerRole") != EXPECTED_REVIEWER_ROLE:
        return False
    if review.get("verdict") != "APPROVE":
        return False
    if review.get("clusterId") != "clu-002494" or review.get("disposition") != "bounded-feasibility":
        return False
    commit = review.get("reviewedCommit")
    if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        return False
    if review.get("acceptedLimitations") != list(EXPECTED_LIMITATIONS):
        return False
    findings = review.get("findings")
    if not isinstance(findings, list) or any(
        not isinstance(finding, dict)
        or finding.get("status") not in {"resolved", "accepted-limitation"}
        for finding in findings
    ):
        return False
    hashes = review.get("reviewedFileSha256")
    if not isinstance(hashes, dict) or set(hashes) != set(REVIEWED_FILES):
        return False
    try:
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
            cwd=HERE.parents[4],
            check=True,
            capture_output=True,
        )
        for path in REVIEWED_FILES:
            data = git("show", f"{commit}:{path}", binary=True)
            if hashes[path] != hashlib.sha256(data).hexdigest():
                return False
    except (KeyError, subprocess.CalledProcessError):
        return False
    return True


def generate() -> tuple[dict[str, Any], dict[str, Any]]:
    source = load("assessment-source.json")
    scope = load("scope.json")
    authority = load("source-authority.json")
    prerequisites = load("prerequisite-audit.json")
    oracle = load("sage-10.9-oracle.json")
    providers = load("provider-measurement.json")
    sagejs = load("sagejs-baseline.json")
    review = load("review-receipt.json")

    if not all(scope["gates"].values()) or len(scope["operationBindings"]) != 15:
        raise RuntimeError("frozen scope is incomplete")
    if sum(len(row["occurrences"]) for row in scope["operationBindings"]) != 78:
        raise RuntimeError("frozen occurrence authority is incomplete")
    if scope["clueSummary"] != {
        "total": 107,
        "byProvider": {"gap": 107},
        "byModule": {
            "sage.groups.perm_gps.permgroup": 53,
            "sage.groups.perm_gps.permgroup_element": 41,
            "sage.groups.perm_gps.permgroup_named": 13,
        },
    }:
        raise RuntimeError("historical clue authority drifted")
    if not all(authority["gates"].values()) or len(authority["directProviderDefinitions"]) != 4:
        raise RuntimeError("pinned source authority is incomplete")
    if prerequisites["summary"] != {
        "partial": 1,
        "missing": 9,
        "completeSelectedSurfaceImplementableInClaim": False,
    } or not all(prerequisites["gates"].values()):
        raise RuntimeError("prerequisite audit no longer forces bounded feasibility")
    if not all(oracle["gates"].values()) or len(oracle["runs"]) != 3:
        raise RuntimeError("Sage oracle is incomplete")
    if providers["status"] != "passed" or providers["traceToken"] != "perm-002494":
        raise RuntimeError("provider evidence is incomplete")
    if providers["traceToken"] not in providers["observedTraceTokens"] or providers["selectedProviderCalls"] != {"gap": 6523}:
        raise RuntimeError("provider token or selected calls drifted")
    if providers["oracleResultDigest"] != oracle_result_digest(oracle):
        raise RuntimeError("provider trace and checked oracle have different semantic results")
    if len(sagejs["runs"]) != 5 or len({row["resultSha256"] for row in sagejs["runs"]}) != 1:
        raise RuntimeError("Sage.js baseline is incomplete or unstable")
    baseline = sagejs["runs"][0]["result"]
    if not all(row["status"] == "missing" for row in baseline["moduleImports"].values()):
        raise RuntimeError("a selected canonical Sage.js module is unexpectedly present")
    if not all(row["status"] == "missing" for row in baseline["selectedOwners"].values()):
        raise RuntimeError("a selected Sage.js owner is unexpectedly present")

    names = {
        row["operation"]["id"]: row["operation"]["doctestName"]
        for row in scope["operationBindings"]
    }
    packages = []
    assigned: list[str] = []
    common_platform = {
        "linuxX64": "required",
        "linuxArm64": "required",
        "nativeWindowsX64": "required",
        "macosArm64": "required",
    }
    for row in source["packages"]:
        unknown = set(row["operationIds"]) - set(names)
        if unknown:
            raise RuntimeError(f"unknown package operation IDs: {sorted(unknown)}")
        assigned.extend(row["operationIds"])
        packages.append(
            {
                **row,
                "operations": [
                    {"operationId": item, "doctestName": names[item]}
                    for item in row["operationIds"]
                ],
                "providerPolicy": "Sage.js-owned portable algorithms/data or deterministic capability failure; no GAP/libgap runtime, fallback, distribution dependency, or probe.",
                "externalRuntimeDependencies": [],
                "externalProviderFallbacks": [],
                "externalDistributionDependencies": [],
                "platformPolicy": common_platform,
            }
        )
    package_ids = {row["id"] for row in packages}
    partition_closed = len(assigned) == len(set(assigned)) and set(assigned) == set(names)
    dependencies_closed = all(set(row["dependsOn"]) <= package_ids for row in packages)
    totals = {
        bound: sum(row["personDays"][bound] for row in packages)
        for bound in ("minimum", "maximum")
    }
    paths = {bound: critical_path(packages, bound) for bound in ("minimum", "maximum")}
    if totals != source["estimate"]["totalPersonDays"] or paths != source["estimate"]["criticalPathPersonDays"]:
        raise RuntimeError("estimate arithmetic drifted")

    independent_review = review_is_current(review)
    if review["currentDecision"] == "accepted" and not independent_review:
        raise RuntimeError("accepted review is not current and fail-closed")
    assessment = {
        **{key: value for key, value in source.items() if key != "packages"},
        "artifactKind": "sagejs-m2-bounded-feasibility",
        "scope": {
            "operations": len(names),
            "occurrences": sum(len(row["occurrences"]) for row in scope["operationBindings"]),
            "historicalGapClues": scope["clueSummary"]["total"],
            "operationIds": sorted(names),
        },
        "measuredFacts": {
            "pinnedSource": {
                "definitions": len(authority["definitions"]),
                "directProviderDefinitions": len(authority["directProviderDefinitions"]),
                "sourceCommit": authority["target"]["commit"],
            },
            "sageOracle": {
                "runs": len(oracle["runs"]),
                "directCases": sum(len(run["cases"]) for run in oracle["runs"]),
                "maximumCaseWallNanoseconds": max(row["wallNanoseconds"] for run in oracle["runs"] for row in run["cases"]),
                "maximumObservedRssKilobytes": max(row["maxRssKilobytesAfter"] for run in oracle["runs"] for row in run["cases"]),
                "resultDigest": oracle_result_digest(oracle),
            },
            "provider": {
                "selectedCalls": providers["selectedProviderCalls"],
                "initializationCalls": providers["initializationProviderCalls"],
                "selectedNativeFunctions": len(providers["selectedNativeFunctions"]),
                "traceToken": providers["traceToken"],
            },
            "sagejs": {
                "runs": len(sagejs["runs"]),
                "missingCanonicalModules": sum(row["status"] == "missing" for row in baseline["moduleImports"].values()),
                "missingSelectedOwners": sum(row["status"] == "missing" for row in baseline["selectedOwners"].values()),
                "lightweightPermutationCorePresent": baseline["globalConstructors"]["PermutationGroup"]["status"] == "present",
            },
        },
        "packages": packages,
        "review": review,
        "evidenceReceipts": {name: receipt(name) for name in EVIDENCE},
        "gates": {
            "exactScope": all(scope["gates"].values()),
            "allHistoricalCluesQualified": scope["clueSummary"]["total"] == 107,
            "pinnedSourceBound": all(authority["gates"].values()),
            "oracleCompleteStable": all(oracle["gates"].values()),
            "providerQualified": providers["oracleResultDigest"] == oracle_result_digest(oracle),
            "prerequisitesForceBoundedResult": not prerequisites["summary"]["completeSelectedSurfaceImplementableInClaim"],
            "sagejsGapMeasured": baseline["globalConstructors"]["PermutationGroup"]["status"] == "present" and all(row["status"] == "missing" for row in baseline["selectedOwners"].values()),
            "packagePartitionClosed": partition_closed,
            "packageDagClosedAcyclic": dependencies_closed and len(package_ids) == len(packages),
            "estimateArithmetic": totals == source["estimate"]["totalPersonDays"] and paths == source["estimate"]["criticalPathPersonDays"],
            "fourPlatformPlanPresent": set(source["platformPlan"]) == {"linux-x64", "linux-arm64", "windows-x64-native", "macos-arm64"},
            "noExternalRuntimePlan": all(
                not row["externalRuntimeDependencies"]
                and not row["externalProviderFallbacks"]
                and not row["externalDistributionDependencies"]
                for row in packages
            ),
            "resourcePlanBounded": source["resourcePlan"]["caseTimeoutSeconds"] == 120 and source["resourcePlan"]["memoryLimitMiB"] == 2048,
            "independentReviewAccepted": independent_review,
        },
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://sagejs.org/schemas/m2/clu-002494-assessment.schema.json",
        "title": "Exact clu-002494 bounded-feasibility assessment",
        "const": assessment,
    }
    return assessment, schema


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    assessment, schema = generate()
    outputs = {
        HERE / "assessment.json": json.dumps(assessment, indent=2, sort_keys=True) + "\n",
        HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True) + "\n",
    }
    if args.check:
        for path, text in outputs.items():
            if not path.exists() or path.read_text() != text:
                raise SystemExit(f"stale generated artifact: {path}")
        return 0
    for path, text in outputs.items():
        path.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

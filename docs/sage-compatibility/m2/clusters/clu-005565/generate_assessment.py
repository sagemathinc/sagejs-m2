#!/usr/bin/env python3
"""Generate the closed bounded-feasibility assessment for ``clu-005565``."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
EVIDENCE_FILES = (
    "scope.json",
    "sage-10.9-oracle.json",
    "benchmark-sage-10.9.json",
    "provider-measurement.json",
    "sagejs-measurement.json",
    "prerequisite-audit.json",
    "host-resources.json",
    "review-receipt.json",
)
REVIEWED_COMMIT = "54483a3f3b28c1995b3f06a666b6213eb2c8983e"
REVIEW_RECEIPT_SHA256 = (
    "087f993f95764d3e3ca691ab42433a2ecd13adbf7b7808372c2d570c73b259d0"
)
REVIEWED_EVIDENCE_BINDINGS = {
    "README.md": (
        5084,
        "8dff9225121f95bdc58056f919f45298ed8bc0162150be4ba15c5b768028c2c3",
    ),
    "assessment-source.json": (
        16534,
        "ccd61170d2d79d1be9481c0869c2bb527ad4d0b328e46a9d92c34d9160df3a19",
    ),
    "assessment-source.schema.json": (
        53937,
        "839570ca31b4d36789f46bbbc418321acf83ab41e51c3bddfd300d4894276a00",
    ),
    "assessment.json": (
        150271,
        "2bc30687ebc5de5f0922678d93668c98c61bcade061b9fab4b584e7d32443330",
    ),
    "assessment.schema.json": (
        778027,
        "4d130c21853f12dbd8893317ed3ccae2a534a66c8aa57744cf259c29c2bbb24a",
    ),
    "generate_assessment.py": (
        15450,
        "5050f29cba8736b0c3b9d792e12c61653a69af7cbae877baf5e82e1f0ed43f88",
    ),
    "scope.json": (
        56277,
        "b342f643f71c3539121557b76ec3afa4d7216b3cc3fe2a218b472436e3d098ec",
    ),
    "sage-10.9-oracle.json": (
        25458,
        "3d83d3158cdafab53a43d19d2c0dfe347e3e56c4f2067ef71a61b5dc11176949",
    ),
    "benchmark-sage-10.9.json": (
        4670,
        "908b7016b53b8c3c7ded40567b37506b969d552c28760d171adbca249bda9802",
    ),
    "provider-measurement.json": (
        43747,
        "8e549f04feec6b1cb331d510227da52fd67afe742c3b412e7b861445ee1b82cd",
    ),
    "sagejs-measurement.json": (
        6742,
        "1bc0e57da2ae5266e855d45b883bebcaf46109b08f066d4544ef7314d482ce62",
    ),
    "prerequisite-audit.json": (
        10852,
        "2aee00897d51f8285163f91193189a29123b6717439029f47f733f542c255593",
    ),
    "host-resources.json": (
        1208,
        "62d7336f85b3efb3a4dec547998f4b84428d457405e6a671b20fbf33747ed25c",
    ),
    "test_feasibility.py": (
        9905,
        "4917964042268f8c863d4c855e77278cd2de0f29602db814c043227dea02ffb7",
    ),
}


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {
        "path": path.relative_to(REPOSITORY).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def const_schema(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": sorted(value),
            "properties": {
                key: const_schema(item) for key, item in sorted(value.items())
            },
        }
    if isinstance(value, list):
        schema: dict[str, Any] = {
            "type": "array",
            "minItems": len(value),
            "maxItems": len(value),
            "items": False,
        }
        if value:
            schema["prefixItems"] = [const_schema(item) for item in value]
        return schema
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean", "const": value}
    if isinstance(value, int):
        return {"type": "integer", "const": value}
    if isinstance(value, float):
        return {"type": "number", "const": value}
    return {"type": "string", "const": value}


def closed_schema(value: dict[str, Any], title: str) -> dict[str, Any]:
    schema = const_schema(value)
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": title,
        **schema,
    }


def validate_source(source: dict[str, Any]) -> None:
    expected = {
        "schemaVersion",
        "artifactKind",
        "clusterId",
        "dispositionCandidate",
        "reviewState",
        "semanticBoundary",
        "compatibilityGap",
        "historicalProviderReplacement",
        "benchmarkContract",
        "platformContract",
        "effort",
        "workPackages",
        "risks",
    }
    if set(source) != expected:
        raise RuntimeError(f"assessment source key drift: {set(source) ^ expected}")
    if (
        source["clusterId"] != "clu-005565"
        or source["dispositionCandidate"] != "bounded-feasibility"
    ):
        raise RuntimeError("assessment source identity drift")
    if source["reviewState"] != "independently-reviewed-awaiting-integration":
        raise RuntimeError("assessment source is not independently reviewed")
    package_keys = {
        "id",
        "kind",
        "deliverable",
        "dependsOn",
        "operationIds",
        "occurrenceIds",
        "externalPrerequisites",
        "estimatedPersonDays",
        "benchmarkSizes",
        "independentInvariants",
        "exitCriteria",
        "resourceEnvelope",
    }
    for package in source["workPackages"]:
        if set(package) != package_keys:
            raise RuntimeError(f"work package key drift: {package['id']}")
        if (
            package["estimatedPersonDays"]["low"]
            > package["estimatedPersonDays"]["high"]
        ):
            raise RuntimeError(f"inverted effort interval: {package['id']}")
        if not package["benchmarkSizes"] or not package["independentInvariants"]:
            raise RuntimeError(f"unbounded package oracle: {package['id']}")


def validate_review(review: dict[str, Any]) -> None:
    if sha256(HERE / "review-receipt.json") != REVIEW_RECEIPT_SHA256:
        raise RuntimeError("independent review receipt byte drift")
    expected_keys = {
        "schemaVersion",
        "artifactKind",
        "clusterId",
        "currentDecision",
        "disposition",
        "reviewerTask",
        "reviewerRole",
        "reviewedBranch",
        "reviewedCommit",
        "reviewedEvidenceCommit",
        "findings",
        "acceptedLimitations",
        "evidenceBindings",
        "validation",
        "reviewRounds",
    }
    if set(review) != expected_keys:
        raise RuntimeError(f"review receipt key drift: {set(review) ^ expected_keys}")
    expected_identity = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-independent-review-receipt",
        "clusterId": "clu-005565",
        "currentDecision": "accepted",
        "disposition": "bounded-feasibility",
        "reviewerTask": "/root/m2_graded_resolution/review_graded_resolution",
        "reviewerRole": "independent-non-owner",
        "reviewedBranch": "agent/m2-graded-resolution",
        "reviewedCommit": REVIEWED_COMMIT,
        "reviewedEvidenceCommit": REVIEWED_COMMIT,
        "findings": [],
    }
    if any(review[key] != value for key, value in expected_identity.items()):
        raise RuntimeError("independent review identity or decision drift")
    prefix = "docs/sage-compatibility/m2/clusters/clu-005565/"
    actual_bindings = {
        row["path"].removeprefix(prefix): (row["bytes"], row["sha256"])
        for row in review["evidenceBindings"]
        if set(row) == {"path", "bytes", "sha256"} and row["path"].startswith(prefix)
    }
    if actual_bindings != REVIEWED_EVIDENCE_BINDINGS or len(actual_bindings) != len(
        review["evidenceBindings"]
    ):
        raise RuntimeError("reviewed evidence binding drift")
    expected_limitations = {
        "bounded-feasibility-not-implementation",
        "frozen-workflow-import-only",
        "linux-x64-provider-evidence",
        "maxima-unmeasured",
        "general-exactness-certificates-pending",
        "forecast-not-measured-time",
        "mutable-multigraded-key-error-frozen",
    }
    if {row.get("id") for row in review["acceptedLimitations"]} != expected_limitations:
        raise RuntimeError("accepted review limitation drift")
    if any(
        row.get("status") != "accepted-qualified-limitation"
        for row in review["acceptedLimitations"]
    ):
        raise RuntimeError("unaccepted review limitation")
    if review["reviewRounds"] != [
        {
            **review["reviewRounds"][0],
            "round": 1,
            "decision": "accepted",
            "reviewedTip": REVIEWED_COMMIT,
            "findings": [],
        }
    ]:
        raise RuntimeError("review round identity drift")


def forecast(packages: list[dict[str, Any]]) -> dict[str, Any]:
    by_id = {row["id"]: row for row in packages}
    if len(by_id) != len(packages):
        raise RuntimeError("duplicate work package id")
    for row in packages:
        if any(dependency not in by_id for dependency in row["dependsOn"]):
            raise RuntimeError(f"unknown dependency in {row['id']}")
    memo: dict[tuple[str, str], int] = {}
    visiting: set[str] = set()

    def longest(package_id: str, bound: str) -> int:
        key = (package_id, bound)
        if key in memo:
            return memo[key]
        if package_id in visiting:
            raise RuntimeError("work package graph has a cycle")
        visiting.add(package_id)
        row = by_id[package_id]
        preceding = max((longest(item, bound) for item in row["dependsOn"]), default=0)
        visiting.remove(package_id)
        memo[key] = preceding + row["estimatedPersonDays"][bound]
        return memo[key]

    return {
        "packageCount": len(packages),
        "totalPersonDays": {
            bound: sum(row["estimatedPersonDays"][bound] for row in packages)
            for bound in ("low", "high")
        },
        "criticalPathPersonDays": {
            bound: max(longest(row["id"], bound) for row in packages)
            for bound in ("low", "high")
        },
        "method": "exact sum and longest path over the finite declared package DAG",
    }


def clue_dispositions(
    scope: dict[str, Any], providers: dict[str, Any]
) -> list[dict[str, Any]]:
    results = providers["results"]
    rows = []
    for clue in scope["historicalProviderClues"]:
        line = clue["line"]
        observed = [row for row in results if line in row["observedStaticClueLines"]]
        if not observed:
            raise RuntimeError(f"static clue line {line} was not observed")
        rows.append(
            {
                "clueId": clue["clueId"],
                "providerId": clue["providerId"],
                "path": clue["path"],
                "line": line,
                "column": clue["column"],
                "kind": clue["kind"],
                "binding": clue["binding"],
                "dynamicDisposition": (
                    "observed-python-provider-boundary-import"
                    if clue["kind"] == "import"
                    else "observed-executed-singular-command-or-conversion"
                ),
                "observedCaseIds": [row["caseId"] for row in observed],
                "selectedSingularElfCallsByCase": {
                    row["caseId"]: row["selectedProviderCalls"].get("singular", 0)
                    for row in observed
                },
                "replacementWorkPackageId": "clu-005565-wp-module-syzygy-engine",
                "unresolved": False,
            }
        )
    return rows


def generate() -> dict[str, Any]:
    source = load("assessment-source.json")
    validate_source(source)
    scope = load("scope.json")
    oracle = load("sage-10.9-oracle.json")
    benchmark = load("benchmark-sage-10.9.json")
    providers = load("provider-measurement.json")
    sagejs = load("sagejs-measurement.json")
    prerequisites = load("prerequisite-audit.json")
    host = load("host-resources.json")
    review = load("review-receipt.json")
    validate_review(review)

    if not all(scope["gates"].values()):
        raise RuntimeError("scope gate is not closed")
    if not all(providers["collectorCoverage"]["coveredProviders"]):
        raise RuntimeError("provider collector frame missing")
    if not providers["allStaticClueLinesObserved"]:
        raise RuntimeError("provider clue line coverage incomplete")
    if not all(prerequisites["gates"].values()):
        raise RuntimeError("prerequisite audit gate is not closed")
    if not all(sagejs["gates"].values()):
        raise RuntimeError("Sage.js gap measurement gate is not closed")

    for case in oracle["cases"]:
        invariants = case["result"].get("independentInvariants")
        if invariants is not None and not all(invariants.values()):
            raise RuntimeError(f"oracle invariant failed: {case['caseId']}")
    for row in benchmark["case"]["result"]["rows"]:
        summary = row["resultSummary"]
        if (
            not summary["expectedKoszulShifts"]
            or not summary["consecutiveProductsZero"]
        ):
            raise RuntimeError("benchmark result equivalence failed")

    packages = source["workPackages"]
    operation_ids = [item for row in packages for item in row["operationIds"]]
    occurrence_ids = [item for row in packages for item in row["occurrenceIds"]]
    expected_operations = sorted(row["id"] for row in scope["operations"])
    expected_occurrences = sorted(row["id"] for row in scope["occurrences"])
    exact_operation_partition = sorted(operation_ids) == expected_operations and len(
        operation_ids
    ) == len(set(operation_ids))
    exact_occurrence_partition = sorted(occurrence_ids) == expected_occurrences and len(
        occurrence_ids
    ) == len(set(occurrence_ids))
    if not exact_operation_partition or not exact_occurrence_partition:
        raise RuntimeError(
            "work packages do not exactly partition operations and occurrences"
        )

    dispositions = clue_dispositions(scope, providers)
    evidence_receipts = {name: receipt(name) for name in EVIDENCE_FILES}
    evidence_receipts["assessmentSource"] = receipt("assessment-source.json")
    evidence_receipts["generator"] = receipt("generate_assessment.py")
    provider_seconds = sum(row["wallNanoseconds"] for row in providers["results"]) / 1e9
    oracle_seconds = oracle["execution"]["elapsedNanoseconds"] / 1e9
    benchmark_seconds = benchmark["case"]["wallNanoseconds"] / 1e9
    sagejs_seconds = sum(row["wallNanoseconds"] for row in sagejs["probes"]) / 1e9
    peak_sage_rss = max(
        [row["maxRssKilobytes"] for row in oracle["cases"]]
        + [benchmark["case"]["maxRssKilobytes"]]
    )
    work_packages = [
        {
            **row,
            "benchmarkContract": source["benchmarkContract"],
            "platformAndFallback": source["platformContract"],
        }
        for row in packages
    ]
    derived_forecast = forecast(packages)
    gates = {
        "exactAuthorityClosed": scope["counts"]
        == {
            "focusedProviderClues": 0,
            "historicalProviderClues": 13,
            "occurrences": 4,
            "operations": 4,
        },
        "everyOperationExactlyAssigned": exact_operation_partition,
        "everyOccurrenceExactlyAssigned": exact_occurrence_partition,
        "allStaticCluesDispositioned": len(dispositions) == 13
        and all(not row["unresolved"] for row in dispositions),
        "allFourProviderAlgorithmsMeasured": {
            row["caseId"]
            for row in providers["results"]
            if row["caseId"].startswith("twisted-")
        }
        == {
            "twisted-minimal",
            "twisted-shreyer",
            "twisted-standard",
            "twisted-heuristic",
        },
        "sageDifferentialsAndIndependentInvariantsPass": all(
            all(
                case["result"].get("independentInvariants", {"boundary": True}).values()
            )
            for case in oracle["cases"]
        ),
        "benchmarkEquivalencePasses": all(
            row["resultSummary"]["expectedKoszulShifts"]
            and row["resultSummary"]["consecutiveProductsZero"]
            for row in benchmark["case"]["result"]["rows"]
        ),
        "sageJsGapFailsClosed": sagejs["gates"]["selectedWorkflowFailsClosed"],
        "measuredPrerequisiteBlockerPresent": not prerequisites["decision"][
            "leafImplementationSound"
        ],
        "wholeCasRuntimeForbidden": source["historicalProviderReplacement"]["provider"]
        == "singular"
        and sagejs["gates"]["forbiddenWholeCasDependencyAbsent"],
        "finitePackageDag": derived_forecast["packageCount"] == 6,
        "fourPlatformFallbackPlanned": set(source["platformContract"])
        == {
            "linuxX64",
            "linuxArm64",
            "windowsX64Native",
            "macosArm64",
            "fallback",
            "unsupportedPaths",
        },
        "independentReviewAccepted": review["currentDecision"] == "accepted"
        and review["reviewedCommit"] == REVIEWED_COMMIT
        and review["reviewerRole"] == "independent-non-owner",
    }
    if not all(gates.values()):
        raise RuntimeError(f"assessment gate failed: {gates}")

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "clusterId": "clu-005565",
        "dispositionCandidate": source["dispositionCandidate"],
        "reviewState": source["reviewState"],
        "independentReview": review,
        "semanticBoundary": source["semanticBoundary"],
        "compatibilityGap": {
            **source["compatibilityGap"],
            "operationCount": scope["counts"]["operations"],
            "occurrenceCount": scope["counts"]["occurrences"],
            "preservedBy": evidence_receipts["scope.json"],
        },
        "authority": {
            "reviewedCluster": scope["reviewedCluster"],
            "selection": scope["selection"],
            "sourceAuthority": scope["sourceAuthority"],
            "operations": scope["operations"],
            "occurrences": scope["occurrences"],
        },
        "historicalProviderReplacement": {
            **source["historicalProviderReplacement"],
            "clueDispositions": dispositions,
            "collectorCoverage": providers["collectorCoverage"],
            "focusedResults": providers["results"],
        },
        "sageOracle": {
            "target": oracle["target"],
            "execution": oracle["execution"],
            "cases": oracle["cases"],
            "benchmark": benchmark["case"],
        },
        "sagejsGapEvidence": {
            "measurement": sagejs,
            "prerequisiteAudit": prerequisites,
        },
        "workPackages": work_packages,
        "effort": {
            **source["effort"],
            "implementationForecast": derived_forecast,
            "measuredComputeSeconds": {
                "sageOracle": oracle_seconds,
                "sageBenchmark": benchmark_seconds,
                "providerProbes": provider_seconds,
                "sagejsProbes": sagejs_seconds,
                "total": oracle_seconds
                + benchmark_seconds
                + provider_seconds
                + sagejs_seconds,
            },
            "integrationTimeStatus": "not-started; independently reviewed bounded-feasibility result",
        },
        "resourceObservations": {
            "peakPinnedSageProcessRssKilobytes": peak_sage_rss,
            "sageBenchmarkLargestMedianNanoseconds": benchmark["case"]["result"][
                "rows"
            ][-1]["medianNanoseconds"],
            "computeHost": host,
            "implementationBenchmarkRequired": True,
        },
        "risks": source["risks"],
        "evidenceReceipts": evidence_receipts,
        "gates": gates,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = load("assessment-source.json")
    source_schema = closed_schema(source, "Closed clu-005565 assessment source")
    assessment = generate()
    schema = closed_schema(
        assessment, "Closed clu-005565 bounded-feasibility assessment"
    )
    Draft202012Validator.check_schema(source_schema)
    Draft202012Validator(source_schema).validate(source)
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(assessment)
    outputs = {
        "assessment-source.schema.json": source_schema,
        "assessment.json": assessment,
        "assessment.schema.json": schema,
    }
    for name, payload in outputs.items():
        rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        path = HERE / name
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != rendered:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

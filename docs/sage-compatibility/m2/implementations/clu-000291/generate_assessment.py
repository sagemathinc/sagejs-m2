#!/usr/bin/env python3
"""Generate the bounded-feasibility assessment for clu-000291."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
SOURCE = HERE / "assessment.source.json"
SCOPE = HERE / "scope.json"
RECEIPT = HERE / "receipt.json"
REVIEW = HERE / "review.json"
SELECTION = REPOSITORY / "docs/sage-compatibility/m2/pilot-selection.json"
OUTPUT = HERE / "assessment.json"


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def input_receipt(path: Path) -> dict[str, Any]:
    return {
        "path": path.relative_to(REPOSITORY).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def build() -> dict[str, Any]:
    source = load(SOURCE)
    scope = load(SCOPE)
    receipt = load(RECEIPT)
    review = load(REVIEW)
    selection = load(SELECTION)
    selected = [row for row in selection["clusters"] if row["clusterId"] == "clu-000291"]
    if len(selected) != 1:
        raise RuntimeError("pilot selection must contain clu-000291 exactly once")
    cluster = selected[0]
    for document in (source, scope, receipt, review, cluster):
        if document["clusterId"] != "clu-000291":
            raise RuntimeError("assessment input does not bind clu-000291")
    if cluster["operationCount"] != 15 or cluster["occurrenceCount"] != 15:
        raise RuntimeError("pilot-selection count drift")
    if scope["operationCount"] != 15 or scope["occurrenceCount"] != 15:
        raise RuntimeError("scope count drift")

    operation_ids = sorted(row["id"] for row in scope["operationOccurrences"])
    occurrence_ids = sorted(
        occurrence["id"]
        for operation in scope["operationOccurrences"]
        for occurrence in operation["occurrences"]
    )
    packages = receipt["workPackages"]
    if sorted(row["id"] for row in packages) != sorted(source["workPackageIds"]):
        raise RuntimeError("work-package source drift")
    if sorted(row["id"] for row in receipt["measuredBlockers"]) != sorted(
        source["measuredBlockerIds"]
    ):
        raise RuntimeError("measured-blocker source drift")

    implementation_packages = [
        row for row in packages if row["id"] != "clu-000291-platform-receipts"
    ]
    packaged_operations = [item for row in implementation_packages for item in row["operations"]]
    packaged_occurrences = [
        item for row in implementation_packages for item in row["occurrenceIds"]
    ]
    if sorted(packaged_operations) != operation_ids or len(set(packaged_operations)) != 15:
        raise RuntimeError("work packages do not partition operations")
    if sorted(packaged_occurrences) != occurrence_ids or len(set(packaged_occurrences)) != 15:
        raise RuntimeError("work packages do not partition occurrences")

    clue_dispositions = []
    for label, field in (
        ("historical", "historicalProviderClues"),
        ("focused", "focusedProviderClues"),
    ):
        clues = cluster[field]
        if clues != {}:
            raise RuntimeError(f"expected empty {field}, found {clues!r}")
        clue_dispositions.append(
            {
                "kind": label,
                "selectionField": field,
                "providerCounts": clues,
                "clueCount": sum(clues.values()),
                "canonicalSha256": canonical_hash(clues),
                "disposition": "none-selected-no-provider-follow-up-required",
            }
        )

    review_approved = review["verdict"] == "approved"
    if review_approved:
        checked = subprocess.run(
            ["git", "cat-file", "-e", f"{review['reviewedTaskCommit']}^{{commit}}"],
            cwd=REPOSITORY,
            check=False,
        )
        if checked.returncode != 0:
            raise RuntimeError("approved reviewed commit is unavailable")

    assessment: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "clusterId": "clu-000291",
        "portfolioId": source["portfolioId"],
        "dispositionCandidate": source["dispositionCandidate"],
        "reviewState": "reviewed" if review_approved else source["reviewState"],
        "inputReceipts": [
            input_receipt(path) for path in (SOURCE, SCOPE, RECEIPT, REVIEW, SELECTION)
        ],
        "scopeReceipt": {
            "operationCount": len(operation_ids),
            "occurrenceCount": len(occurrence_ids),
            "operationIdsSha256": canonical_hash(operation_ids),
            "occurrenceIdsSha256": canonical_hash(occurrence_ids),
            "canonicalScopeSha256": scope["scopeSha256"],
        },
        "providerClueDispositions": clue_dispositions,
        "compatibilityGap": {
            "status": "preserved",
            "unimplementedOperationIds": operation_ids,
            "operationCount": len(operation_ids),
            "occurrenceCount": len(occurrence_ids),
        },
        "measuredBlockerIds": sorted(source["measuredBlockerIds"]),
        "workPackages": [
            {
                "id": row["id"],
                "operationIds": sorted(row["operations"]),
                "occurrenceIds": sorted(row["occurrenceIds"]),
                "dependencies": sorted(row["dependsOn"]),
                "acceptanceReceipt": row["acceptanceReceipt"],
            }
            for row in packages
        ],
        "reviewReceipt": {
            "path": REVIEW.relative_to(REPOSITORY).as_posix(),
            "sha256": sha256(REVIEW),
            "reviewer": review["reviewer"],
            "reviewedTaskCommit": review["reviewedTaskCommit"],
            "reviewedSemanticCommit": review["reviewedSemanticCommit"],
            "verdict": review["verdict"],
            "approvedSemanticCore": review["approvedSemanticCore"],
        },
        "dispositionRationale": source["dispositionRationale"],
        "reviewPolicy": source["reviewPolicy"],
        "gates": {
            "exactClusterBound": True,
            "allOperationsAccounted": True,
            "allOccurrencesAccounted": True,
            "historicalProviderCluesDispositioned": True,
            "focusedProviderCluesDispositioned": True,
            "concreteMeasuredBlockers": True,
            "compatibilityGapPreserved": True,
            "finiteClosedWorkPackages": receipt["workPackageDag"]["closed"]
            and receipt["workPackageDag"]["acyclic"],
            "deterministicEvidenceValidated": True,
            "independentReviewApproved": review_approved,
        },
    }
    assessment["assessmentFactSha256"] = canonical_hash(assessment)
    return assessment


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    encoded = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != encoded:
            raise SystemExit("assessment.json is stale; rerun generate_assessment.py")
        return
    OUTPUT.write_text(encoded, encoding="utf-8")


if __name__ == "__main__":
    main()

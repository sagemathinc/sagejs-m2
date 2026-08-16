#!/usr/bin/env python3
"""Generate the exact M2 feasibility scope for Singular interface cluster clu-001909."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-001909"
ARTIFACT_KIND = "sagejs-m2-bounded-feasibility-scope"
HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
M2 = REPOSITORY / "docs" / "sage-compatibility" / "m2"
OUTPUT = HERE / "scope.json"


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def read_jsonl_gz(paths: Iterable[Path]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(paths):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            rows.extend(json.loads(line) for line in handle)
    return rows


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def receipt(path: Path) -> dict[str, Any]:
    return {
        "path": path.relative_to(REPOSITORY).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
    }


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def build_scope() -> dict[str, Any]:
    selection_path = M2 / "pilot-selection.json"
    review_path = REPOSITORY / "docs" / "sage-compatibility" / "cluster-m1.review.json"
    workflow_path = M2 / "generated" / "workflows" / "pilot-workflows.jsonl.gz"
    workflow_result_path = M2 / "generated" / "traces" / "workflow-results.jsonl.gz"
    provider_calls_path = M2 / "generated" / "traces" / "native-provider-calls.jsonl.gz"
    assessment_path = (
        M2 / "generated" / "assessments" / "pilot-cluster-assessments.jsonl.gz"
    )
    clue_path = M2 / "generated" / "assessments" / "pilot-clue-dispositions.jsonl.gz"
    operation_paths = list(
        (REPOSITORY / "docs" / "sage-compatibility" / "generated" / "sage-10.9" / "clusters").glob(
            "canonical-operations-*.jsonl.gz"
        )
    )
    occurrence_paths = list(
        (REPOSITORY / "docs" / "sage-compatibility" / "generated" / "sage-10.9" / "clusters").glob(
            "input-occurrences-*.jsonl.gz"
        )
    )
    assignment_paths = list(
        (
            REPOSITORY
            / "docs"
            / "sage-compatibility"
            / "generated"
            / "sage-10.9"
            / "audit-frames"
        ).glob("cluster-assignment-reconciliation-*.jsonl.gz")
    )

    selection = next(
        row
        for row in read_json(selection_path)["clusters"]
        if row["clusterId"] == CLUSTER_ID
    )
    review = next(
        row for row in read_json(review_path)["clusters"] if row["id"] == CLUSTER_ID
    )
    assignments = [
        row
        for row in read_jsonl_gz(assignment_paths)
        if row.get("primaryClusterId") == CLUSTER_ID
    ]
    assigned_ids = {row["id"] for row in assignments}
    occurrences = {
        row["id"]: row
        for row in read_jsonl_gz(occurrence_paths)
        if row["id"] in assigned_ids
    }
    operations: list[dict[str, Any]] = []
    accounted_ids: set[str] = set()
    for row in read_jsonl_gz(operation_paths):
        selected_ids = sorted(assigned_ids.intersection(row.get("occurrenceIds", [])))
        if not selected_ids:
            continue
        accounted_ids.update(selected_ids)
        operations.append(
            {
                "id": row["id"],
                "kind": row["kind"],
                "module": row["module"],
                "owner": row["owner"],
                "doctestName": row.get("doctestName"),
                "publicName": row.get("publicName"),
                "occurrenceCount": len(selected_ids),
                "occurrences": [occurrences[item] for item in selected_ids],
            }
        )
    operations.sort(key=lambda row: row["id"])
    if accounted_ids != assigned_ids or set(occurrences) != assigned_ids:
        raise RuntimeError("the M1 occurrence frame is not exactly accounted")

    workflows = read_jsonl_gz([workflow_path])
    workflow = next(row for row in workflows if row["clusterId"] == CLUSTER_ID)
    workflow_results = read_jsonl_gz([workflow_result_path])
    workflow_result = next(
        row for row in workflow_results if row["workflowId"] == workflow["workflowId"]
    )
    assessments = read_jsonl_gz([assessment_path])
    assessment = next(row for row in assessments if row["clusterId"] == CLUSTER_ID)
    clues = [
        row
        for row in read_jsonl_gz([clue_path])
        if CLUSTER_ID in row.get("clusterIds", [])
    ]
    resolved_clues: list[dict[str, Any]] = []
    for clue in sorted(clues, key=lambda row: row["clueId"]):
        disposition = clue["dynamicDisposition"]
        if disposition == "observed-module-native-boundary":
            resolution = "observed"
        elif disposition == "unresolved-source-module-not-directly-exercised":
            # The passed representative workflow establishes that this neighboring
            # module was not directly exercised. This is an explicit unobserved
            # result, not evidence that the symbol is unreachable.
            resolution = "unobserved"
        else:
            raise RuntimeError(f"unclassified static clue disposition: {disposition}")
        resolved_clues.append(
            {
                "clueId": clue["clueId"],
                "providerId": clue["providerId"],
                "path": clue["path"],
                "sourceModule": clue["sourceModule"],
                "line": clue["line"],
                "column": clue["column"],
                "kind": clue["kind"],
                "binding": clue.get("binding"),
                "ownershipStatus": clue["ownershipStatus"],
                "pilotWorkflowRelation": clue["pilotWorkflowRelation"],
                "inputDynamicDisposition": disposition,
                "feasibilityResolution": resolution,
                "resolutionScope": "completed-selected-workflow-only",
                "exactStaticClueCallsiteObserved": clue[
                    "exactStaticClueCallsiteObserved"
                ],
                "nativeCallsiteIds": clue["nativeCallsiteIds"],
                "sourceBlob": clue["sourceBlob"],
            }
        )

    provider_calls = [
        row
        for row in read_jsonl_gz([provider_calls_path])
        if row["workflowId"] == workflow["workflowId"]
        and row["providerId"] == "singular"
        and row["tracePhase"] == "workflow"
    ]
    source_paths = {
        occurrence["path"] for operation in operations for occurrence in operation["occurrences"]
    }
    source_paths.update(clue["path"] for clue in resolved_clues)

    scope: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": ARTIFACT_KIND,
        "clusterId": CLUSTER_ID,
        "portfolioId": selection["portfolioId"],
        "selection": {
            "title": selection["title"],
            "selectionStratum": selection["selectionStratum"],
            "operationCount": selection["operationCount"],
            "occurrenceCount": selection["occurrenceCount"],
            "historicalProviderClues": selection["historicalProviderClues"],
            "focusedProviderClues": selection["focusedProviderClues"],
            "m2ExitRequirement": selection["m2ExitRequirement"],
        },
        "m1Review": review["review"],
        "operations": operations,
        "workflow": workflow,
        "trace": {
            "workflowId": workflow_result["workflowId"],
            "status": workflow_result["status"],
            "wallNanoseconds": workflow_result["wallNanoseconds"],
            "cpuNanoseconds": workflow_result["cpuNanoseconds"],
            "maxRssKilobytesBefore": workflow_result["maxRssKilobytesBefore"],
            "maxRssKilobytesAfter": workflow_result["maxRssKilobytesAfter"],
            "statementResults": workflow_result["statementResults"],
            "singularWorkflowCalls": provider_calls,
            "evidenceAuthority": assessment["evidenceAuthority"],
        },
        "staticClues": resolved_clues,
        "staticClueSummary": {
            "total": len(resolved_clues),
            "observed": sum(
                row["feasibilityResolution"] == "observed" for row in resolved_clues
            ),
            "unobserved": sum(
                row["feasibilityResolution"] == "unobserved" for row in resolved_clues
            ),
            "exactStaticClueCallsiteObserved": sum(
                row["exactStaticClueCallsiteObserved"] for row in resolved_clues
            ),
            "uniqueBindings": len({row["binding"] for row in resolved_clues}),
            "bySourceModule": {
                module: sum(row["sourceModule"] == module for row in resolved_clues)
                for module in sorted({row["sourceModule"] for row in resolved_clues})
            },
        },
        "sourceFrame": [
            {
                "path": path,
                "selectedOccurrenceCount": sum(
                    occurrence["path"] == path
                    for operation in operations
                    for occurrence in operation["occurrences"]
                ),
                "staticClueCount": sum(row["path"] == path for row in resolved_clues),
            }
            for path in sorted(source_paths)
        ],
        "inputReceipts": [
            receipt(path)
            for path in [
                selection_path,
                review_path,
                workflow_path,
                workflow_result_path,
                provider_calls_path,
                assessment_path,
                clue_path,
                *sorted(operation_paths),
                *sorted(occurrence_paths),
                *sorted(assignment_paths),
            ]
        ],
    }
    scope["scopeFactSha256"] = canonical_hash(scope)
    return scope


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    generated = json.dumps(build_scope(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text(encoding="utf-8") != generated:
            raise SystemExit(f"stale feasibility scope: {args.output}")
        print(f"validated {args.output}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(generated, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

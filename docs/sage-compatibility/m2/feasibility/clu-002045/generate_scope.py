#!/usr/bin/env python3
"""Generate the exact frozen scope receipt for M2 cluster ``clu-002045``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-002045"
EXPECTED_OPERATIONS = 16
EXPECTED_OCCURRENCES = 16
SOURCE_PATH = "src/sage/rings/complex_interval_field.py"


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def jsonl(path: Path) -> Iterable[dict[str, Any]]:
    opener = gzip.open if path.suffix == ".gz" else path.open
    with (
        opener(path, "rt", encoding="utf-8")
        if path.suffix == ".gz"
        else opener("rt", encoding="utf-8") as stream
    ):
        for line in stream:
            yield json.loads(line)


def only(rows: Iterable[dict[str, Any]], predicate: Any, label: str) -> dict[str, Any]:
    selected = [row for row in rows if predicate(row)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def generate(repo_root: Path) -> dict[str, Any]:
    m2 = repo_root / "docs/sage-compatibility/m2"
    corpus = repo_root / "docs/sage-compatibility/generated/sage-10.9"
    clusters = corpus / "clusters"

    selection_path = m2 / "pilot-selection.json"
    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    selected = only(
        selection["clusters"], lambda row: row["clusterId"] == CLUSTER_ID, "selection"
    )

    reviewed = None
    reviewed_path = None
    for path in sorted(clusters.glob("reviewed-clusters-*.jsonl.gz")):
        matches = [row for row in jsonl(path) if row["id"] == CLUSTER_ID]
        if matches:
            if reviewed is not None or len(matches) != 1:
                raise RuntimeError("duplicate reviewed cluster")
            reviewed = matches[0]
            reviewed_path = path
    if reviewed is None or reviewed_path is None:
        raise RuntimeError("missing reviewed cluster")

    operation_ids = set(reviewed["operationIds"])
    operations: dict[str, dict[str, Any]] = {}
    operation_shards: set[Path] = set()
    for path in sorted(clusters.glob("canonical-operations-*.jsonl.gz")):
        for row in jsonl(path):
            if row["id"] in operation_ids:
                if row["id"] in operations:
                    raise RuntimeError(f"duplicate operation {row['id']}")
                operations[row["id"]] = row
                operation_shards.add(path)
    if set(operations) != operation_ids:
        raise RuntimeError("canonical operation frame is incomplete")

    occurrence_ids = set(reviewed["occurrenceIds"])
    occurrences: dict[str, dict[str, Any]] = {}
    occurrence_shards: set[Path] = set()
    for path in sorted(clusters.glob("input-occurrences-*.jsonl.gz")):
        for row in jsonl(path):
            if row["id"] in occurrence_ids:
                if row["id"] in occurrences:
                    raise RuntimeError(f"duplicate occurrence {row['id']}")
                occurrences[row["id"]] = row
                occurrence_shards.add(path)
    if set(occurrences) != occurrence_ids:
        raise RuntimeError("authoritative occurrence frame is incomplete")

    operation_rows = []
    for operation_id in reviewed["operationIds"]:
        operation = operations[operation_id]
        bound_occurrences = []
        for occurrence_id in operation["occurrenceIds"]:
            occurrence = occurrences[occurrence_id]
            if occurrence["name"] != operation["publicName"]:
                raise RuntimeError(f"name mismatch for {occurrence_id}")
            provenance = occurrence["provenance"]
            definition_path = provenance["definitionPath"] or SOURCE_PATH
            if definition_path != SOURCE_PATH:
                raise RuntimeError(f"source mismatch for {occurrence_id}")
            bound_occurrences.append(
                {
                    "id": occurrence_id,
                    "kind": occurrence["kind"],
                    "name": occurrence["name"],
                    "objectType": occurrence["objectType"],
                    "signature": occurrence["signature"],
                    "definitionPath": definition_path,
                    "definitionLine": occurrence["definitionLine"],
                    "definitionMatchesPinned": provenance["definitionMatchesPinned"],
                    "definitionSha256": provenance["definitionSha256"],
                    "sourceRecordOrdinal": occurrence["sourceRecordOrdinal"],
                }
            )
        operation_rows.append(
            {
                "id": operation_id,
                "kind": operation["kind"],
                "module": operation["module"],
                "owner": operation["owner"],
                "objectType": operation["objectType"],
                "publicName": operation["publicName"],
                "occurrences": bound_occurrences,
            }
        )

    source_candidates_path = corpus / "public-symbol-candidates.jsonl"
    source_candidate = only(
        jsonl(source_candidates_path),
        lambda row: row["path"] == SOURCE_PATH,
        "source candidate",
    )
    source_sha = source_candidate["sourceSha256"]
    for occurrence in occurrences.values():
        observed = occurrence["provenance"]["definitionSha256"]
        if observed is not None and observed != source_sha:
            raise RuntimeError(f"pinned source digest mismatch for {occurrence['id']}")

    backend_path = corpus / "backend-attribution/backend-clues.jsonl.gz"
    module_clues = [row for row in jsonl(backend_path) if row["path"] == SOURCE_PATH]
    if module_clues:
        raise RuntimeError("unexpected backend clues in selected source module")

    workflow_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    workflow = only(
        jsonl(workflow_path), lambda row: row["clusterId"] == CLUSTER_ID, "workflow"
    )
    trace_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    trace = only(jsonl(trace_path), lambda row: row["clusterId"] == CLUSTER_ID, "trace")
    assessment_path = m2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    initial = only(
        jsonl(assessment_path),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "initial assessment",
    )

    if set(workflow["selectedOperationIds"]) != operation_ids:
        raise RuntimeError("workflow operation frame mismatch")
    if selected["historicalProviderClues"] or selected["focusedProviderClues"]:
        raise RuntimeError("selection unexpectedly contains provider clues")
    if initial["staticClueIds"] or initial["staticClueDispositions"]:
        raise RuntimeError("initial assessment unexpectedly contains static clues")

    def receipts(paths: set[Path]) -> list[dict[str, Any]]:
        return [
            {
                "path": path.relative_to(corpus).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256(path.read_bytes()),
            }
            for path in sorted(paths)
        ]

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": reviewed["portfolioId"],
        "title": reviewed["title"],
        "counts": {
            "operations": len(operation_rows),
            "occurrences": sum(len(row["occurrences"]) for row in operation_rows),
            "historicalProviderClues": 0,
            "focusedProviderClues": 0,
        },
        "selection": selected,
        "reviewedCluster": reviewed,
        "operations": operation_rows,
        "sourceAuthority": {
            "path": SOURCE_PATH,
            "sha256": source_sha,
            "parser": source_candidate["parser"],
            "publicSymbols": source_candidate["symbols"],
        },
        "historicalProviderClueResolutions": [],
        "focusedProviderClueResolutions": [],
        "representativeWorkflow": {
            "workflowId": workflow["workflowId"],
            "coverageKind": workflow["coverageKind"],
            "selectedOperationIds": workflow["selectedOperationIds"],
            "source": workflow["source"],
            "traceStatus": trace["status"],
            "completedStatements": len(trace["statementResults"]),
            "exactOutputMatches": sum(
                row["exactOutputHashMatch"] for row in trace["statementResults"]
            ),
            "initialRecommendation": initial["recommendedNextDisposition"],
            "nativeCallsByProvider": initial["nativeCallsByProvider"],
        },
        "receipts": {
            "selectionFileSha256": sha256(selection_path.read_bytes()),
            "reviewedClusterCanonicalSha256": sha256(canonical(reviewed)),
            "reviewedClusterShard": receipts({reviewed_path})[0],
            "canonicalOperationShards": receipts(operation_shards),
            "inputOccurrenceShards": receipts(occurrence_shards),
            "publicSymbolCandidatesSha256": sha256(source_candidates_path.read_bytes()),
            "backendCluesSha256": sha256(backend_path.read_bytes()),
            "workflowCanonicalSha256": sha256(canonical(workflow)),
            "traceCanonicalSha256": sha256(canonical(trace)),
            "initialAssessmentCanonicalSha256": sha256(canonical(initial)),
        },
        "gates": {
            "exactClusterBound": reviewed["id"] == CLUSTER_ID,
            "allOperationsAccounted": len(operation_rows) == EXPECTED_OPERATIONS,
            "allOccurrencesAccounted": sum(
                len(row["occurrences"]) for row in operation_rows
            )
            == EXPECTED_OCCURRENCES,
            "everyHistoricalClueResolved": not selected["historicalProviderClues"],
            "everyFocusedClueResolved": not selected["focusedProviderClues"],
            "selectedModuleHasNoUnresolvedStaticClue": not module_clues,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("scope.json")
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = json.dumps(generate(args.repo_root.resolve()), indent=2) + "\n"
    if args.check:
        if (
            not args.output.is_file()
            or args.output.read_text(encoding="utf-8") != output
        ):
            raise SystemExit(f"stale scope receipt: {args.output}")
    else:
        args.output.write_text(output, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

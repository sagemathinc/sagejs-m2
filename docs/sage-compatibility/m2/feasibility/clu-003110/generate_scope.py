#!/usr/bin/env python3
"""Generate the exact frozen M2 scope for ``clu-003110``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable


CLUSTER_ID = "clu-003110"
HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]
M2 = REPOSITORY / "docs" / "sage-compatibility" / "m2"
CORPUS = REPOSITORY / "docs" / "sage-compatibility" / "generated" / "sage-10.9"
OUTPUT = HERE / "scope.json"
HISTORICAL_PROVIDERS = {"gap", "maxima", "pari", "singular"}


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(paths: Iterable[Path]) -> Iterable[tuple[Path, dict[str, Any]]]:
    for path in sorted(paths):
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            for line in stream:
                yield path, json.loads(line)


def receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(REPOSITORY).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def only(rows: Iterable[dict[str, Any]], predicate: Any, label: str) -> dict[str, Any]:
    selected = [row for row in rows if predicate(row)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def load_artifacts(directory: Path, prefix: str) -> list[tuple[Path, dict[str, Any]]]:
    manifest = read_json(directory / "manifest.json")
    artifacts = {
        row["name"]: row
        for row in manifest["artifacts"]
        if row["name"].startswith(prefix)
    }
    result: list[tuple[Path, dict[str, Any]]] = []
    for name, row in sorted(artifacts.items()):
        path = directory / name
        compressed = path.read_bytes()
        if len(compressed) != row["compressedBytes"]:
            raise RuntimeError(f"{name}: compressed byte count mismatch")
        if sha256(compressed) != row["compressedSha256"]:
            raise RuntimeError(f"{name}: compressed digest mismatch")
        expanded = gzip.decompress(compressed)
        if len(expanded) != row["uncompressedBytes"]:
            raise RuntimeError(f"{name}: expanded byte count mismatch")
        if sha256(expanded) != row["uncompressedSha256"]:
            raise RuntimeError(f"{name}: expanded digest mismatch")
        lines = expanded.decode().splitlines()
        if len(lines) != row["rows"]:
            raise RuntimeError(f"{name}: row count mismatch")
        result.extend((path, json.loads(line)) for line in lines)
    return result


def clue_resolution(row: dict[str, Any], selected_names: set[str]) -> str:
    lexical = row["ownership"]["lexicalScope"]
    qualified = lexical["qualifiedName"]
    if qualified in selected_names:
        return "direct-selected-operation-static-clue"
    if row["path"].endswith(".pxd"):
        return "shared-representation-declaration"
    if lexical["kind"] == "module":
        return "shared-module-declaration"
    return "outside-selected-operation-static-neighbor"


def generate() -> dict[str, Any]:
    selection_path = M2 / "pilot-selection.json"
    review_path = REPOSITORY / "docs" / "sage-compatibility" / "cluster-m1.review.json"
    workflow_path = M2 / "generated/workflows/pilot-workflows.jsonl.gz"
    trace_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    disposition_path = M2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz"
    cluster_directory = CORPUS / "clusters"
    backend_directory = CORPUS / "backend-attribution"

    selection = only(
        read_json(selection_path)["clusters"],
        lambda row: row["clusterId"] == CLUSTER_ID,
        "pilot selection",
    )
    review_summary = only(
        read_json(review_path)["clusters"],
        lambda row: row["id"] == CLUSTER_ID,
        "M1 review summary",
    )
    review = only(
        (row for _, row in load_artifacts(cluster_directory, "reviewed-clusters-")),
        lambda row: row["id"] == CLUSTER_ID,
        "reviewed cluster authority",
    )
    if review_summary["acceptProposalIds"] != review["acceptProposalIds"]:
        raise RuntimeError("M1 review summary and corpus authority disagree")
    operation_ids = set(review["operationIds"])
    occurrence_ids = set(review["occurrenceIds"])
    if len(operation_ids) != 17 or len(occurrence_ids) != 17:
        raise RuntimeError("frozen cluster is not the expected 17/17 frame")

    operations = {
        row["id"]: row
        for _, row in load_artifacts(cluster_directory, "canonical-operations-")
        if row["id"] in operation_ids
    }
    occurrences: dict[str, dict[str, Any]] = {}
    occurrence_shards: dict[str, dict[str, Any]] = {}
    for path, row in load_artifacts(cluster_directory, "input-occurrences-"):
        if row["id"] not in occurrence_ids:
            continue
        if row["id"] in occurrences:
            raise RuntimeError(f"duplicate occurrence {row['id']}")
        occurrences[row["id"]] = row
        occurrence_shards[path.name] = receipt(path)
    if set(operations) != operation_ids or set(occurrences) != occurrence_ids:
        raise RuntimeError("canonical operation/occurrence frame is incomplete")
    operation_frame = []
    for operation_id in sorted(operation_ids):
        operation = operations[operation_id]
        selected_occurrences = [occurrences[item] for item in operation["occurrenceIds"]]
        if len(selected_occurrences) != 1:
            raise RuntimeError(f"{operation_id}: expected one frozen occurrence")
        operation_frame.append(
            {
                "id": operation_id,
                "kind": operation["kind"],
                "module": operation["module"],
                "owner": operation["owner"],
                "objectType": operation["objectType"],
                "publicName": operation["publicName"],
                "occurrences": selected_occurrences,
            }
        )

    workflow = only(
        (row for _, row in read_jsonl([workflow_path])),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "pilot workflow",
    )
    trace = only(
        (row for _, row in read_jsonl([trace_path])),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "pilot trace",
    )
    initial_assessment = only(
        (row for _, row in read_jsonl([assessment_path])),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "pilot assessment",
    )
    historical_ids = set(workflow["nearbyStaticClueIds"])
    pilot_dispositions = {
        row["clueId"]: row
        for _, row in read_jsonl([disposition_path])
        if CLUSTER_ID in row.get("clusterIds", [])
    }
    if set(pilot_dispositions) != historical_ids:
        raise RuntimeError("historical pilot clue dispositions are incomplete")

    selected_names = {row["publicName"] for row in operation_frame}
    static_clues = []
    for _, row in load_artifacts(backend_directory, "backend-clues"):
        if row["ownership"]["sourceModule"] != "sage.matrix.matrix_integer_dense":
            continue
        clue_id = row["clueId"]
        provider = row["provider"]["id"]
        historical = provider in HISTORICAL_PROVIDERS
        if historical != (clue_id in historical_ids):
            raise RuntimeError(f"historical clue classification mismatch: {clue_id}")
        static_clues.append(
            {
                "clueId": clue_id,
                "providerId": provider,
                "providerCategory": row["provider"]["category"],
                "runtimePolicy": row["provider"]["runtimePolicy"],
                "path": row["path"],
                "line": row["line"],
                "column": row["column"],
                "kind": row["kind"],
                "binding": row.get("binding"),
                "lexicalOwner": row["ownership"]["lexicalScope"]["qualifiedName"],
                "sourceBlob": row["sourceBlob"],
                "selectionClass": "historical" if historical else "focused",
                "resolution": clue_resolution(row, selected_names),
                "authority": "static-lexical-clue-not-dynamic-call-proof",
                "pilotDynamicDisposition": (
                    pilot_dispositions[clue_id]["dynamicDisposition"]
                    if historical
                    else None
                ),
            }
        )
    static_clues.sort(key=lambda row: row["clueId"])
    historical = [row for row in static_clues if row["selectionClass"] == "historical"]
    focused = [row for row in static_clues if row["selectionClass"] == "focused"]
    by_provider = {
        provider: sum(row["providerId"] == provider for row in static_clues)
        for provider in sorted({row["providerId"] for row in static_clues})
    }
    expected_by_provider = {
        **selection["historicalProviderClues"],
        **selection["focusedProviderClues"],
    }
    if by_provider != expected_by_provider or len(historical) != 18 or len(focused) != 40:
        raise RuntimeError("all 58 frozen provider clues are not exactly bound")

    result: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-scope",
        "clusterId": CLUSTER_ID,
        "portfolioId": review["portfolioId"],
        "selection": selection,
        "m1Review": {
            "operationIds": review["operationIds"],
            "occurrenceIds": review["occurrenceIds"],
            "review": review["review"],
            "acceptProposalIds": review["acceptProposalIds"],
        },
        "counts": {
            "operations": len(operation_frame),
            "occurrences": sum(len(row["occurrences"]) for row in operation_frame),
            "staticClues": len(static_clues),
            "historicalProviderClues": len(historical),
            "focusedProviderClues": len(focused),
            "staticCluesByProvider": by_provider,
        },
        "operations": operation_frame,
        "staticClues": static_clues,
        "pilotWorkflow": workflow,
        "pilotTrace": trace,
        "initialAssessment": initial_assessment,
        "sourceBlobs": sorted(
            {
                (row["path"], row["sourceBlob"]["gitOid"], row["sourceBlob"]["sha256"])
                for row in static_clues
            }
        ),
        "inputReceipts": {
            "pilotSelection": receipt(selection_path),
            "m1Review": receipt(review_path),
            "workflow": receipt(workflow_path),
            "trace": receipt(trace_path),
            "initialAssessment": receipt(assessment_path),
            "pilotClueDispositions": receipt(disposition_path),
            "clusterManifest": receipt(cluster_directory / "manifest.json"),
            "backendManifest": receipt(backend_directory / "manifest.json"),
            "occurrenceShards": [occurrence_shards[key] for key in sorted(occurrence_shards)],
        },
    }
    result["scopeFactSha256"] = sha256(canonical(result))
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    rendered = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text(encoding="utf-8") != rendered:
            raise SystemExit(f"stale feasibility scope: {args.output}")
        print(f"validated {args.output}")
        return 0
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

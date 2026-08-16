#!/usr/bin/env python3
"""Freeze executable Sage workflows for the calibrated M2 pilot."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
M1_CLUSTER_MANIFEST_SHA256 = (
    "de8600a3ee38de288277cb000c930deef487ca79f832c3aaa46f3797af77c950"
)
M1_BACKEND_MANIFEST_SHA256 = (
    "bf44c62e4e033ce18c219ee4e4cc6aa67c897a2c1b15c49973356d9fa253e78a"
)
WORKFLOW_ID_VERSION = "m2-pilot-workflow-v1"
HISTORICAL_PROVIDERS = frozenset({"gap", "maxima", "pari", "singular"})
SOURCE_SUFFIXES = (".py", ".pyx", ".pxd")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def file_receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def verify_receipt(path: Path, artifact: dict[str, Any]) -> bytes:
    compressed = path.read_bytes()
    if len(compressed) != artifact["compressedBytes"]:
        raise ValueError(f"{path.name}: compressed byte mismatch")
    if sha256(compressed) != artifact["compressedSha256"]:
        raise ValueError(f"{path.name}: compressed digest mismatch")
    decoded = gzip.decompress(compressed)
    if len(decoded) != artifact["uncompressedBytes"]:
        raise ValueError(f"{path.name}: decoded byte mismatch")
    if sha256(decoded) != artifact["uncompressedSha256"]:
        raise ValueError(f"{path.name}: decoded digest mismatch")
    rows = decoded.count(b"\n")
    if rows != artifact["rows"]:
        raise ValueError(f"{path.name}: row count mismatch")
    return decoded


def iter_artifacts(
    directory: Path, manifest: dict[str, Any], prefix: str
) -> Iterable[dict[str, Any]]:
    artifacts = sorted(
        (row for row in manifest["artifacts"] if row["name"].startswith(prefix)),
        key=lambda row: row["name"],
    )
    if not artifacts:
        raise ValueError(f"no artifact starts with {prefix!r}")
    for artifact in artifacts:
        decoded = verify_receipt(directory / artifact["name"], artifact)
        for line in decoded.splitlines():
            yield json.loads(line)


def source_module(path: str) -> str | None:
    if not path.startswith("src/sage/") or not path.endswith(SOURCE_SUFFIXES):
        return None
    relative = path.removeprefix("src/")
    for suffix in SOURCE_SUFFIXES:
        if relative.endswith(suffix):
            relative = relative[: -len(suffix)]
            break
    if relative.endswith("/__init__"):
        relative = relative[: -len("/__init__")]
    return relative.replace("/", ".")


def group_key(row: dict[str, Any]) -> tuple[str, str, int, str]:
    return (
        row["path"],
        row["doctestName"],
        row["groupStartLine"],
        row["language"],
    )


def eligible_group(rows: list[dict[str, Any]]) -> tuple[bool, str | None]:
    if len(rows) > 40:
        return False, "more-than-40-statements"
    if any(row["language"] != "sage" for row in rows):
        return False, "non-sage-language"
    if any(row["nativeDisposition"] != "runnable" for row in rows):
        return False, "native-special-exclusion"
    if any(row["tags"]["effective"] for row in rows):
        return False, "optional-tagged"
    excluded_markers = ("knownBug", "longTime", "notImplemented", "notTested", "random")
    if any(any(row["markers"][name] for name in excluded_markers) for row in rows):
        return False, "excluded-marker"
    return True, None


def gzip_bytes(data: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=output, compresslevel=9, mtime=0
    ) as stream:
        stream.write(data)
    return output.getvalue()


def artifact_record(
    name: str, rows: list[dict[str, Any]]
) -> tuple[dict[str, Any], bytes]:
    decoded = ("\n".join(canonical_json(row) for row in rows) + "\n").encode()
    compressed = gzip_bytes(decoded)
    return (
        {
            "name": name,
            "rows": len(rows),
            "compressedBytes": len(compressed),
            "compressedSha256": sha256(compressed),
            "uncompressedBytes": len(decoded),
            "uncompressedSha256": sha256(decoded),
            "compression": "gzip-level-9-mtime-0-empty-filename",
        },
        compressed,
    )


def build(root: Path) -> tuple[dict[str, Any], dict[str, bytes]]:
    m2_dir = root / "docs/sage-compatibility/m2"
    generated_dir = root / "docs/sage-compatibility/generated/sage-10.9"
    cluster_dir = generated_dir / "clusters"
    doctest_dir = generated_dir / "native-doctests"
    backend_dir = generated_dir / "backend-attribution"

    selection_path = m2_dir / "pilot-selection.json"
    cluster_manifest_path = cluster_dir / "manifest.json"
    doctest_summary_path = doctest_dir / "native-doctest-summary.json"
    backend_manifest_path = backend_dir / "manifest.json"
    generator_path = Path(__file__).resolve()

    selection = read_json(selection_path)
    cluster_manifest = read_json(cluster_manifest_path)
    doctest_summary = read_json(doctest_summary_path)
    backend_manifest = read_json(backend_manifest_path)
    if selection["target"]["sageCommit"] != SAGE_COMMIT:
        raise ValueError("pilot selection Sage commit mismatch")
    if cluster_manifest["target"]["sageCommit"] != SAGE_COMMIT:
        raise ValueError("cluster Sage commit mismatch")
    if doctest_summary["sageCommit"] != SAGE_COMMIT:
        raise ValueError("native doctest Sage commit mismatch")
    if backend_manifest["target"]["sageCommit"] != SAGE_COMMIT:
        raise ValueError("backend Sage commit mismatch")
    if sha256(cluster_manifest_path.read_bytes()) != M1_CLUSTER_MANIFEST_SHA256:
        raise ValueError("cluster manifest is not the accepted M1 authority")
    if sha256(backend_manifest_path.read_bytes()) != M1_BACKEND_MANIFEST_SHA256:
        raise ValueError("backend manifest is not the accepted M1 authority")

    selected = {row["clusterId"]: row for row in selection["clusters"]}
    if len(selected) != 50:
        raise ValueError("pilot must contain exactly 50 unique clusters")

    reviewed = {
        row["id"]: row
        for row in iter_artifacts(cluster_dir, cluster_manifest, "reviewed-clusters-")
        if row["id"] in selected
    }
    if reviewed.keys() != selected.keys():
        raise ValueError("selected clusters do not exactly match reviewed clusters")
    selected_operation_ids = {
        operation_id
        for row in reviewed.values()
        for operation_id in row["operationIds"]
    }
    operations = {
        row["id"]: row
        for row in iter_artifacts(
            cluster_dir, cluster_manifest, "canonical-operations-"
        )
        if row["id"] in selected_operation_ids
    }
    if operations.keys() != selected_operation_ids:
        raise ValueError("selected operation frame is incomplete")
    cluster_occurrences = {
        cluster_id: set(row["occurrenceIds"]) for cluster_id, row in reviewed.items()
    }
    exact_occurrence_ids = set().union(*cluster_occurrences.values())
    native_occurrences = {
        row["id"]: row
        for row in iter_artifacts(cluster_dir, cluster_manifest, "input-occurrences-")
        if row["id"] in exact_occurrence_ids and row["kind"] == "native-doctest"
    }

    cluster_modules = {
        cluster_id: tuple(selection_row["modules"])
        for cluster_id, selection_row in selected.items()
    }
    selected_modules = {
        module for modules in cluster_modules.values() for module in modules
    }
    module_clusters: dict[str, list[str]] = defaultdict(list)
    for cluster_id, modules in cluster_modules.items():
        for module in modules:
            module_clusters[module].append(cluster_id)

    relevant_clues: list[dict[str, Any]] = []
    clue_lines: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for clue in iter_artifacts(backend_dir, backend_manifest, "backend-clues"):
        module = clue["ownership"]["sourceModule"]
        if module not in selected_modules:
            continue
        provider = clue["provider"]["id"]
        if provider not in HISTORICAL_PROVIDERS:
            continue
        cluster_ids = sorted(module_clusters[module])
        relevant = {
            "schemaVersion": 1,
            "clueId": clue["clueId"],
            "clusterIds": cluster_ids,
            "providerId": provider,
            "kind": clue["kind"],
            "binding": clue["binding"],
            "path": clue["path"],
            "line": clue["line"],
            "column": clue["column"],
            "sourceModule": module,
            "confidence": clue["confidence"],
            "ownershipStatus": clue["ownership"]["status"],
            "sourceBlob": clue["sourceBlob"],
            "staticInterpretation": clue["interpretation"],
            "dynamicDisposition": "pending",
        }
        relevant_clues.append(relevant)
        clue_lines[clue["path"]].append((clue["line"], provider, clue["clueId"]))
    relevant_clues.sort(key=lambda row: row["clueId"])

    selected_native_ids = set(native_occurrences)
    example_rows: dict[str, dict[str, Any]] = {}
    groups: dict[tuple[str, str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for example in iter_artifacts(
        doctest_dir, doctest_summary, "native-doctest-examples-"
    ):
        module = source_module(example["path"])
        if example["id"] in selected_native_ids or module in selected_modules:
            example_rows[example["id"]] = example
            groups[group_key(example)].append(example)
    missing_examples = selected_native_ids - example_rows.keys()
    if missing_examples:
        raise ValueError(f"missing selected native example(s): {len(missing_examples)}")
    for rows in groups.values():
        rows.sort(key=lambda row: (row["line"], row["ordinal"], row["id"]))

    workflows: list[dict[str, Any]] = []
    coverage_counts: Counter[str] = Counter()
    for cluster_id in sorted(selected):
        selection_row = selected[cluster_id]
        review_row = reviewed[cluster_id]
        operation_ids = set(review_row["operationIds"])
        exact_doctest_ids = {
            occurrence_id
            for operation_id in operation_ids
            for occurrence_id in operations[operation_id]["occurrenceIds"]
            if occurrence_id in native_occurrences
        }
        candidates: list[tuple[tuple[Any, ...], tuple[str, str, int, str]]] = []
        for key, rows in groups.items():
            module = source_module(rows[0]["path"])
            if module not in selection_row["modules"] and not any(
                row["id"] in exact_doctest_ids for row in rows
            ):
                continue
            eligible, _reason = eligible_group(rows)
            if not eligible:
                continue
            ids = {row["id"] for row in rows}
            exact_operation = bool(ids & exact_doctest_ids)
            exact_cluster = bool(ids & cluster_occurrences[cluster_id])
            nearby = clue_lines.get(rows[0]["path"], [])
            clue_distance = min(
                (abs(rows[0]["groupStartLine"] - line) for line, _, _ in nearby),
                default=10**9,
            )
            historical_neighbor = clue_distance != 10**9
            rank = (
                0
                if exact_operation
                else 1
                if exact_cluster
                else 2
                if historical_neighbor
                else 3,
                clue_distance,
                abs(len(rows) - 5),
                rows[0]["path"],
                rows[0]["groupStartLine"],
                rows[0]["doctestName"],
            )
            candidates.append((rank, key))

        if candidates:
            _, key = min(candidates)
            rows = groups[key]
            ids = {row["id"] for row in rows}
            if ids & exact_doctest_ids:
                coverage_kind = "exact-selected-operation"
            elif ids & cluster_occurrences[cluster_id]:
                coverage_kind = "exact-selected-cluster-occurrence"
            elif clue_lines.get(rows[0]["path"]):
                coverage_kind = "historical-clue-neighbor"
            else:
                coverage_kind = "selected-module-neighbor"
            statements = [
                {
                    "exampleId": row["id"],
                    "line": row["line"],
                    "source": row["source"],
                    "sourceSha256": row["sourceSha256"],
                    "preparsedSource": row["preparsedSource"],
                    "preparsedSourceSha256": row["preparsedSourceSha256"],
                    "expectedOutputSha256": row["wantSha256"],
                    "expectedException": row["exceptionMessage"],
                }
                for row in rows
            ]
            source = {
                "kind": "native-doctest-group",
                "path": rows[0]["path"],
                "sourceModule": source_module(rows[0]["path"]),
                "doctestName": rows[0]["doctestName"],
                "groupStartLine": rows[0]["groupStartLine"],
                "language": rows[0]["language"],
                "statements": statements,
            }
        else:
            module = selection_row["modules"][0] if selection_row["modules"] else None
            coverage_kind = "import-only"
            source = {
                "kind": "module-import",
                "path": None,
                "sourceModule": module,
                "doctestName": None,
                "groupStartLine": None,
                "language": "python",
                "statements": [
                    {
                        "exampleId": None,
                        "line": None,
                        "source": f"import {module}\n" if module else "pass\n",
                        "sourceSha256": sha256(
                            (f"import {module}\n" if module else "pass\n").encode()
                        ),
                        "preparsedSource": f"import {module}\n" if module else "pass\n",
                        "preparsedSourceSha256": sha256(
                            (f"import {module}\n" if module else "pass\n").encode()
                        ),
                        "expectedOutputSha256": sha256(b""),
                        "expectedException": None,
                    }
                ],
            }

        workflow_identity = {
            "version": WORKFLOW_ID_VERSION,
            "clusterId": cluster_id,
            "coverageKind": coverage_kind,
            "source": {
                "kind": source["kind"],
                "path": source["path"],
                "doctestName": source["doctestName"],
                "groupStartLine": source["groupStartLine"],
            },
        }
        path = source["path"]
        nearby_clues = []
        if path:
            nearby_clues = sorted(
                clue_lines.get(path, []),
                key=lambda item: (abs(source["groupStartLine"] - item[0]), item[2]),
            )[:20]
        workflow = {
            "schemaVersion": 1,
            "workflowId": f"workflow-{sha256(canonical_json(workflow_identity).encode())[:24]}",
            "clusterId": cluster_id,
            "portfolioId": selection_row["portfolioId"],
            "selectionStratum": selection_row["selectionStratum"],
            "coverageKind": coverage_kind,
            "source": source,
            "selectedOperationIds": sorted(operation_ids),
            "historicalProvidersInCluster": sorted(
                selection_row["historicalProviderClues"]
            ),
            "nearbyStaticClueIds": [item[2] for item in nearby_clues],
            "traceStatus": "pending",
        }
        workflows.append(workflow)
        coverage_counts[coverage_kind] += 1

    if len(workflows) != 50 or len({row["workflowId"] for row in workflows}) != 50:
        raise ValueError("workflow frame must contain 50 unique rows")

    workflow_artifact, workflow_bytes = artifact_record(
        "pilot-workflows.jsonl.gz", workflows
    )
    clue_artifact, clue_bytes = artifact_record(
        "pilot-static-historical-clues.jsonl.gz", relevant_clues
    )
    artifacts = [workflow_artifact, clue_artifact]
    manifest = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pilot-workflow-frame",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": SAGE_COMMIT,
            "platform": "linux-x86_64-offline-oracle",
        },
        "identityVersion": WORKFLOW_ID_VERSION,
        "inputs": {
            "pilotSelection": file_receipt(root, selection_path),
            "clusterManifest": file_receipt(root, cluster_manifest_path),
            "nativeDoctestSummary": file_receipt(root, doctest_summary_path),
            "backendManifest": file_receipt(root, backend_manifest_path),
            "generator": file_receipt(root, generator_path),
        },
        "counts": {
            "selectedClusters": 50,
            "workflows": len(workflows),
            "workflowCoverage": dict(sorted(coverage_counts.items())),
            "staticHistoricalClues": len(relevant_clues),
            "staticCluesByProvider": dict(
                sorted(Counter(row["providerId"] for row in relevant_clues).items())
            ),
        },
        "gates": {
            "exactlyOneWorkflowPerSelectedCluster": True,
            "allWorkflowSourcesReceiptBound": True,
            "historicalStaticClueFrameExactForSelectedModules": True,
            "forbiddenSystemsRemainOfflineOracleOnly": True,
        },
        "artifacts": artifacts,
    }
    return manifest, {
        workflow_artifact["name"]: workflow_bytes,
        clue_artifact["name"]: clue_bytes,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[3]
    )
    parser.add_argument(
        "--output-directory",
        type=Path,
        default=Path(__file__).resolve().parent / "generated" / "workflows",
    )
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()
    output_directory = args.output_directory.resolve()
    manifest, artifacts = build(root)
    manifest_bytes = (
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    ).encode()
    outputs = {"manifest.json": manifest_bytes, **artifacts}
    if args.check:
        for name, expected in outputs.items():
            path = output_directory / name
            if not path.is_file() or path.read_bytes() != expected:
                raise SystemExit(f"generated workflow artifact differs: {path}")
        print(f"M2 workflow frame is current: {output_directory}")
        return 0
    output_directory.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        temporary = output_directory / f".{name}.tmp-{os.getpid()}"
        temporary.write_bytes(data)
        temporary.replace(output_directory / name)
    expected_names = set(outputs)
    for path in output_directory.iterdir():
        if path.is_file() and path.name not in expected_names:
            raise SystemExit(f"refusing unexpected generated file: {path}")
    print(f"wrote M2 workflow frame: {output_directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Join the frozen M2 workflow, trace, and static-clue evidence."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
ASSESSMENT_CONTRACT = "sagejs-m2-pilot-assessment-v1"


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def gzip_bytes(data: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=output, compresslevel=9, mtime=0
    ) as stream:
        stream.write(data)
    return output.getvalue()


def jsonl_bytes(rows: list[dict[str, Any]]) -> bytes:
    return ("\n".join(canonical_json(row) for row in rows) + "\n").encode()


def load_jsonl_gzip(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(data),
        "sha256": sha256(data),
    }


def artifact(name: str, rows: list[dict[str, Any]]) -> tuple[dict[str, Any], bytes]:
    decoded = jsonl_bytes(rows)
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


def caller_module(caller_object: str) -> str | None:
    marker = "/site-packages/"
    if marker not in caller_object:
        return None
    relative = caller_object.split(marker, 1)[1]
    relative = re.sub(r"\.cpython-[^.]+\.so$", "", relative)
    relative = re.sub(r"\.so$", "", relative)
    return relative.replace("/", ".")


def resolve_callsites(
    native_rows: list[dict[str, Any]], sage_prefix: Path
) -> list[dict[str, Any]]:
    by_object: dict[str, set[str]] = defaultdict(set)
    for row in native_rows:
        by_object[row["callerObject"]].add(row["callerReturnOffset"])
    resolutions: dict[tuple[str, str], tuple[str, str]] = {}
    for caller_object, offsets in sorted(by_object.items()):
        if not caller_object.startswith("$SAGE_PREFIX/"):
            raise ValueError(f"unsupported native caller path: {caller_object}")
        binary = sage_prefix / caller_object.removeprefix("$SAGE_PREFIX/")
        if not binary.is_file():
            raise FileNotFoundError(binary)
        ordered_offsets = sorted(offsets, key=lambda value: int(value, 16))
        output = subprocess.check_output(
            ["addr2line", "-f", "-C", "-e", str(binary), *ordered_offsets],
            text=True,
            encoding="utf-8",
            errors="strict",
        ).splitlines()
        if len(output) != 2 * len(ordered_offsets):
            raise RuntimeError(f"unexpected addr2line output for {caller_object}")
        for index, offset in enumerate(ordered_offsets):
            function, source = output[index * 2 : index * 2 + 2]
            resolutions[(caller_object, offset)] = (function, source)

    records = []
    for row in native_rows:
        function, source = resolutions[(row["callerObject"], row["callerReturnOffset"])]
        identity = {
            "workflowId": row["workflowId"],
            "tracePhase": row["tracePhase"],
            "providerId": row["providerId"],
            "nativeFunction": row["nativeFunction"],
            "callerObject": row["callerObject"],
            "callerReturnOffset": row["callerReturnOffset"],
        }
        records.append(
            {
                "schemaVersion": SCHEMA_VERSION,
                "callsiteId": "m2-callsite:"
                + sha256(canonical_json(identity).encode())[:24],
                **identity,
                "traceToken": row["traceToken"],
                "providerLibrary": row["providerLibrary"],
                "count": row["count"],
                "callerModule": caller_module(row["callerObject"]),
                "callerFunction": function,
                "debugSourceCandidate": source,
                "debugLineAuthority": source not in {"??:0", "??:?"}
                and not source.endswith(":?"),
                "evidenceKind": "pinned-elf-return-offset-addr2line",
            }
        )
    records.sort(key=lambda row: row["callsiteId"])
    if len(records) != len({row["callsiteId"] for row in records}):
        raise ValueError("resolved native callsite IDs are not unique")
    return records


def write_outputs(output_directory: Path, outputs: dict[str, bytes]) -> None:
    output_directory.mkdir(parents=True, exist_ok=True)
    unexpected = {
        path.name
        for path in output_directory.iterdir()
        if path.is_file() and path.name not in outputs
    }
    if unexpected:
        raise ValueError(
            f"refusing unexpected assessment outputs: {sorted(unexpected)}"
        )
    for name, data in outputs.items():
        path = output_directory / name
        temporary = path.with_name(f".{name}.tmp")
        temporary.write_bytes(data)
        temporary.replace(path)


def build(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, bytes]]:
    root = args.repo_root.resolve()
    m2 = Path(__file__).resolve().parent
    selection_path = m2 / "pilot-selection.json"
    workflow_manifest_path = m2 / "generated/workflows/manifest.json"
    workflows_path = m2 / "generated/workflows/pilot-workflows.jsonl.gz"
    clues_path = m2 / "generated/workflows/pilot-static-historical-clues.jsonl.gz"
    trace_manifest_path = m2 / "generated/traces/manifest.json"
    workflow_results_path = m2 / "generated/traces/workflow-results.jsonl.gz"
    native_path = m2 / "generated/traces/native-provider-calls.jsonl.gz"
    process_path = m2 / "generated/traces/process-events.jsonl.gz"
    generator_path = Path(__file__).resolve()

    selection = json.loads(selection_path.read_text(encoding="utf-8"))
    workflow_manifest = json.loads(workflow_manifest_path.read_text(encoding="utf-8"))
    trace_manifest = json.loads(trace_manifest_path.read_text(encoding="utf-8"))
    workflows = load_jsonl_gzip(workflows_path)
    clues = load_jsonl_gzip(clues_path)
    results = load_jsonl_gzip(workflow_results_path)
    native = load_jsonl_gzip(native_path)
    processes = load_jsonl_gzip(process_path)
    if len(selection["clusters"]) != 50 or len(workflows) != 50 or len(results) != 50:
        raise ValueError("assessment requires the exact 50-cluster workflow frame")
    if len(clues) != 1540:
        raise ValueError(f"assessment requires 1,540 static clues, found {len(clues)}")
    if not all(trace_manifest["gates"].values()):
        raise ValueError("dynamic trace is not gate-complete")
    if workflow_manifest["counts"]["workflows"] != 50:
        raise ValueError("workflow manifest is not the frozen frame")

    callsites = resolve_callsites(native, args.sage_prefix.resolve())
    workflow_by_id = {row["workflowId"]: row for row in workflows}
    result_by_id = {row["workflowId"]: row for row in results}
    selected_by_id = {row["clusterId"]: row for row in selection["clusters"]}
    if set(workflow_by_id) != set(result_by_id):
        raise ValueError("workflow inputs and dynamic results differ")
    if {row["clusterId"] for row in workflows} != set(selected_by_id):
        raise ValueError("workflow and pilot cluster frames differ")

    workflows_by_module: dict[str, list[dict[str, Any]]] = defaultdict(list)
    workflow_by_cluster = {}
    for workflow in workflows:
        workflows_by_module[workflow["source"]["sourceModule"]].append(workflow)
        workflow_by_cluster[workflow["clusterId"]] = workflow
    native_by_module_provider: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row in callsites:
        if row["tracePhase"] == "workflow" and row["callerModule"]:
            native_by_module_provider[(row["callerModule"], row["providerId"])].append(
                row["callsiteId"]
            )
    python_by_module_provider: dict[tuple[str, str], set[str]] = defaultdict(set)
    for result in results:
        for edge in result["pythonBoundaryCalls"]:
            provider = edge["providerId"]
            if provider:
                python_by_module_provider[(edge["caller"]["module"], provider)].add(
                    result["workflowId"]
                )

    clue_rows = []
    clue_ids_by_cluster: dict[str, list[str]] = defaultdict(list)
    for clue in clues:
        direct_workflows = workflows_by_module[clue["sourceModule"]]
        workflow_relation = "exact-source-module"
        if not direct_workflows:
            direct_workflows = [
                workflow_by_cluster[cluster_id]
                for cluster_id in clue["clusterIds"]
                if cluster_id in workflow_by_cluster
            ]
            workflow_relation = "reviewed-cluster-neighbor"
        direct_ids = sorted(row["workflowId"] for row in direct_workflows)
        direct_clusters = sorted(row["clusterId"] for row in direct_workflows)
        native_ids = sorted(
            set(native_by_module_provider[(clue["sourceModule"], clue["providerId"])])
        )
        python_ids = sorted(
            python_by_module_provider[(clue["sourceModule"], clue["providerId"])]
        )
        statuses = sorted(
            {result_by_id[row["workflowId"]]["status"] for row in direct_workflows}
        )
        if native_ids:
            disposition = "observed-module-native-boundary"
            disposition_class = "observed"
        elif python_ids:
            disposition = "observed-module-python-boundary"
            disposition_class = "observed"
        elif workflow_relation == "reviewed-cluster-neighbor":
            disposition = "unresolved-source-module-not-directly-exercised"
            disposition_class = "unresolved"
        elif "hard-timeout" in statuses:
            disposition = "unresolved-workflow-hard-timeout"
            disposition_class = "unresolved"
        elif direct_workflows:
            disposition = "unobserved-in-completed-workflow"
            disposition_class = "unobserved"
        else:
            disposition = "unresolved-no-direct-workflow"
            disposition_class = "unresolved"
        row = {
            **clue,
            "dynamicDisposition": disposition,
            "dynamicDispositionClass": disposition_class,
            "pilotWorkflowIds": direct_ids,
            "pilotClusterIds": direct_clusters,
            "pilotWorkflowRelation": workflow_relation,
            "workflowStatuses": statuses,
            "nativeCallsiteIds": native_ids,
            "pythonBoundaryWorkflowIds": python_ids,
            "exactStaticClueCallsiteObserved": False,
            "dynamicEvidenceAuthority": "module-provider-level-not-static-line-proof",
        }
        clue_rows.append(row)
        for cluster_id in direct_clusters:
            clue_ids_by_cluster[cluster_id].append(clue["clueId"])
    clue_rows.sort(key=lambda row: row["clueId"])
    if len(clue_rows) != len({row["clueId"] for row in clue_rows}):
        raise ValueError("static clue IDs are not unique")
    if any(not row["pilotWorkflowIds"] for row in clue_rows):
        raise ValueError("a selected static clue has no direct pilot workflow")

    native_by_workflow_provider: dict[str, Counter[str]] = defaultdict(Counter)
    native_functions_by_workflow_provider: dict[tuple[str, str], set[str]] = (
        defaultdict(set)
    )
    for row in callsites:
        if row["tracePhase"] != "workflow":
            continue
        native_by_workflow_provider[row["workflowId"]][row["providerId"]] += row[
            "count"
        ]
        native_functions_by_workflow_provider[
            (row["workflowId"], row["providerId"])
        ].add(row["nativeFunction"])
    process_by_workflow: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in processes:
        process_by_workflow[row["workflowId"]].append(row)

    assessment_rows = []
    for workflow in sorted(workflows, key=lambda row: row["clusterId"]):
        cluster_id = workflow["clusterId"]
        result = result_by_id[workflow["workflowId"]]
        selected = selected_by_id[cluster_id]
        provider_calls = native_by_workflow_provider[workflow["workflowId"]]
        statement_comparisons = Counter()
        for statement in result["statementResults"]:
            if statement["observedException"] is not None:
                statement_comparisons["not-compared-exception"] += 1
            elif statement["exactOutputHashMatch"]:
                statement_comparisons["exact-hash-match"] += 1
            else:
                statement_comparisons["exact-hash-mismatch"] += 1
        cluster_clues = [
            row for row in clue_rows if cluster_id in row["pilotClusterIds"]
        ]
        clue_dispositions = Counter(row["dynamicDisposition"] for row in cluster_clues)
        unresolved = []
        if result["status"] == "hard-timeout":
            unresolved.append("representative-workflow-hard-timeout")
        if statement_comparisons["exact-hash-mismatch"]:
            unresolved.append("raw-output-hash-needs-doctest-normalization-review")
        if cluster_clues:
            unresolved.append("static-clues-have-module-level-not-line-level-proof")
        for provider in sorted(provider_calls):
            unresolved.append(f"forbidden-{provider}-replacement-route-not-selected")
        if result["status"] == "hard-timeout":
            recommendation = "bounded-feasibility-candidate"
        elif provider_calls:
            recommendation = "provider-replacement-analysis-required"
        else:
            recommendation = "implementation-candidate"
        process_rows = process_by_workflow[workflow["workflowId"]]
        assessment_rows.append(
            {
                "schemaVersion": SCHEMA_VERSION,
                "assessmentContract": ASSESSMENT_CONTRACT,
                "clusterId": cluster_id,
                "portfolioId": selected["portfolioId"],
                "title": selected["title"],
                "selectionStratum": selected["selectionStratum"],
                "workflowId": workflow["workflowId"],
                "workflowStatus": result["status"],
                "workflowWallNanoseconds": result["wallNanoseconds"],
                "statementComparisons": dict(sorted(statement_comparisons.items())),
                "pythonBoundaryCalls": result["pythonBoundaryCallCount"],
                "nativeCallsByProvider": dict(sorted(provider_calls.items())),
                "nativeFunctionsByProvider": {
                    provider: sorted(
                        native_functions_by_workflow_provider[
                            (workflow["workflowId"], provider)
                        ]
                    )
                    for provider in sorted(provider_calls)
                },
                "processExecEvents": len(process_rows),
                "executables": sorted({row["executable"] for row in process_rows}),
                "staticClueIds": sorted(clue_ids_by_cluster[cluster_id]),
                "staticClueDispositions": dict(sorted(clue_dispositions.items())),
                "recommendedNextDisposition": recommendation,
                "finalDisposition": "pending",
                "typedUnresolved": unresolved,
                "forbiddenWholeCasRuntimeEligible": False,
                "evidenceAuthority": {
                    "sageOracle": "pinned-runtime-observation",
                    "nativeCallsites": "ELF-symbol-and-return-offset",
                    "staticClues": "module-provider-level-not-static-line-proof",
                    "sageJsCompatibility": "not-yet-established",
                },
            }
        )
    if len(assessment_rows) != 50:
        raise ValueError("cluster assessment frame is not exactly 50")

    clue_artifact, clue_bytes = artifact("pilot-clue-dispositions.jsonl.gz", clue_rows)
    callsite_artifact, callsite_bytes = artifact(
        "pilot-native-callsites.jsonl.gz", callsites
    )
    assessment_artifact, assessment_bytes = artifact(
        "pilot-cluster-assessments.jsonl.gz", assessment_rows
    )
    disposition_counts = Counter(row["dynamicDisposition"] for row in clue_rows)
    recommendation_counts = Counter(
        row["recommendedNextDisposition"] for row in assessment_rows
    )
    inputs = {
        name: receipt(root, path)
        for name, path in {
            "selection": selection_path,
            "workflowManifest": workflow_manifest_path,
            "workflows": workflows_path,
            "staticClues": clues_path,
            "traceManifest": trace_manifest_path,
            "workflowResults": workflow_results_path,
            "nativeCalls": native_path,
            "processEvents": process_path,
            "generator": generator_path,
        }.items()
    }
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "artifactKind": "sagejs-m2-pilot-dynamic-assessments",
        "assessmentContract": ASSESSMENT_CONTRACT,
        "target": selection["target"],
        "inputs": inputs,
        "counts": {
            "clusters": len(assessment_rows),
            "staticClues": len(clue_rows),
            "nativeCallsites": len(callsites),
            "clueDispositions": dict(sorted(disposition_counts.items())),
            "clusterRecommendations": dict(sorted(recommendation_counts.items())),
            "finalDispositionsPending": sum(
                row["finalDisposition"] == "pending" for row in assessment_rows
            ),
            "exactStaticClueCallsiteMatches": 0,
            "debugLineAuthoritativeCallsites": sum(
                row["debugLineAuthority"] for row in callsites
            ),
        },
        "gates": {
            "exactClusterFrame": len(assessment_rows) == 50,
            "exactStaticClueFrame": len(clue_rows) == 1540,
            "allStaticCluesDispositioned": all(
                row["dynamicDisposition"] != "pending" for row in clue_rows
            ),
            "allStaticCluesHaveDirectWorkflows": all(
                row["pilotWorkflowIds"] for row in clue_rows
            ),
            "noExactStaticLineObservationOverclaim": all(
                not row["exactStaticClueCallsiteObserved"] for row in clue_rows
            ),
            "allClusterFinalDispositionsRemainPending": all(
                row["finalDisposition"] == "pending" for row in assessment_rows
            ),
            "forbiddenWholeCasRuntimeRejected": all(
                not row["forbiddenWholeCasRuntimeEligible"] for row in assessment_rows
            ),
        },
        "artifacts": [clue_artifact, callsite_artifact, assessment_artifact],
    }
    outputs = {
        clue_artifact["name"]: clue_bytes,
        callsite_artifact["name"]: callsite_bytes,
        assessment_artifact["name"]: assessment_bytes,
        "manifest.json": (json.dumps(manifest, indent=2) + "\n").encode(),
    }
    return manifest, outputs


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[3]
    )
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument(
        "--output-directory",
        type=Path,
        default=Path(__file__).resolve().parent / "generated/assessments",
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    manifest, outputs = build(args)
    if args.check:
        for name, data in outputs.items():
            path = args.output_directory / name
            if not path.is_file() or path.read_bytes() != data:
                raise SystemExit(f"assessment artifact differs: {path}")
        print(f"M2 assessment frame is current: {args.output_directory}")
    else:
        write_outputs(args.output_directory, outputs)
        print(json.dumps(manifest["counts"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

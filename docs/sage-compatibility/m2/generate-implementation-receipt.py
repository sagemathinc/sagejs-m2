#!/usr/bin/env python3
"""Generate the fail-closed M2 Arrow implementation progress receipt."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
M2 = Path(__file__).resolve().parent
CLUSTER_ID = "clu-000876"
IMPLEMENTATION_COMMIT = "e8f5d5a6d6eadfff47ace94fca3c73e38a1089a8"
OUTPUT = M2 / "generated" / "implementations" / CLUSTER_ID / "receipt.json"
PLATFORM_CI = OUTPUT.parent / "platform-ci.json"
PLATFORM_CI_HEAD = "d8a53eee00453dc6a07875252539ff81e9a8ea54"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def read_jsonl_gzip(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def relative(path: Path) -> str:
    return path.resolve().relative_to(ROOT).as_posix()


def file_receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"path": relative(path), "bytes": len(data), "sha256": sha256(data)}


def git_bytes(path: str, commit: str = IMPLEMENTATION_COMMIT) -> bytes:
    process = subprocess.run(
        ["git", "show", f"{commit}:{path}"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
    )
    return process.stdout


def git_receipt(path: str, commit: str = IMPLEMENTATION_COMMIT) -> dict[str, Any]:
    data = git_bytes(path, commit)
    blob = subprocess.run(
        ["git", "rev-parse", f"{commit}:{path}"],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
    ).stdout.strip()
    return {
        "path": path,
        "bytes": len(data),
        "sha256": sha256(data),
        "gitCommit": commit,
        "gitBlob": blob,
    }


def exact_row(path: Path, key: str, value: str) -> dict[str, Any]:
    matches = [row for row in read_jsonl_gzip(path) if row.get(key) == value]
    if len(matches) != 1:
        raise ValueError(
            f"expected one {key}={value} row in {path}, got {len(matches)}"
        )
    return matches[0]


def verify_manifest_artifact(
    directory: Path, artifact: dict[str, Any]
) -> dict[str, Any]:
    path = directory / artifact["name"]
    compressed = path.read_bytes()
    decoded = gzip.decompress(compressed)
    expected = {
        "bytes": artifact["compressedBytes"],
        "sha256": artifact["compressedSha256"],
        "rows": artifact["rows"],
        "uncompressedBytes": artifact["uncompressedBytes"],
        "uncompressedSha256": artifact["uncompressedSha256"],
    }
    observed = {
        "bytes": len(compressed),
        "sha256": sha256(compressed),
        "rows": len(decoded.splitlines()),
        "uncompressedBytes": len(decoded),
        "uncompressedSha256": sha256(decoded),
    }
    if observed != expected:
        raise ValueError(f"manifest receipt mismatch for {path}")
    return {"path": relative(path), **observed}


def implementation_evidence(owner: str) -> list[str]:
    symbol = owner.removeprefix("sage.plot.arrow.")
    evidence = [f"src/baselib/graphics.py:{symbol}", "test/graphics.cjs:Arrow cluster"]
    if "render_on_subplot" in symbol:
        evidence.append("docs/sage-compatibility/m2/test-arrow-plotly-browser.cjs")
    return evidence


def oracle_evidence(owner: str) -> list[str]:
    symbol = owner.rsplit(".", 1)[-1]
    if symbol == "_allowed_options":
        return ["fixture:allowed-option names and descriptions"]
    if symbol == "_repr_":
        return ["fixture:primitive representation"]
    if symbol == "get_minmax_data":
        return ["fixture:minmax bounds"]
    if symbol in {"_plot3d_options", "plot3d"}:
        return ["fixture:3D promotion and thickness translation"]
    if symbol == "_render_on_subplot":
        return ["browser:rendered SVG direction and endpoint-tangent checks"]
    return ["fixture:constructor/path semantics", "focused-test:adversarial cases"]


def platform_ci_evidence() -> dict[str, Any]:
    evidence = read_json(PLATFORM_CI)
    expected_steps = {
        "Build current source",
        "Validate strict mathematical source",
        "Run the Arrow graphics integration test",
        "Reproduce the Arrow semantic figure frame",
    }
    expected_jobs = {
        "Arrow semantics (linux-x64)": "linux-x64",
        "Arrow semantics (windows-x64-native)": "windows-x64-native",
    }
    if evidence.get("schemaVersion") != 1:
        raise ValueError("platform CI receipt schema drifted")
    if evidence.get("artifactKind") != "sagejs-m2-platform-ci-receipt":
        raise ValueError("platform CI receipt kind drifted")
    if evidence.get("clusterId") != CLUSTER_ID:
        raise ValueError("platform CI receipt cluster drifted")
    if evidence.get("provider") != "github-actions":
        raise ValueError("platform CI provider drifted")
    if evidence.get("repository") != "sagemathinc/sagejs":
        raise ValueError("platform CI repository drifted")
    run = evidence.get("run", {})
    if (
        run.get("id") != 31949014450
        or run.get("headSha") != PLATFORM_CI_HEAD
        or run.get("headBranch") != "agent/sage-compatibility-m2-pilot"
        or run.get("name") != "M2 Arrow platform validation"
        or run.get("status") != "completed"
        or run.get("conclusion") != "success"
    ):
        raise ValueError("platform CI run is not the accepted completed run")
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", IMPLEMENTATION_COMMIT, PLATFORM_CI_HEAD],
        cwd=ROOT,
        check=True,
    )
    jobs = evidence.get("jobs", [])
    if {job.get("name") for job in jobs} != set(expected_jobs):
        raise ValueError("platform CI job set drifted")
    normalized_jobs = []
    for job in sorted(jobs, key=lambda value: value["name"]):
        if job.get("status") != "completed" or job.get("conclusion") != "success":
            raise ValueError(f"platform CI job did not pass: {job.get('name')}")
        steps = job.get("requiredSteps", [])
        if {step.get("name") for step in steps} != expected_steps:
            raise ValueError(f"platform CI step set drifted: {job['name']}")
        if any(
            step.get("status") != "completed" or step.get("conclusion") != "success"
            for step in steps
        ):
            raise ValueError(f"platform CI required step did not pass: {job['name']}")
        normalized_jobs.append(
            {
                "platform": expected_jobs[job["name"]],
                "name": job["name"],
                "jobId": job["id"],
                "jobUrl": job["url"],
                "conclusion": job["conclusion"],
                "requiredSteps": [step["name"] for step in steps],
            }
        )
    return {
        "status": "passed",
        "provider": "GitHub Actions",
        "requiredPlatforms": ["linux-x64", "windows-x64-native"],
        "receipt": file_receipt(PLATFORM_CI),
        "workflow": git_receipt(".github/workflows/m2-arrow.yml", PLATFORM_CI_HEAD),
        "runId": run["id"],
        "runUrl": run["url"],
        "headCommit": run["headSha"],
        "jobs": normalized_jobs,
    }


def build_receipt() -> dict[str, Any]:
    pilot_path = M2 / "pilot-selection.json"
    selection = read_json(pilot_path)
    clusters = [row for row in selection["clusters"] if row["clusterId"] == CLUSTER_ID]
    if len(clusters) != 1:
        raise ValueError("Arrow cluster is not uniquely selected")
    cluster = clusters[0]
    if cluster["operationCount"] != 15 or cluster["occurrenceCount"] != 65:
        raise ValueError(
            "Arrow cluster frame drifted from 15 operations / 65 occurrences"
        )

    workflow_path = M2 / "generated/workflows/pilot-workflows.jsonl.gz"
    trace_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    workflow = exact_row(workflow_path, "clusterId", CLUSTER_ID)
    trace = exact_row(trace_path, "clusterId", CLUSTER_ID)
    assessment = exact_row(assessment_path, "clusterId", CLUSTER_ID)
    selected_ids = workflow["selectedOperationIds"]
    if len(selected_ids) != 15 or len(set(selected_ids)) != 15:
        raise ValueError("workflow does not expose the exact 15-operation frame")
    if trace["workflowId"] != workflow["workflowId"] or trace["status"] != "passed":
        raise ValueError("Arrow Sage trace is not the passing selected workflow")
    if assessment["workflowId"] != workflow["workflowId"]:
        raise ValueError("assessment/workflow identity mismatch")
    if assessment["finalDisposition"] != "pending":
        raise ValueError(
            "source assessment is no longer pending; review receipt policy"
        )

    cluster_directory = ROOT / "docs/sage-compatibility/generated/sage-10.9/clusters"
    cluster_manifest_path = cluster_directory / "manifest.json"
    cluster_manifest = read_json(cluster_manifest_path)
    operation_artifacts = {
        item["name"]: item
        for item in cluster_manifest["artifacts"]
        if item["name"].startswith("canonical-operations-")
    }
    operations: dict[str, dict[str, Any]] = {}
    shard_receipts: list[dict[str, Any]] = []
    for name, artifact in sorted(operation_artifacts.items()):
        path = cluster_directory / name
        matching = [row for row in read_jsonl_gzip(path) if row["id"] in selected_ids]
        if not matching:
            continue
        shard_receipts.append(verify_manifest_artifact(cluster_directory, artifact))
        for operation in matching:
            if operation["id"] in operations:
                raise ValueError(f"duplicate selected operation {operation['id']}")
            operations[operation["id"]] = operation
    if set(operations) != set(selected_ids):
        raise ValueError("canonical operation shards do not cover the workflow frame")
    occurrence_count = sum(len(row["occurrenceIds"]) for row in operations.values())
    if occurrence_count != cluster["occurrenceCount"]:
        raise ValueError("canonical occurrence total disagrees with selected cluster")

    operation_coverage = []
    for operation_id in sorted(selected_ids):
        operation = operations[operation_id]
        owner = operation["owner"]
        operation_coverage.append(
            {
                "operationId": operation_id,
                "owner": owner,
                "occurrenceCount": len(operation["occurrenceIds"]),
                "implementationEvidence": implementation_evidence(owner),
                "oracleEvidence": oracle_evidence(owner),
            }
        )

    fixture_path = "docs/sage-compatibility/m2/fixtures/arrow-sage-10.9.json"
    fixture = json.loads(git_bytes(fixture_path))
    if fixture["clusterId"] != CLUSTER_ID:
        raise ValueError("oracle fixture cluster mismatch")
    expected_fact_hash = sha256(canonical_json(fixture["facts"]).encode())
    if fixture["factSha256"] != expected_fact_hash:
        raise ValueError("oracle fact hash mismatch")

    benchmark_paths = [
        "docs/sage-compatibility/m2/generated/implementations/clu-000876/m2-arrow-sagejs-benchmark.json",
        "docs/sage-compatibility/m2/generated/implementations/clu-000876/m2-arrow-sage-benchmark.json",
    ]
    for path in benchmark_paths:
        benchmark = json.loads(git_bytes(path))
        serialized = canonical_json(benchmark).lower()
        if "speedup" in serialized or '"ratio"' in serialized:
            raise ValueError(f"benchmark makes a forbidden timing comparison: {path}")
        if benchmark["clusterId"] != CLUSTER_ID:
            raise ValueError(f"benchmark cluster mismatch: {path}")

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-implementation-receipt",
        "cluster": {
            "clusterId": CLUSTER_ID,
            "portfolioId": cluster["portfolioId"],
            "title": cluster["title"],
            "module": cluster["modules"][0],
            "operationCount": cluster["operationCount"],
            "occurrenceCount": cluster["occurrenceCount"],
            "workflowId": workflow["workflowId"],
        },
        "progressDisposition": "implementation-partial-validation-pending",
        "finalDisposition": "pending",
        "compatibilityAccepted": False,
        "implementation": {
            "commit": IMPLEMENTATION_COMMIT,
            "sourceReceipts": [git_receipt("src/baselib/graphics.py")],
            "testReceipts": [git_receipt("test/graphics.cjs")],
        },
        "authorityInputs": {
            "pilotSelection": file_receipt(pilot_path),
            "clusterManifest": file_receipt(cluster_manifest_path),
            "canonicalOperationShards": shard_receipts,
            "workflowFrame": file_receipt(workflow_path),
            "traceFrame": file_receipt(trace_path),
            "assessmentFrame": file_receipt(assessment_path),
            "generator": file_receipt(Path(__file__)),
        },
        "operationCoverage": operation_coverage,
        "oracleEvidence": {
            "target": fixture["target"],
            "fixture": git_receipt(fixture_path),
            "factSha256": fixture["factSha256"],
            "captureTool": git_receipt(
                "docs/sage-compatibility/m2/capture-arrow-oracle.py"
            ),
            "test": git_receipt("docs/sage-compatibility/m2/test_arrow_oracle.py"),
        },
        "validationEvidence": [
            {
                "scope": "Sage.js focused Arrow semantics and adversarial cases",
                "command": "pnpm build && node --test test/graphics.cjs",
                "status": "passed",
                "authority": "checked-in-test",
            },
            {
                "scope": "pinned Sage fixture, benchmarks, and Plotly figure integrity",
                "command": "python3 -m unittest docs/sage-compatibility/m2/test_arrow_oracle.py",
                "status": "passed",
                "authority": "checked-in-test",
            },
            {
                "scope": "actual browser SVG arrow direction and shortening behavior",
                "command": "node docs/sage-compatibility/m2/test-arrow-plotly-browser.cjs",
                "status": "passed",
                "authority": "checked-in-test",
            },
            {
                "scope": "exact Sage 10.9 oracle recapture",
                "command": "/home/user/opt/sage-10.9/bin/python docs/sage-compatibility/m2/capture-arrow-oracle.py --output docs/sage-compatibility/m2/fixtures/arrow-sage-10.9.json --check",
                "status": "passed",
                "authority": "pinned-sage-oracle",
            },
        ],
        "benchmarkEvidence": {
            "comparisonPolicy": "non-comparable-observations",
            "speedRatioProduced": False,
            "reason": "Sage.js measures a warm persistent-kernel session.evaluate round trip; Sage 10.9 measures in-process construction and len. The timing boundaries do not support a speed ratio.",
            "sageJsObservation": git_receipt(benchmark_paths[0]),
            "sageObservation": git_receipt(benchmark_paths[1]),
            "sageJsDriver": git_receipt(
                "docs/sage-compatibility/m2/benchmark-arrow.cjs"
            ),
            "sageDriver": git_receipt(
                "docs/sage-compatibility/m2/benchmark-arrow-sage.py"
            ),
        },
        "resourceEvidence": {
            "status": "partial",
            "measurementScope": "Pinned Sage 10.9 representative-workflow trace only; benchmark artifacts separately identify the shared AMD EPYC host.",
            "sageWorkflowMaxRssKilobytes": trace["maxRssKilobytesAfter"],
            "implementationPeakMemoryBytes": None,
            "implementationDiskBytes": None,
            "caveat": "No isolated Sage.js peak-memory or incremental-disk measurement was captured, so this receipt makes no implementation resource requirement claim.",
        },
        "rendererBoundary": {
            "sageRenderer": "matplotlib FancyArrowPatch",
            "sageJsRenderer": "Plotly scatter lines+markers",
            "figureReceipt": git_receipt(
                "docs/sage-compatibility/m2/generated/implementations/clu-000876/arrow-sagejs-plotly.json"
            ),
            "captureTool": git_receipt(
                "docs/sage-compatibility/m2/capture-arrow-sagejs-figures.cjs"
            ),
            "browserTest": git_receipt(
                "docs/sage-compatibility/m2/test-arrow-plotly-browser.cjs"
            ),
            "openGaps": [
                {
                    "id": "plotly-arrowshorten-shaft",
                    "status": "open",
                    "description": "Plotly marker standoff moves arrowhead tips, but the scatter shaft remains unshortened instead of matching matplotlib shrinkA/shrinkB.",
                    "acceptanceImpact": "blocks-final-acceptance",
                },
                {
                    "id": "plotly-legend-color-rendering",
                    "status": "open",
                    "description": "legend_color is retained as semantic metadata but is not rendered as a distinct per-item legend-label color.",
                    "acceptanceImpact": "blocks-final-acceptance",
                },
                {
                    "id": "renderer-contract-boundary",
                    "status": "open",
                    "description": "_render_on_subplot targets Plotly add_trace rather than Sage's matplotlib add_patch boundary; equivalence is not established beyond checked SVG cases.",
                    "acceptanceImpact": "blocks-final-acceptance",
                },
            ],
        },
        "platformCi": platform_ci_evidence(),
        "gates": {
            "exactOperationFrame": True,
            "allOperationsMapped": True,
            "oracleFixtureBound": True,
            "implementationSourcesBound": True,
            "focusedValidationPassed": True,
            "benchmarkObservationsBound": True,
            "benchmarkTimingComparable": False,
            "rendererParityEstablished": False,
            "exactPlatformCiReceipt": True,
            "eligibleForFinalDisposition": False,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true")
    arguments = parser.parse_args()
    receipt = build_receipt()
    encoded = (json.dumps(receipt, ensure_ascii=False, indent=2) + "\n").encode()
    if arguments.check:
        if not arguments.output.exists() or arguments.output.read_bytes() != encoded:
            raise SystemExit(f"implementation receipt drift: {arguments.output}")
        return
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = arguments.output.with_suffix(arguments.output.suffix + ".tmp")
    temporary.write_bytes(encoded)
    temporary.replace(arguments.output)


if __name__ == "__main__":
    main()

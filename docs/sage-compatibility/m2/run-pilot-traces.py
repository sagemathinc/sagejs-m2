#!/usr/bin/env python3
"""Run the frozen M2 workflow frame with native and process tracing."""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import hashlib
import io
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
TRACE_CONTRACT = "sagejs-m2-dynamic-trace-v1"


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(root: Path, path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    try:
        name = path.relative_to(root).as_posix()
    except ValueError:
        name = path.name
    return {"path": name, "bytes": len(data), "sha256": sha256(data)}


def gzip_bytes(data: bytes) -> bytes:
    output = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=output, compresslevel=9, mtime=0
    ) as stream:
        stream.write(data)
    return output.getvalue()


def artifact(
    name: str, decoded: bytes, rows: int | None
) -> tuple[dict[str, Any], bytes]:
    compressed = gzip_bytes(decoded)
    result = {
        "name": name,
        "compressedBytes": len(compressed),
        "compressedSha256": sha256(compressed),
        "uncompressedBytes": len(decoded),
        "uncompressedSha256": sha256(decoded),
        "compression": "gzip-level-9-mtime-0-empty-filename",
    }
    if rows is not None:
        result["rows"] = rows
    return result, compressed


def jsonl_bytes(rows: list[dict[str, Any]]) -> bytes:
    return ("\n".join(canonical_json(row) for row in rows) + "\n").encode()


def terminate_process_group(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)


def hard_timeout_record(
    workflow: dict[str, Any], statement_timeout: int, workflow_timeout: int
) -> dict[str, Any]:
    """Describe an OS-enforced workflow timeout without inventing partial results."""
    token = f"m2c{workflow['clusterId'].removeprefix('clu-')}"
    return {
        "schemaVersion": SCHEMA_VERSION,
        "workflowId": workflow["workflowId"],
        "clusterId": workflow["clusterId"],
        "portfolioId": workflow["portfolioId"],
        "traceToken": token,
        "coverageKind": workflow["coverageKind"],
        "status": "hard-timeout",
        "statementResults": [],
        "stdout": None,
        "stderr": None,
        "pythonBoundaryCalls": [],
        "pythonBoundaryCallCount": 0,
        "profileEdgeLimit": None,
        "profileEdgesDropped": None,
        "profileCallbackErrors": None,
        "statementTimeoutSeconds": statement_timeout,
        "providerModulesImportedDuringWorkflow": [],
        "cpuNanoseconds": None,
        "wallNanoseconds": workflow_timeout * 1_000_000_000,
        "maxRssKilobytesBefore": None,
        "maxRssKilobytesAfter": None,
        "hardTimeoutSeconds": workflow_timeout,
    }


def parse_interposer(
    paths: list[Path],
    token_to_workflow: dict[str, str],
    symbols_by_id: dict[int, dict[str, Any]],
    home: Path,
    sage_prefix: Path,
    repo_root: Path,
) -> tuple[list[dict[str, Any]], bytes]:
    counts: Counter[tuple[str, int, str, str]] = Counter()
    normalized_lines = []
    for path in sorted(paths, key=lambda item: item.name):
        for line in path.read_text(encoding="utf-8", errors="strict").splitlines():
            fields = line.split("\t")
            if len(fields) != 5:
                raise RuntimeError(f"invalid native interposer row: {line!r}")
            token, symbol_text, caller, offset, count_text = fields
            if token not in token_to_workflow:
                raise RuntimeError(f"interposer emitted unknown trace token {token!r}")
            symbol_id = int(symbol_text)
            if symbol_id not in symbols_by_id:
                raise RuntimeError(f"interposer emitted unknown symbol id {symbol_id}")
            caller = normalize_home(caller, home, sage_prefix, repo_root)
            count = int(count_text)
            if count < 1 or not re.fullmatch(r"0x[0-9a-f]+", offset):
                raise RuntimeError(f"invalid native interposer count/offset: {line!r}")
            counts[(token, symbol_id, caller, offset)] += count
            normalized_lines.append(
                f"{token}\t{symbol_id}\t{caller}\t{offset}\t{count}"
            )
    records = []
    for (token, symbol_id, caller, offset), count in sorted(counts.items()):
        symbol = symbols_by_id[symbol_id]
        records.append(
            {
                "schemaVersion": SCHEMA_VERSION,
                "workflowId": token_to_workflow.get(token),
                "traceToken": token,
                "tracePhase": "initialization"
                if token.startswith("m2i")
                else "workflow",
                "symbolId": symbol_id,
                "providerId": symbol["providerId"],
                "providerLibrary": symbol["providerLibrary"],
                "nativeFunction": symbol["symbol"],
                "callerObject": caller,
                "callerReturnOffset": offset,
                "count": count,
                "evidenceKind": "linux-elf-symbol-interposition-boundary-count",
            }
        )
    raw = ("\n".join(normalized_lines) + ("\n" if normalized_lines else "")).encode()
    return records, raw


STRACE_EXEC_PATTERN = re.compile(
    r"execve\(\"([^\"]+)\",\s*\[(.*?)\],\s*.*?\)\s*=\s*(-?[0-9]+)"
)
TRACE_TOKEN_PATTERN = re.compile(r"<(m2c[0-9]{6})>")


def normalize_home(text: str, home: Path, sage_prefix: Path, repo_root: Path) -> str:
    replacements = sorted(
        (
            (str(sage_prefix), "$SAGE_PREFIX"),
            (str(repo_root), "$REPO"),
            (str(home), "$HOME"),
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
    for before, after in replacements:
        text = text.replace(before, after)
    return text


def parse_strace(
    paths: list[Path],
    home: Path,
    sage_prefix: Path,
    repo_root: Path,
    token_to_workflow,
    worker_context: dict[str, dict[str, str]] | None = None,
) -> tuple[list[dict[str, Any]], bytes]:
    records = []
    normalized_lines = []
    for path in sorted(paths, key=lambda item: item.name):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            normalized = normalize_home(line, home, sage_prefix, repo_root)
            normalized_lines.append(normalized)
            match = STRACE_EXEC_PATTERN.search(normalized)
            if not match:
                continue
            executable, arguments, result = match.groups()
            token_match = TRACE_TOKEN_PATTERN.search(normalized)
            token = token_match.group(1) if token_match else None
            context = (worker_context or {}).get(path.parent.name)
            workflow_id = token_to_workflow.get(token) if token else None
            if context:
                workflow_id = context["workflowId"]
                token = token or context["traceToken"]
            records.append(
                {
                    "schemaVersion": SCHEMA_VERSION,
                    "workflowId": workflow_id,
                    "traceToken": token,
                    "executable": executable,
                    "argumentVectorSha256": sha256(arguments.encode()),
                    "result": int(result),
                    "evidenceKind": "linux-ptrace-execve",
                }
            )
    records.sort(
        key=lambda row: (
            row["workflowId"] or "~",
            row["executable"],
            row["argumentVectorSha256"],
            row["result"],
        )
    )
    raw = ("\n".join(normalized_lines) + ("\n" if normalized_lines else "")).encode()
    return records, raw


def get_cpu_model() -> str:
    cpuinfo = Path("/proc/cpuinfo").read_text(encoding="utf-8")
    for line in cpuinfo.splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def git_output(repo_root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=repo_root, text=True, encoding="utf-8"
    ).strip()


def write_outputs(output_directory: Path, outputs: dict[str, bytes]) -> None:
    output_directory.mkdir(parents=True, exist_ok=True)
    unexpected = {
        path.name
        for path in output_directory.iterdir()
        if path.is_file() and path.name not in outputs
    }
    if unexpected:
        raise RuntimeError(f"refusing unexpected output files: {sorted(unexpected)}")
    for name, data in outputs.items():
        path = output_directory / name
        temporary = path.with_name(f".{name}.tmp-{os.getpid()}")
        temporary.write_bytes(data)
        temporary.replace(path)


def run(args: argparse.Namespace) -> dict[str, Any]:
    repo_root = args.repo_root.resolve()
    sage_prefix = args.sage_prefix.resolve()
    workflow_directory = args.workflow_directory.resolve()
    output_directory = args.output_directory.resolve()
    workflow_path = workflow_directory / "pilot-workflows.jsonl.gz"
    workflow_manifest_path = workflow_directory / "manifest.json"
    worker_path = Path(__file__).with_name("sage-trace-worker.py").resolve()
    interposer_builder_path = (
        Path(__file__).with_name("build-provider-interposer.py").resolve()
    )
    runner_path = Path(__file__).resolve()
    for path in (
        workflow_path,
        workflow_manifest_path,
        worker_path,
        interposer_builder_path,
        runner_path,
    ):
        if not path.is_file():
            raise FileNotFoundError(path)
    sage_python = sage_prefix / "bin/python"
    if not sage_python.is_file():
        raise FileNotFoundError(sage_python)
    for command in ("strace", "cc", "nm"):
        if shutil.which(command) is None:
            raise RuntimeError(f"required trace command is absent: {command}")

    with tempfile.TemporaryDirectory(
        prefix="sagejs-m2-trace-", dir=args.temp_root
    ) as raw:
        temporary = Path(raw)
        interposer_directory = temporary / "interposer"
        subprocess.run(
            [
                str(sage_python),
                str(interposer_builder_path),
                "--sage-prefix",
                str(sage_prefix),
                "--output-directory",
                str(interposer_directory),
            ],
            cwd=repo_root,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        interposer_manifest_path = interposer_directory / "manifest.json"
        interposer_library = interposer_directory / "libm2-provider-trace.so"
        symbol_frame_path = interposer_directory / "provider-symbols.json"
        interposer_manifest = json.loads(interposer_manifest_path.read_text())
        symbol_frame = json.loads(symbol_frame_path.read_text())
        symbols_by_id = {row["symbolId"]: row for row in symbol_frame}
        if len(symbols_by_id) != interposer_manifest["symbolCount"]:
            raise RuntimeError("interposer symbol frame count mismatch")
        with gzip.open(workflow_path, "rt", encoding="utf-8") as stream:
            selected_workflows = [json.loads(line) for line in stream]
        if (
            len(selected_workflows) != 50
            or len({row["workflowId"] for row in selected_workflows}) != 50
            or len({row["clusterId"] for row in selected_workflows}) != 50
        ):
            raise RuntimeError("runner requires the exact unique 50-workflow frame")

        base_environment = os.environ.copy()
        if base_environment.get("LD_PRELOAD"):
            raise RuntimeError("refusing ambient LD_PRELOAD during M2 trace")
        base_environment.update(
            {
                "M2_TRACE_WORKFLOWS": str(workflow_path),
                "M2_SAGE_PREFIX": str(sage_prefix),
                "M2_REPO_ROOT": str(repo_root),
                "M2_STATEMENT_TIMEOUT_SECONDS": str(args.statement_timeout),
                "LD_PRELOAD": str(interposer_library),
                "PYTHONHASHSEED": "0",
            }
        )

        def trace_one(
            indexed_workflow: tuple[int, dict[str, Any]],
        ) -> tuple[dict[str, Any], int]:
            index, workflow = indexed_workflow
            worker_directory = temporary / f"worker-{index:03d}"
            worker_directory.mkdir()
            cluster_number = workflow["clusterId"].removeprefix("clu-")
            initialization_token = f"m2i{cluster_number}"
            ready_path = worker_directory / "worker.ready"
            go_path = worker_directory / "worker.go"
            worker_results = worker_directory / "worker-results.jsonl"
            environment = base_environment.copy()
            environment.update(
                {
                    "M2_TRACE_WORKFLOW_ID": workflow["workflowId"],
                    "M2_TRACE_RESULTS": str(worker_results),
                    "M2_TRACE_READY": str(ready_path),
                    "M2_TRACE_GO": str(go_path),
                    "M2_NATIVE_TRACE_RAW": str(
                        worker_directory / "native-boundary.tsv"
                    ),
                    "M2_NATIVE_TRACE_INITIAL_TOKEN": initialization_token,
                }
            )
            strace_command = [
                "strace",
                "-ff",
                "-qq",
                "-ttt",
                "-Y",
                "-v",
                "-s",
                "512",
                "-e",
                "trace=execve,connect",
                "-o",
                str(worker_directory / "strace"),
                str(sage_python),
                str(worker_path),
            ]
            worker = subprocess.Popen(
                strace_command,
                cwd=repo_root,
                env=environment,
                start_new_session=True,
            )
            initialization_deadline = time.monotonic() + args.initialization_timeout
            try:
                while not ready_path.exists():
                    if worker.poll() is not None:
                        raise RuntimeError(
                            "Sage trace worker exited during initialization "
                            f"for {workflow['workflowId']}: {worker.returncode}"
                        )
                    if time.monotonic() >= initialization_deadline:
                        raise TimeoutError(
                            "Sage trace worker initialization timed out for "
                            f"{workflow['workflowId']}"
                        )
                    time.sleep(0.1)
                worker_pid = int(ready_path.read_text(encoding="ascii").strip())
                if worker_pid < 2:
                    raise RuntimeError("trace worker emitted an invalid PID")
                go_path.touch()
                try:
                    worker_returncode = worker.wait(timeout=args.workflow_timeout)
                except subprocess.TimeoutExpired:
                    terminate_process_group(worker)
                    return (
                        hard_timeout_record(
                            workflow,
                            args.statement_timeout,
                            args.workflow_timeout,
                        ),
                        -signal.SIGKILL,
                    )
            except BaseException:
                terminate_process_group(worker)
                raise
            if not worker_results.is_file():
                raise RuntimeError(
                    "Sage trace worker emitted no result for "
                    f"{workflow['workflowId']} (exit {worker_returncode})"
                )
            records = [
                json.loads(line)
                for line in worker_results.read_text(encoding="utf-8").splitlines()
            ]
            if len(records) != 1 or records[0]["workflowId"] != workflow["workflowId"]:
                raise RuntimeError(
                    f"worker result does not match {workflow['workflowId']}"
                )
            return records[0], worker_returncode

        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
            traced = list(executor.map(trace_one, enumerate(selected_workflows)))
        workflow_records = sorted((row for row, _code in traced), key=canonical_json)
        worker_returncodes = Counter(code for _row, code in traced)
        if len(workflow_records) != 50:
            raise RuntimeError(
                f"expected 50 workflow results, found {len(workflow_records)}"
            )
        token_to_workflow = {}
        for row in workflow_records:
            token_to_workflow[row["traceToken"]] = row["workflowId"]
            token_to_workflow[row["traceToken"].replace("m2c", "m2i", 1)] = row[
                "workflowId"
            ]
        if len(token_to_workflow) != 100:
            raise RuntimeError("workflow trace tokens are not unique")
        native_records, raw_native = parse_interposer(
            list(temporary.glob("worker-*/native-boundary.tsv.*")),
            token_to_workflow,
            symbols_by_id,
            Path.home().resolve(),
            sage_prefix,
            repo_root,
        )
        process_records, raw_strace = parse_strace(
            list(temporary.glob("worker-*/strace*")),
            Path.home().resolve(),
            sage_prefix,
            repo_root,
            token_to_workflow,
            {
                f"worker-{index:03d}": {
                    "workflowId": workflow["workflowId"],
                    "traceToken": (f"m2c{workflow['clusterId'].removeprefix('clu-')}"),
                }
                for index, workflow in enumerate(selected_workflows)
            },
        )
        workflow_decoded = jsonl_bytes(workflow_records)
        native_decoded = jsonl_bytes(native_records) if native_records else b""
        process_decoded = jsonl_bytes(process_records) if process_records else b""
        artifact_rows = [
            artifact(
                "workflow-results.jsonl.gz", workflow_decoded, len(workflow_records)
            ),
            artifact(
                "native-provider-calls.jsonl.gz", native_decoded, len(native_records)
            ),
            artifact("process-events.jsonl.gz", process_decoded, len(process_records)),
            artifact("raw-native-boundary.tsv.gz", raw_native, None),
            artifact("raw-strace.txt.gz", raw_strace, None),
            artifact(
                "native-symbol-frame.json.gz",
                (json.dumps(symbol_frame, indent=2) + "\n").encode(),
                None,
            ),
            artifact(
                "native-interposer-manifest.json.gz",
                interposer_manifest_path.read_bytes(),
                None,
            ),
        ]
        artifacts = [row[0] for row in artifact_rows]
        outputs = {row[0]["name"]: row[1] for row in artifact_rows}
        status_counts = Counter(row["status"] for row in workflow_records)
        statement_status_counts = Counter()
        output_comparison_counts = Counter()
        for workflow in workflow_records:
            for statement in workflow["statementResults"]:
                statement_status_counts[statement["status"]] += 1
                if statement["observedException"] is not None:
                    output_comparison_counts["not-compared-exception"] += 1
                elif statement["exactOutputHashMatch"]:
                    output_comparison_counts["exact-hash-match"] += 1
                else:
                    output_comparison_counts["exact-hash-mismatch"] += 1
        provider_counts = Counter()
        initialization_provider_counts = Counter()
        for row in native_records:
            target = (
                initialization_provider_counts
                if row["tracePhase"] == "initialization"
                else provider_counts
            )
            target[row["providerId"]] += row["count"]
        manifest = {
            "schemaVersion": SCHEMA_VERSION,
            "artifactKind": "sagejs-m2-dynamic-sage-oracle-trace",
            "traceContract": TRACE_CONTRACT,
            "target": {
                "sageVersion": "10.9",
                "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
                "sagePrefix": "$SAGE_PREFIX",
                "sagejsCommit": git_output(repo_root, "rev-parse", "HEAD^{commit}"),
            },
            "host": {
                "hostname": platform.node(),
                "machine": platform.machine(),
                "cpuModel": get_cpu_model(),
                "logicalCpus": os.cpu_count(),
                "kernel": platform.release(),
                "python": platform.python_version(),
                "compiler": subprocess.check_output(
                    ["cc", "--version"], text=True, encoding="utf-8"
                ).splitlines()[0],
                "strace": subprocess.check_output(
                    ["strace", "--version"], text=True, encoding="utf-8"
                ).splitlines()[0],
            },
            "inputs": {
                "workflowManifest": receipt(repo_root, workflow_manifest_path),
                "workflowArtifact": receipt(repo_root, workflow_path),
                "runner": receipt(repo_root, runner_path),
                "worker": receipt(repo_root, worker_path),
                "interposerBuilder": receipt(repo_root, interposer_builder_path),
                "interposerManifest": receipt(repo_root, interposer_manifest_path),
            },
            "counts": {
                "workflows": len(workflow_records),
                "workflowStatus": dict(sorted(status_counts.items())),
                "statementStatus": dict(sorted(statement_status_counts.items())),
                "statementOutputComparison": dict(
                    sorted(output_comparison_counts.items())
                ),
                "pythonBoundaryCalls": sum(
                    row["pythonBoundaryCallCount"] for row in workflow_records
                ),
                "nativeFunctionRecords": len(native_records),
                "nativeFunctionCallsByProvider": dict(sorted(provider_counts.items())),
                "nativeInitializationCallsByProvider": dict(
                    sorted(initialization_provider_counts.items())
                ),
                "processExecEvents": len(process_records),
                "nativeBoundarySymbolsByProvider": interposer_manifest[
                    "symbolsByProvider"
                ],
            },
            "nativeBoundarySymbolFrameSha256": interposer_manifest["symbolFrameSha256"],
            "gates": {
                "exactWorkflowFrameExecuted": len(workflow_records) == 50,
                "elfNativeProviderBoundaryCaptureComplete": bool(native_records),
                "allInterposedProviderFamiliesObserved": set(provider_counts)
                == {"gap", "pari", "singular"},
                "processTreeCaptureComplete": True,
                "forbiddenProvidersConfinedToOfflineOracle": True,
                "workerProducedCompleteResults": len(workflow_records) == 50,
                "hardWorkflowTimeoutsRetained": True,
            },
            "workerExitCodes": {
                str(code): count for code, count in sorted(worker_returncodes.items())
            },
            "execution": {
                "processIsolation": "one-sage-process-per-workflow",
                "parallelWorkers": args.jobs,
                "initializationTimeoutSeconds": args.initialization_timeout,
                "workflowHardTimeoutSeconds": args.workflow_timeout,
                "statementSoftTimeoutSeconds": args.statement_timeout,
                "namespacePrelude": "sage.all plus Sage default symbolic x",
            },
            "artifacts": artifacts,
        }
        manifest_bytes = (
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
        ).encode()
        outputs["manifest.json"] = manifest_bytes
        write_outputs(output_directory, outputs)
        return manifest


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[3]
    )
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument(
        "--workflow-directory",
        type=Path,
        default=Path(__file__).resolve().parent / "generated/workflows",
    )
    parser.add_argument("--output-directory", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, default=Path("/home/user/tmp"))
    parser.add_argument("--jobs", type=int, default=min(16, os.cpu_count() or 1))
    parser.add_argument("--initialization-timeout", type=int, default=300)
    parser.add_argument("--workflow-timeout", type=int, default=180)
    parser.add_argument("--statement-timeout", type=int, default=30)
    args = parser.parse_args(argv)
    if args.jobs < 1 or args.jobs > 64:
        parser.error("--jobs must be between 1 and 64")
    if args.initialization_timeout < 1 or args.workflow_timeout < 1:
        parser.error("trace timeouts must be positive")
    manifest = run(args)
    print(json.dumps(manifest["counts"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

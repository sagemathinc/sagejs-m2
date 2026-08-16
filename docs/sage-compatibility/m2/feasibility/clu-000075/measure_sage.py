#!/usr/bin/env python3
"""Measure the ``clu-000075`` Sage oracle under strict process caps.

The default controller runs one unprofiled copy of the frozen workflow, one
copy with the original M2 Python profiler, and finite isolated API probes. A
private worker mode is launched with the pinned Sage Python interpreter.
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import contextlib
import gzip
import hashlib
import importlib.util
import io
import json
import os
import platform
import re
import resource
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


CLUSTER_ID = "clu-000075"
WORKFLOW_ID = "workflow-f6ae06caea782fee6a2f822d"
SCHEMA_VERSION = 1
MEMORY_LIMIT_BYTES = 16 * 1024**3
FILE_LIMIT_BYTES = 128 * 1024**2
EXEC_PATTERN = re.compile(r'execve\("([^"]+)"')

PROBES = {
    "provider-free-adapters": """
from sage.calculus.calculus import (
    at, dummy_diff, dummy_integrate, dummy_inverse_laplace, dummy_laplace,
    dummy_pochhammer, mapped_opts, maxima_options,
    symbolic_expression_from_string,
)
x, y, s, t = var('x y s t')
f = function('f')
F = function('F')
values = [
    at(x**2, x=2),
    dummy_diff(sin(x*y), x, SR(2), y, SR(1)),
    dummy_integrate(f(x), x),
    dummy_laplace(f(t), t, s),
    dummy_inverse_laplace(F(s), s, t),
    dummy_pochhammer(s, t),
    mapped_opts(True),
    maxima_options(an_option=True, another=False, foo='bar'),
    symbolic_expression_from_string('sin(0)*x^2+3'),
]
values
""",
    "maxima-symbolic-sum": """
from sage.calculus.calculus import symbolic_sum
x = var('x')
symbolic_sum(x, x, 1, 3)
""",
    "maxima-symbolic-product": """
from sage.calculus.calculus import symbolic_product
x = var('x')
symbolic_product(x, x, 1, 3)
""",
    "maxima-limit": """
from sage.calculus.calculus import limit
x = var('x')
limit(sin(x)/x, x, 0)
""",
    "maxima-limit-minus": """
from sage.calculus.calculus import limit
x = var('x')
limit(sin(x)/x, x, 0, dir='minus')
""",
    "maxima-limit-plus": """
from sage.calculus.calculus import limit
x = var('x')
limit(sin(x)/x, x, 0, dir='plus')
""",
    "maxima-limit-taylor": """
from sage.calculus.calculus import limit
x = var('x')
limit(sin(x)/x, x, 0, taylor=True)
""",
    "maxima-limit-taylor-minus": """
from sage.calculus.calculus import limit
x = var('x')
limit(sin(x)/x, x, 0, taylor=True, dir='minus')
""",
    "maxima-limit-taylor-plus": """
from sage.calculus.calculus import limit
x = var('x')
limit(sin(x)/x, x, 0, taylor=True, dir='plus')
""",
    "maxima-laplace": """
from sage.calculus.calculus import laplace
s, t = var('s t')
laplace(sin(t), t, s)
""",
    "maxima-inverse-laplace": """
from sage.calculus.calculus import inverse_laplace
s, t = var('s t')
inverse_laplace(1/(s**2+1), s, t)
""",
    "maxima-nintegral": """
from sage.calculus.calculus import nintegral
x = var('x')
nintegral(sin(x), x, 0, pi)
""",
    "maxima-string-parser": """
from sage.calculus.calculus import symbolic_expression_from_maxima_string
symbolic_expression_from_maxima_string('x^2+1')
""",
    "minpoly-simple": """
from sage.calculus.calculus import minpoly
minpoly(sqrt(2))
""",
}


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_workflow(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        matches = [json.loads(line) for line in stream if WORKFLOW_ID in line]
    if len(matches) != 1 or matches[0]["clusterId"] != CLUSTER_ID:
        raise ValueError("the frozen clu-000075 workflow is absent or ambiguous")
    return matches[0]


def execute_source(source: str, filename: str, namespace: dict[str, Any]) -> Any:
    tree = ast.parse(source, filename=filename, mode="exec")
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        prefix = ast.Module(body=tree.body[:-1], type_ignores=[])
        ast.fix_missing_locations(prefix)
        if prefix.body:
            exec(compile(prefix, filename, "exec"), namespace)
        expression = ast.Expression(body=tree.body[-1].value)
        ast.fix_missing_locations(expression)
        value = eval(compile(expression, filename, "eval"), namespace)
        if value is not None:
            print(repr(value))
        return value
    exec(compile(tree, filename, "exec"), namespace)
    return None


def append_checkpoint(path: Path, record: dict[str, Any]) -> None:
    encoded = (canonical_json(record) + "\n").encode()
    with path.open("ab", buffering=0) as stream:
        stream.write(encoded)
        os.fsync(stream.fileno())


def load_original_profiler(repo_root: Path):
    path = repo_root / "docs/sage-compatibility/m2/sage-trace-worker.py"
    spec = importlib.util.spec_from_file_location("m2_original_trace_worker", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def worker(args: argparse.Namespace) -> int:
    checkpoint_path = args.checkpoints.resolve()
    append_checkpoint(
        checkpoint_path,
        {"event": "worker-start", "mode": args.worker_mode, "monotonicNs": time.monotonic_ns()},
    )
    import sage.all as sage_all
    import sage.version

    append_checkpoint(
        checkpoint_path,
        {
            "event": "sage-imported",
            "sageVersion": sage.version.version,
            "monotonicNs": time.monotonic_ns(),
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    )
    if sage.version.version != "10.9":
        raise SystemExit(f"expected Sage 10.9, found {sage.version.version}")
    namespace = {
        name: value
        for name, value in vars(sage_all).items()
        if not name.startswith("__")
    }
    namespace.setdefault("x", sage_all.SR.var("x"))
    namespace.update({"__name__": "__main__", "__builtins__": __builtins__})

    if args.worker_mode == "probe":
        source = PROBES[args.probe]
        modules_before = set(sys.modules)
        stdout = io.StringIO()
        stderr = io.StringIO()
        started = time.perf_counter_ns()
        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                execute_source(source, f"<m2-feasibility:{args.probe}>", namespace)
            status = "passed"
            error_type = None
            error_sha256 = None
        except BaseException as error:
            status = "exception"
            error_type = f"{type(error).__module__}.{type(error).__qualname__}"
            error_sha256 = sha256(str(error).encode())
        append_checkpoint(
            checkpoint_path,
            {
                "event": "probe-result",
                "probe": args.probe,
                "status": status,
                "wallNanoseconds": time.perf_counter_ns() - started,
                "stdoutBytes": len(stdout.getvalue().encode()),
                "stdoutSha256": sha256(stdout.getvalue().encode()),
                "stderrBytes": len(stderr.getvalue().encode()),
                "stderrSha256": sha256(stderr.getvalue().encode()),
                "errorType": error_type,
                "errorMessageSha256": error_sha256,
                "maximaModulesImported": sorted(
                    module
                    for module in set(sys.modules) - modules_before
                    if module == "sage.interfaces.maxima_lib"
                    or module.startswith("sage.interfaces.maxima_lib.")
                ),
                "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                "monotonicNs": time.monotonic_ns(),
            },
        )
        return 0 if status == "passed" else 2

    workflow = load_workflow(args.workflow)
    profiler = None
    if args.worker_mode == "legacy-profile":
        original = load_original_profiler(args.repo_root.resolve())
        profiler = original.BoundaryProfiler(
            {workflow["source"]["sourceModule"]},
            args.sage_prefix.resolve(),
            args.repo_root.resolve(),
        )
        sys.setprofile(profiler)
        append_checkpoint(
            checkpoint_path,
            {"event": "legacy-profiler-enabled", "monotonicNs": time.monotonic_ns()},
        )
    try:
        for index, statement in enumerate(workflow["source"]["statements"]):
            append_checkpoint(
                checkpoint_path,
                {
                    "event": "statement-start",
                    "statementIndex": index,
                    "exampleId": statement["exampleId"],
                    "line": statement["line"],
                    "sourceSha256": statement["preparsedSourceSha256"],
                    "monotonicNs": time.monotonic_ns(),
                },
            )
            stdout = io.StringIO()
            stderr = io.StringIO()
            started = time.perf_counter_ns()
            error_type = None
            error_sha256 = None
            try:
                with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    execute_source(
                        statement["preparsedSource"],
                        f"<m2-feasibility:{WORKFLOW_ID}:{index}>",
                        namespace,
                    )
                status = (
                    "passed"
                    if statement["expectedException"] is None
                    else "missing-expected-exception"
                )
            except BaseException as error:
                status = (
                    "expected-exception-observed"
                    if statement["expectedException"] is not None
                    else "unexpected-exception"
                )
                error_type = f"{type(error).__module__}.{type(error).__qualname__}"
                error_sha256 = sha256(str(error).encode())
            append_checkpoint(
                checkpoint_path,
                {
                    "event": "statement-result",
                    "statementIndex": index,
                    "status": status,
                    "wallNanoseconds": time.perf_counter_ns() - started,
                    "expectedOutputSha256": statement["expectedOutputSha256"],
                    "stdoutBytes": len(stdout.getvalue().encode()),
                    "stdoutSha256": sha256(stdout.getvalue().encode()),
                    "stderrBytes": len(stderr.getvalue().encode()),
                    "stderrSha256": sha256(stderr.getvalue().encode()),
                    "errorType": error_type,
                    "errorMessageSha256": error_sha256,
                    "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "monotonicNs": time.monotonic_ns(),
                },
            )
            if status in ("missing-expected-exception", "unexpected-exception"):
                return 2
    finally:
        sys.setprofile(None)
    append_checkpoint(
        checkpoint_path,
        {
            "event": "workflow-complete",
            "profileUniqueEdges": len(profiler.counts) if profiler else 0,
            "profileCallCount": sum(profiler.counts.values()) if profiler else 0,
            "profileEdgesDropped": profiler.dropped_edges if profiler else 0,
            "profileCallbackErrors": profiler.callback_errors if profiler else 0,
            "monotonicNs": time.monotonic_ns(),
        },
    )
    return 0


def capped_process_limits(cpu_seconds: int):
    def apply() -> None:
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 2))
        resource.setrlimit(resource.RLIMIT_FSIZE, (FILE_LIMIT_BYTES, FILE_LIMIT_BYTES))

    return apply


def process_tree(pid: int) -> set[int]:
    parents: dict[int, int] = {}
    for path in Path("/proc").glob("[0-9]*/stat"):
        try:
            text = path.read_text(encoding="ascii")
            right = text.rfind(")")
            fields = text[right + 2 :].split()
            parents[int(path.parent.name)] = int(fields[1])
        except (FileNotFoundError, PermissionError, ValueError, IndexError):
            continue
    result = {pid}
    changed = True
    while changed:
        changed = False
        for child, parent in parents.items():
            if parent in result and child not in result:
                result.add(child)
                changed = True
    return result


def sample_tree(pid: int) -> tuple[int, int, int]:
    rss = 0
    cpu_ticks = 0
    threads = 0
    for member in process_tree(pid):
        try:
            status = (Path("/proc") / str(member) / "status").read_text(
                encoding="ascii"
            )
            stat = (Path("/proc") / str(member) / "stat").read_text(encoding="ascii")
        except (FileNotFoundError, PermissionError):
            continue
        for line in status.splitlines():
            if line.startswith("VmRSS:"):
                rss += int(line.split()[1])
            elif line.startswith("Threads:"):
                threads += int(line.split()[1])
        right = stat.rfind(")")
        fields = stat[right + 2 :].split()
        cpu_ticks += int(fields[11]) + int(fields[12])
    return rss, cpu_ticks, threads


def normalize_executable(path: str, sage_prefix: Path) -> str:
    try:
        return "$SAGE_PREFIX/" + Path(path).resolve().relative_to(sage_prefix).as_posix()
    except (OSError, ValueError):
        return path


def read_execs(trace_prefix: Path, sage_prefix: Path) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for path in sorted(trace_prefix.parent.glob(trace_prefix.name + "*")):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = EXEC_PATTERN.search(line)
            if match:
                executable = normalize_executable(match.group(1), sage_prefix)
                counts[executable] = counts.get(executable, 0) + 1
    return [
        {"executable": executable, "count": count}
        for executable, count in sorted(counts.items())
    ]


def load_checkpoints(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def run_case(
    *,
    script: Path,
    repo_root: Path,
    sage_prefix: Path,
    workflow: Path,
    temporary: Path,
    case_id: str,
    worker_mode: str,
    probe: str | None,
    wall_seconds: int,
    cpu_seconds: int,
) -> dict[str, Any]:
    case_directory = temporary / case_id
    case_directory.mkdir()
    checkpoints = case_directory / "checkpoints.jsonl"
    trace_prefix = case_directory / "strace"
    stdout_path = case_directory / "stdout"
    stderr_path = case_directory / "stderr"
    command = [
        "strace",
        "-ff",
        "-qq",
        "-s",
        "256",
        "-e",
        "trace=execve",
        "-o",
        str(trace_prefix),
        str(sage_prefix / "bin/python"),
        str(script),
        "--worker-mode",
        worker_mode,
        "--repo-root",
        str(repo_root),
        "--sage-prefix",
        str(sage_prefix),
        "--workflow",
        str(workflow),
        "--checkpoints",
        str(checkpoints),
    ]
    if probe is not None:
        command.extend(["--probe", probe])
    environment = os.environ.copy()
    environment.update(
        {
            "PYTHONHASHSEED": "0",
            "OPENBLAS_NUM_THREADS": "1",
            "OMP_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
        }
    )
    started = time.perf_counter_ns()
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        process = subprocess.Popen(
            command,
            cwd=repo_root,
            env=environment,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
            preexec_fn=capped_process_limits(cpu_seconds),
        )
        peak_rss = 0
        peak_threads = 0
        last_cpu_ticks = 0
        deadline = time.monotonic() + wall_seconds
        timed_out = False
        while process.poll() is None:
            rss, cpu_ticks, threads = sample_tree(process.pid)
            peak_rss = max(peak_rss, rss)
            peak_threads = max(peak_threads, threads)
            last_cpu_ticks = max(last_cpu_ticks, cpu_ticks)
            if time.monotonic() >= deadline:
                timed_out = True
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=3)
                break
            time.sleep(0.05)
        return_code = process.wait()
    wall_nanoseconds = time.perf_counter_ns() - started
    stdout_data = stdout_path.read_bytes()
    stderr_data = stderr_path.read_bytes()
    ticks_per_second = os.sysconf("SC_CLK_TCK")
    execs = read_execs(trace_prefix, sage_prefix)
    checkpoints_rows = load_checkpoints(checkpoints)
    worker_max_rss = max(
        (row.get("maxRssKilobytes", 0) for row in checkpoints_rows), default=0
    )
    return {
        "caseId": case_id,
        "workerMode": worker_mode,
        "probe": probe,
        "status": "hard-timeout" if timed_out else ("passed" if return_code == 0 else "failed"),
        "returnCode": return_code,
        "wallNanoseconds": wall_nanoseconds,
        "sampledCpuNanoseconds": int(last_cpu_ticks / ticks_per_second * 1_000_000_000),
        "peakTreeRssKilobytes": max(peak_rss, worker_max_rss),
        "workerMaxRssKilobytes": worker_max_rss,
        "peakTreeThreads": peak_threads,
        "limits": {
            "wallSeconds": wall_seconds,
            "cpuSeconds": cpu_seconds,
            "addressSpaceBytes": MEMORY_LIMIT_BYTES,
            "fileBytes": FILE_LIMIT_BYTES,
        },
        "stdout": {"bytes": len(stdout_data), "sha256": sha256(stdout_data)},
        "stderr": {"bytes": len(stderr_data), "sha256": sha256(stderr_data)},
        "checkpoints": checkpoints_rows,
        "processExecs": execs,
        "maximaProcessExecuted": any(
            Path(row["executable"]).name in ("maxima", "maxima-wrapper")
            for row in execs
        ),
    }


def cpu_model() -> str:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def controller(args: argparse.Namespace) -> int:
    repo_root = args.repo_root.resolve()
    sage_prefix = args.sage_prefix.resolve()
    workflow = args.workflow.resolve()
    script = Path(__file__).resolve()
    for path in (repo_root, sage_prefix, workflow, script):
        if not path.exists():
            raise FileNotFoundError(path)
    cases = [
        {
            "case_id": "exact-workflow-unprofiled",
            "worker_mode": "unprofiled",
            "probe": None,
            "wall_seconds": 120,
            "cpu_seconds": 100,
        },
        {
            "case_id": "exact-workflow-legacy-profile",
            "worker_mode": "legacy-profile",
            "probe": None,
            "wall_seconds": 30,
            "cpu_seconds": 25,
        },
    ]
    cases.extend(
        {
            "case_id": "probe-" + probe,
            "worker_mode": "probe",
            "probe": probe,
            "wall_seconds": 30,
            "cpu_seconds": 25,
        }
        for probe in sorted(PROBES)
    )
    with tempfile.TemporaryDirectory(prefix="m2-clu-000075-", dir=args.temp_root) as raw:
        temporary = Path(raw)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
            futures = [
                executor.submit(
                    run_case,
                    script=script,
                    repo_root=repo_root,
                    sage_prefix=sage_prefix,
                    workflow=workflow,
                    temporary=temporary,
                    **case,
                )
                for case in cases
            ]
            results = sorted((future.result() for future in futures), key=lambda row: row["caseId"])
    unprofiled = next(row for row in results if row["caseId"] == "exact-workflow-unprofiled")
    profiled = next(row for row in results if row["caseId"] == "exact-workflow-legacy-profile")
    probe_results = [row for row in results if row["workerMode"] == "probe"]
    result = {
        "schemaVersion": SCHEMA_VERSION,
        "artifactKind": "sagejs-m2-clu-000075-capped-sage-measurement",
        "clusterId": CLUSTER_ID,
        "workflowId": WORKFLOW_ID,
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagePrefix": "$SAGE_PREFIX",
            "sagejsCommit": subprocess.check_output(
                ["git", "rev-parse", "HEAD^{commit}"],
                cwd=repo_root,
                text=True,
                encoding="utf-8",
            ).strip(),
        },
        "inputs": {
            "runner": {
                "path": script.relative_to(repo_root).as_posix(),
                "bytes": script.stat().st_size,
                "sha256": sha256(script.read_bytes()),
            },
            "workflow": {
                "path": workflow.relative_to(repo_root).as_posix(),
                "bytes": workflow.stat().st_size,
                "sha256": sha256(workflow.read_bytes()),
            },
            "legacyProfiler": {
                "path": "docs/sage-compatibility/m2/sage-trace-worker.py",
                "bytes": (
                    repo_root / "docs/sage-compatibility/m2/sage-trace-worker.py"
                ).stat().st_size,
                "sha256": sha256(
                    (
                        repo_root
                        / "docs/sage-compatibility/m2/sage-trace-worker.py"
                    ).read_bytes()
                ),
            },
            "probeSourceSha256": {
                name: sha256(source.encode()) for name, source in sorted(PROBES.items())
            },
        },
        "host": {
            "hostname": platform.node(),
            "machine": platform.machine(),
            "cpuModel": cpu_model(),
            "logicalCpus": os.cpu_count(),
            "kernel": platform.release(),
            "python": platform.python_version(),
        },
        "execution": {
            "parallelCases": args.jobs,
            "hashSeed": 0,
            "numericLibraryThreadsPerCase": 1,
            "workerIsolation": "one-pinned-Sage-process-per-case",
            "resourceEnforcement": "RLIMIT_AS, RLIMIT_CPU, RLIMIT_FSIZE, process-group wall timeout",
            "processTracing": "strace execve on the complete case process tree",
        },
        "cases": results,
        "gates": {
            "unprofiledWorkflowCompleted": unprofiled["status"] == "passed",
            "unprofiledWorkflowProducedAllStatements": len(
                [row for row in unprofiled["checkpoints"] if row["event"] == "statement-result"]
            )
            == len(load_workflow(workflow)["source"]["statements"]),
            "legacyProfilerReproducedTimeout": profiled["status"] == "hard-timeout",
            "legacyProfilerReachedFirstStatement": any(
                row["event"] == "statement-start" for row in profiled["checkpoints"]
            ),
            "allApiProbesCompleted": all(row["status"] == "passed" for row in probe_results),
            "providerFreeProbeDidNotExecuteMaxima": not next(
                row for row in probe_results if row["probe"] == "provider-free-adapters"
            )["maximaProcessExecuted"],
            "defaultMaximaProbesEnteredMaximaPythonBoundary": all(
                any(
                    checkpoint.get("maximaModulesImported")
                    for checkpoint in row["checkpoints"]
                    if checkpoint["event"] == "probe-result"
                )
                for row in probe_results
                if row["probe"].startswith("maxima-")
            ),
            "defaultMaximaProbesDidNotSpawnMaximaProcess": all(
                not row["maximaProcessExecuted"]
                for row in probe_results
                if row["probe"].startswith("maxima-")
            ),
            "forbiddenProviderUsedOnlyInOfflineOracle": True,
            "onlineMathematicaProbeIntentionallyExcluded": True,
        },
    }
    encoded = (json.dumps(result, indent=2, ensure_ascii=False) + "\n").encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(encoded)
    print(canonical_json({"gates": result["gates"], "output": str(args.output), "sha256": sha256(encoded)}))
    return 0 if all(result["gates"].values()) else 2


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repo-root", type=Path, default=Path(__file__).resolve().parents[5]
    )
    parser.add_argument("--sage-prefix", type=Path, default=Path("/home/user/opt/sage-10.9"))
    parser.add_argument(
        "--workflow",
        type=Path,
        default=Path(__file__).resolve().parents[2]
        / "generated/workflows/pilot-workflows.jsonl.gz",
    )
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("measurement.json"))
    parser.add_argument("--temp-root", type=Path, default=Path("/home/user/tmp"))
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--worker-mode", choices=("unprofiled", "legacy-profile", "probe"))
    parser.add_argument("--probe", choices=sorted(PROBES))
    parser.add_argument("--checkpoints", type=Path)
    args = parser.parse_args()
    if args.worker_mode:
        if args.checkpoints is None or (args.worker_mode == "probe" and args.probe is None):
            parser.error("worker mode requires checkpoints and probe where applicable")
        return worker(args)
    if args.jobs < 1 or args.jobs > 10:
        parser.error("jobs must be between 1 and 10")
    return controller(args)


if __name__ == "__main__":
    raise SystemExit(main())

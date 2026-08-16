#!/usr/bin/env python3
"""Execute the frozen M2 workflows inside the pinned Sage oracle."""

from __future__ import annotations

import ast
import contextlib
import ctypes
import gzip
import hashlib
import io
import json
import os
import resource
import signal
import sys
import time
import traceback
from collections import Counter
from pathlib import Path
from types import FrameType
from typing import Any


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
PROVIDER_PREFIXES = {
    "pari": ("cypari2", "sage.libs.pari", "sage.interfaces.gp"),
    "singular": ("sage.libs.singular", "sage.interfaces.singular"),
    "gap": (
        "sage.libs.gap",
        "sage.interfaces.gap",
        "sage.interfaces.gap_workspace",
        "sage.groups.libgap",
    ),
    "maxima": (
        "sage.interfaces.maxima",
        "sage.interfaces.maxima_abstract",
        "sage.interfaces.maxima_lib",
    ),
}
MAX_PROFILE_EDGES = 20_000
DEFAULT_STATEMENT_TIMEOUT_SECONDS = 30
_TRACE_CONTROL = None


class StatementTimeout(TimeoutError):
    """A representative statement exceeded its calibrated trace bound."""


def _statement_timeout(_signum: int, _frame: FrameType | None) -> None:
    raise StatementTimeout("representative statement exceeded its trace time bound")


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_path(path: str, sage_prefix: Path, repo_root: Path) -> str:
    resolved = Path(path)
    try:
        return "$SAGE_PREFIX/" + resolved.resolve().relative_to(sage_prefix).as_posix()
    except (OSError, ValueError):
        pass
    try:
        return "$REPO/" + resolved.resolve().relative_to(repo_root).as_posix()
    except (OSError, ValueError):
        pass
    if path.startswith("<") and path.endswith(">"):
        return path
    return f"$EXTERNAL/{resolved.name}"


def provider_for_module(module: str | None) -> str | None:
    if not module:
        return None
    for provider, prefixes in PROVIDER_PREFIXES.items():
        if any(
            module == prefix or module.startswith(f"{prefix}.") for prefix in prefixes
        ):
            return provider
    return None


def frame_identity(
    frame: FrameType, sage_prefix: Path, repo_root: Path
) -> dict[str, Any]:
    module = frame.f_globals.get("__name__")
    return {
        "module": module if isinstance(module, str) else None,
        "function": frame.f_code.co_qualname,
        "path": normalize_path(frame.f_code.co_filename, sage_prefix, repo_root),
        "line": frame.f_code.co_firstlineno,
    }


class BoundaryProfiler:
    def __init__(self, selected_modules: set[str], sage_prefix: Path, repo_root: Path):
        self.selected_modules = selected_modules
        self.sage_prefix = sage_prefix
        self.repo_root = repo_root
        self.counts: Counter[str] = Counter()
        self.dropped_edges = 0
        self.callback_errors = 0

    def _selected(self, module: str | None) -> bool:
        return bool(
            module
            and any(
                module == selected or module.startswith(f"{selected}.")
                for selected in self.selected_modules
            )
        )

    def __call__(self, frame: FrameType, event: str, arg: Any):
        try:
            if event == "call":
                callee = frame_identity(frame, self.sage_prefix, self.repo_root)
                caller = (
                    frame_identity(frame.f_back, self.sage_prefix, self.repo_root)
                    if frame.f_back is not None
                    else None
                )
                callee_provider = provider_for_module(callee["module"])
                caller_provider = provider_for_module(
                    caller["module"] if caller else None
                )
                if not (
                    callee_provider
                    or caller_provider
                    or self._selected(callee["module"])
                ):
                    return self
                edge = {
                    "event": "python-call",
                    "providerId": callee_provider or caller_provider,
                    "caller": caller,
                    "callee": callee,
                }
            elif event == "c_call":
                module = getattr(arg, "__module__", None)
                provider = provider_for_module(module)
                if not provider:
                    return self
                edge = {
                    "event": "python-c-call",
                    "providerId": provider,
                    "caller": frame_identity(frame, self.sage_prefix, self.repo_root),
                    "callee": {
                        "module": module,
                        "function": getattr(
                            arg,
                            "__qualname__",
                            getattr(arg, "__name__", type(arg).__name__),
                        ),
                        "path": None,
                        "line": None,
                    },
                }
            else:
                return self
            key = canonical_json(edge)
            if key in self.counts or len(self.counts) < MAX_PROFILE_EDGES:
                self.counts[key] += 1
            else:
                self.dropped_edges += 1
        except Exception:
            self.callback_errors += 1
        return self

    def records(self) -> list[dict[str, Any]]:
        result = []
        for serialized, count in sorted(self.counts.items()):
            record = json.loads(serialized)
            record["count"] = count
            result.append(record)
        return result


def set_thread_name(name: str) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    pr_set_name = 15
    encoded = name.encode("ascii")[:15]
    result = libc.prctl(pr_set_name, ctypes.c_char_p(encoded), 0, 0, 0)
    if result != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def set_native_trace_token(token: str) -> None:
    global _TRACE_CONTROL
    if _TRACE_CONTROL is None:
        control = ctypes.CDLL(None)
        setter = control.m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        _TRACE_CONTROL = setter
    _TRACE_CONTROL(token.encode("ascii"))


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


def hash_capture(stream: io.StringIO) -> dict[str, Any]:
    data = stream.getvalue().encode()
    return {"bytes": len(data), "sha256": sha256(data)}


def execute_workflow(
    workflow: dict[str, Any],
    sage_all: Any,
    sage_prefix: Path,
    repo_root: Path,
    statement_timeout_seconds: int,
) -> dict[str, Any]:
    token = f"m2c{workflow['clusterId'].removeprefix('clu-')}"
    set_thread_name(token)
    set_native_trace_token(token)
    namespace = {
        name: value
        for name, value in vars(sage_all).items()
        if not name.startswith("__")
    }
    namespace.setdefault("x", sage_all.SR.var("x"))
    namespace.update({"__name__": "__main__", "__builtins__": __builtins__})
    selected_modules = set(filter(None, [workflow["source"]["sourceModule"]]))
    profiler = BoundaryProfiler(selected_modules, sage_prefix, repo_root)
    stdout = io.StringIO()
    stderr = io.StringIO()
    statement_results = []
    status = "passed"
    started_wall = time.perf_counter_ns()
    started_cpu = time.process_time_ns()
    before_rusage = resource.getrusage(resource.RUSAGE_SELF)
    modules_before = set(sys.modules)
    sys.setprofile(profiler)
    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            for index, statement in enumerate(workflow["source"]["statements"]):
                observed_exception = None
                statement_status = "passed"
                statement_started = time.perf_counter_ns()
                stdout_start = stdout.tell()
                stderr_start = stderr.tell()
                try:
                    signal.setitimer(signal.ITIMER_REAL, statement_timeout_seconds)
                    execute_source(
                        statement["preparsedSource"],
                        f"<m2:{workflow['workflowId']}:{index}>",
                        namespace,
                    )
                    if statement["expectedException"] is not None:
                        statement_status = "missing-expected-exception"
                        status = "failed"
                except BaseException as error:
                    observed_exception = {
                        "type": f"{type(error).__module__}.{type(error).__qualname__}",
                        "messageSha256": sha256(str(error).encode()),
                        "tracebackSha256": sha256(
                            "".join(traceback.format_exception(error)).encode()
                        ),
                    }
                    if statement["expectedException"] is None:
                        statement_status = "unexpected-exception"
                        status = "failed"
                    else:
                        statement_status = "expected-exception-observed"
                finally:
                    signal.setitimer(signal.ITIMER_REAL, 0)
                observed_stdout = stdout.getvalue()[stdout_start:].encode()
                observed_stderr = stderr.getvalue()[stderr_start:].encode()
                expected_output_sha256 = statement["expectedOutputSha256"]
                statement_results.append(
                    {
                        "statementIndex": index,
                        "exampleId": statement["exampleId"],
                        "status": statement_status,
                        "wallNanoseconds": time.perf_counter_ns() - statement_started,
                        "observedException": observed_exception,
                        "expectedOutputSha256": expected_output_sha256,
                        "observedOutput": {
                            "bytes": len(observed_stdout),
                            "sha256": sha256(observed_stdout),
                        },
                        "observedStderr": {
                            "bytes": len(observed_stderr),
                            "sha256": sha256(observed_stderr),
                        },
                        "exactOutputHashMatch": (
                            observed_exception is None
                            and sha256(observed_stdout) == expected_output_sha256
                        ),
                    }
                )
                if status == "failed":
                    break
    finally:
        sys.setprofile(None)
    after_rusage = resource.getrusage(resource.RUSAGE_SELF)
    imported_modules = sorted(set(sys.modules) - modules_before)
    provider_imports = [
        module for module in imported_modules if provider_for_module(module) is not None
    ]
    return {
        "schemaVersion": 1,
        "workflowId": workflow["workflowId"],
        "clusterId": workflow["clusterId"],
        "portfolioId": workflow["portfolioId"],
        "traceToken": token,
        "coverageKind": workflow["coverageKind"],
        "status": status,
        "statementResults": statement_results,
        "stdout": hash_capture(stdout),
        "stderr": hash_capture(stderr),
        "pythonBoundaryCalls": profiler.records(),
        "pythonBoundaryCallCount": sum(profiler.counts.values()),
        "profileEdgeLimit": MAX_PROFILE_EDGES,
        "profileEdgesDropped": profiler.dropped_edges,
        "profileCallbackErrors": profiler.callback_errors,
        "statementTimeoutSeconds": statement_timeout_seconds,
        "providerModulesImportedDuringWorkflow": provider_imports,
        "cpuNanoseconds": time.process_time_ns() - started_cpu,
        "wallNanoseconds": time.perf_counter_ns() - started_wall,
        "maxRssKilobytesBefore": before_rusage.ru_maxrss,
        "maxRssKilobytesAfter": after_rusage.ru_maxrss,
    }


def wait_for_go(ready_path: Path, go_path: Path, timeout_seconds: float) -> None:
    temporary = ready_path.with_name(f".{ready_path.name}.tmp-{os.getpid()}")
    temporary.write_text(f"{os.getpid()}\n", encoding="ascii")
    temporary.replace(ready_path)
    deadline = time.monotonic() + timeout_seconds
    while not go_path.exists():
        if time.monotonic() >= deadline:
            raise TimeoutError("timed out waiting for native tracer readiness")
        time.sleep(0.05)


def load_workflows(path: Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        workflows = [json.loads(line) for line in stream]
    if len(workflows) != 50 or len({row["workflowId"] for row in workflows}) != 50:
        raise ValueError("trace worker requires the exact 50-workflow frame")
    return workflows


def main() -> int:
    workflow_path = Path(os.environ["M2_TRACE_WORKFLOWS"]).resolve()
    output_path = Path(os.environ["M2_TRACE_RESULTS"]).resolve()
    ready_path = Path(os.environ["M2_TRACE_READY"]).resolve()
    go_path = Path(os.environ["M2_TRACE_GO"]).resolve()
    sage_prefix = Path(os.environ["M2_SAGE_PREFIX"]).resolve()
    repo_root = Path(os.environ["M2_REPO_ROOT"]).resolve()
    if (
        not workflow_path.is_file()
        or not sage_prefix.is_dir()
        or not repo_root.is_dir()
    ):
        raise SystemExit("invalid M2 trace worker paths")

    workflows = load_workflows(workflow_path)
    workflow_id = os.environ.get("M2_TRACE_WORKFLOW_ID")
    if workflow_id:
        workflows = [row for row in workflows if row["workflowId"] == workflow_id]
        if len(workflows) != 1:
            raise SystemExit(f"unknown or duplicate M2 workflow ID: {workflow_id}")
    import sage.all as sage_all
    import sage.version

    if sage.version.version != "10.9":
        raise SystemExit(f"expected Sage 10.9, found {sage.version.version}")
    statement_timeout_seconds = int(
        os.environ.get(
            "M2_STATEMENT_TIMEOUT_SECONDS", str(DEFAULT_STATEMENT_TIMEOUT_SECONDS)
        )
    )
    if statement_timeout_seconds < 1 or statement_timeout_seconds > 600:
        raise SystemExit("M2 statement timeout must be between 1 and 600 seconds")
    signal.signal(signal.SIGALRM, _statement_timeout)
    wait_for_go(ready_path, go_path, 300)
    records = [
        execute_workflow(
            workflow,
            sage_all,
            sage_prefix,
            repo_root,
            statement_timeout_seconds,
        )
        for workflow in workflows
    ]
    set_thread_name("m2-trace-done")
    encoded = ("\n".join(canonical_json(row) for row in records) + "\n").encode()
    temporary = output_path.with_name(f".{output_path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(encoded)
    temporary.replace(output_path)
    return 0 if all(row["status"] == "passed" for row in records) else 2


if __name__ == "__main__":
    raise SystemExit(main())

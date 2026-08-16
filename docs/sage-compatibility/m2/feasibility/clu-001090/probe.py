#!/usr/bin/env python3
"""Replay this cluster's workflow with bounded profiler controls in Sage 10.9."""

from __future__ import annotations

import argparse
import ast
import gzip
import hashlib
import importlib.util
import io
import json
import resource
import sys
import time
from collections import Counter
from pathlib import Path


PROVIDER_PREFIXES = (
    "cypari2",
    "sage.libs.pari",
    "sage.interfaces.gp",
    "sage.libs.singular",
    "sage.interfaces.singular",
    "sage.libs.gap",
    "sage.interfaces.gap",
    "sage.interfaces.gap_workspace",
    "sage.groups.libgap",
    "sage.interfaces.maxima",
    "sage.interfaces.maxima_abstract",
    "sage.interfaces.maxima_lib",
)


def is_provider_module(module):
    return isinstance(module, str) and any(
        module == prefix or module.startswith(prefix + ".")
        for prefix in PROVIDER_PREFIXES
    )


def emit(value):
    print(
        json.dumps(value, sort_keys=True, separators=(",", ":")),
        file=sys.__stdout__,
        flush=True,
    )


def execute(source, filename, namespace):
    tree = ast.parse(source, filename=filename, mode="exec")
    capture = io.StringIO()
    original = sys.stdout
    sys.stdout = capture
    try:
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
        else:
            exec(compile(tree, filename, "exec"), namespace)
    finally:
        sys.stdout = original
    return capture.getvalue().encode()


class CountOnly:
    def __init__(self, selected):
        self.selected = selected
        self.events = Counter()
        self.selected_calls = 0
        self.provider_calls = 0

    def __call__(self, frame, event, arg):
        self.events[event] += 1
        if event == "call":
            module = frame.f_globals.get("__name__")
            if isinstance(module, str) and (
                module == self.selected or module.startswith(self.selected + ".")
            ):
                self.selected_calls += 1
        elif event == "c_call" and is_provider_module(getattr(arg, "__module__", None)):
            self.provider_calls += 1
        return self


class BoundaryControl:
    def __init__(self, boundary, prefiltered):
        self.boundary = boundary
        self.prefiltered = prefiltered
        self.events = 0
        self.started = time.perf_counter_ns()

    def __call__(self, frame, event, arg):
        self.events += 1
        if self.events % 50_000 == 0:
            emit(
                {
                    "kind": "profile-progress",
                    "events": self.events,
                    "wallNanoseconds": time.perf_counter_ns() - self.started,
                    "recordedEdgeKinds": len(self.boundary.counts),
                    "callbackErrors": self.boundary.callback_errors,
                }
            )
        if self.prefiltered:
            if event == "call":
                callee = frame.f_globals.get("__name__")
                caller = (
                    frame.f_back.f_globals.get("__name__") if frame.f_back else None
                )
                if not (
                    self.boundary._selected(callee)
                    or self.boundary.provider_for_module(callee)
                    or self.boundary.provider_for_module(caller)
                ):
                    return self
            elif event == "c_call":
                if not self.boundary.provider_for_module(
                    getattr(arg, "__module__", None)
                ):
                    return self
            else:
                return self
        return self.boundary(frame, event, arg)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        choices=("baseline", "count-only", "current", "prefiltered"),
        required=True,
    )
    args = parser.parse_args()
    directory = Path(__file__).resolve().parent
    cluster_id = directory.name
    repo_root = directory.parents[4]
    workflow_path = (
        repo_root
        / "docs/sage-compatibility/m2/generated/workflows/pilot-workflows.jsonl.gz"
    )
    with gzip.open(workflow_path, "rt", encoding="utf-8") as stream:
        workflows = [json.loads(line) for line in stream if cluster_id in line]
    if len(workflows) != 1:
        raise SystemExit("frozen workflow not found")
    workflow = workflows[0]
    import sage.all as sage_all
    import sage.version

    if sage.version.version != "10.9":
        raise SystemExit(f"expected Sage 10.9, found {sage.version.version}")
    namespace = {
        name: value
        for name, value in vars(sage_all).items()
        if not name.startswith("__")
    }
    namespace.setdefault("x", sage_all.SR.var("x"))
    namespace.update({"__name__": "__main__", "__builtins__": __builtins__})
    emit(
        {
            "kind": "probe-start",
            "clusterId": cluster_id,
            "mode": args.mode,
            "workflowId": workflow["workflowId"],
            "workflowArtifactSha256": hashlib.sha256(
                workflow_path.read_bytes()
            ).hexdigest(),
        }
    )
    profiler = None
    if args.mode == "count-only":
        profiler = CountOnly(workflow["source"]["sourceModule"])
    elif args.mode in {"current", "prefiltered"}:
        worker_path = repo_root / "docs/sage-compatibility/m2/sage-trace-worker.py"
        spec = importlib.util.spec_from_file_location("m2_worker_probe", worker_path)
        worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(worker)
        boundary = worker.BoundaryProfiler(
            {workflow["source"]["sourceModule"]}, Path(sys.prefix), repo_root
        )
        boundary.provider_for_module = worker.provider_for_module
        profiler = BoundaryControl(boundary, args.mode == "prefiltered")
    started = time.perf_counter_ns()
    if profiler:
        sys.setprofile(profiler)
    try:
        for index, statement in enumerate(workflow["source"]["statements"]):
            statement_started = time.perf_counter_ns()
            output = execute(
                statement["preparsedSource"],
                f"<m2-feasibility:{workflow['workflowId']}:{index}>",
                namespace,
            )
            emit(
                {
                    "kind": "statement-complete",
                    "statementIndex": index,
                    "wallNanoseconds": time.perf_counter_ns() - statement_started,
                    "observedOutputSha256": hashlib.sha256(output).hexdigest(),
                    "expectedOutputSha256": statement["expectedOutputSha256"],
                }
            )
    finally:
        if profiler:
            sys.setprofile(None)
    profile = {}
    if isinstance(profiler, CountOnly):
        profile = {
            "events": dict(profiler.events),
            "selectedCalls": profiler.selected_calls,
            "providerCalls": profiler.provider_calls,
        }
    elif profiler:
        profile = {
            "events": profiler.events,
            "recordedCalls": sum(profiler.boundary.counts.values()),
            "recordedEdgeKinds": len(profiler.boundary.counts),
            "providerRecords": [
                row
                for row in profiler.boundary.records()
                if row["providerId"] is not None
            ],
            "callbackErrors": profiler.boundary.callback_errors,
        }
    emit(
        {
            "kind": "probe-complete",
            "clusterId": cluster_id,
            "mode": args.mode,
            "wallNanoseconds": time.perf_counter_ns() - started,
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "profile": profile,
        }
    )


if __name__ == "__main__":
    main()

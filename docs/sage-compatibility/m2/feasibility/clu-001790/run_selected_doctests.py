#!/usr/bin/env python3
"""Replay exactly the frozen selected doctest groups under Sage 10.9."""

from __future__ import annotations

import argparse
import ctypes
import doctest
import hashlib
import importlib
import json
import os
import platform
import resource
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from sage.doctest.parsing import SageOutputChecker
from sage.doctest.control import DocTestDefaults
from sage.doctest.forker import SageDocTestRunner, init_sage
from sage.version import version as sage_version
import sage.all_cmdline as sage_all_cmdline


CLUSTER_ID = "clu-001790"
MODULE_BY_PATH = {
    "src/sage/schemes/toric/chow_group.py": "sage.schemes.toric.chow_group",
    "src/sage/schemes/toric/divisor.py": "sage.schemes.toric.divisor",
    "src/sage/schemes/toric/ideal.py": "sage.schemes.toric.ideal",
    "src/sage/schemes/toric/morphism.py": "sage.schemes.toric.morphism",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def capture(oracle_path: Path) -> dict[str, Any]:
    init_sage()
    trace_token()
    oracle = json.loads(oracle_path.read_text())
    if oracle["clusterId"] != CLUSTER_ID or len(oracle["selectedExamples"]) != 108:
        raise ValueError("wrong or incomplete oracle")
    groups: dict[tuple[str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in oracle["selectedExamples"]:
        key = (row["path"], row["groupStartLine"], row["canonicalDoctestName"])
        groups[key].append(row)
    results = []
    total_attempted = 0
    total_failed = 0
    option_flags = doctest.ELLIPSIS | doctest.NORMALIZE_WHITESPACE
    for (path, group_start, canonical_name), rows in sorted(groups.items()):
        rows.sort(key=lambda row: row["line"])
        module_name = MODULE_BY_PATH[path]
        module = importlib.import_module(module_name)
        namespace = sage_all_cmdline.__dict__.copy()
        namespace.update(module.__dict__)
        examples = [
            doctest.Example(
                source=row["preparsedSource"],
                want=row["want"],
                exc_msg=row["expectedException"],
                lineno=row["line"] - 1,
                options={int(key): value for key, value in row["options"].items()},
            )
            for row in rows
        ]
        test = doctest.DocTest(
            examples,
            namespace,
            canonical_name,
            module.__file__ or path,
            group_start - 1,
            None,
        )
        output = []
        runner = SageDocTestRunner(
            SageOutputChecker(),
            verbose=False,
            sage_options=DocTestDefaults(),
            optionflags=option_flags,
        )
        wall0 = time.perf_counter_ns()
        cpu0 = time.process_time_ns()
        result = runner.run(test, out=output.append, clear_globs=True)
        total_attempted += result.attempted
        total_failed += result.failed
        results.append(
            {
                "canonicalDoctestName": canonical_name,
                "path": path,
                "groupStartLine": group_start,
                "occurrenceIds": [row["occurrenceId"] for row in rows],
                "operationIds": sorted({row["operationId"] for row in rows}),
                "attempted": result.attempted,
                "failed": result.failed,
                "failureOutput": "".join(output),
                "wallNanoseconds": time.perf_counter_ns() - wall0,
                "cpuNanoseconds": time.process_time_ns() - cpu0,
            }
        )
    usage = resource.getrusage(resource.RUSAGE_SELF)
    gates = {
        "oracleFrameAccepted": all(oracle["gates"].values())
        and oracle["caseContract"]["selectedOccurrenceCount"] == 108
        and oracle["caseContract"]["selectedOperationCount"] == 17,
        "all108OccurrencesAttempted": total_attempted == 108,
        "all17OperationsCovered": len({op for row in results for op in row["operationIds"]}) == 17,
        "allSelectedGroupsPassed": total_failed == 0,
        "allOccurrenceIdsExact": {
            occurrence for row in results for occurrence in row["occurrenceIds"]
        }
        == {row["occurrenceId"] for row in oracle["selectedExamples"]},
    }
    if not all(gates.values()):
        raise RuntimeError({"gates": gates, "results": results})
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-exact-selected-doctest-execution",
        "clusterId": CLUSTER_ID,
        "runtime": {
            "sageVersion": sage_version,
            "pythonVersion": platform.python_version(),
            "executable": sys.executable,
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "inputs": {
            "runnerSha256": sha256(Path(__file__)),
            "oracleSha256": sha256(oracle_path),
        },
        "executionContract": {
            "namespace": "A fresh imported Sage source-module namespace per frozen group.",
            "comparison": "SageOutputChecker with ellipsis and normalized whitespace.",
            "groupCount": len(results),
            "selectedOccurrenceCount": total_attempted,
            "selectedOperationCount": 17,
            "timingsAreInformational": True,
        },
        "groups": results,
        "resources": {"maxRssKilobytes": usage.ru_maxrss},
        "gates": gates,
    }


def semantic_view(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "clusterId": value["clusterId"],
        "inputs": value["inputs"],
        "executionContract": value["executionContract"],
        "groups": [
            {
                "canonicalDoctestName": row["canonicalDoctestName"],
                "path": row["path"],
                "groupStartLine": row["groupStartLine"],
                "occurrenceIds": row["occurrenceIds"],
                "operationIds": row["operationIds"],
                "attempted": row["attempted"],
                "failed": row["failed"],
                "failureOutput": row["failureOutput"],
            }
            for row in value["groups"]
        ],
        "gates": value["gates"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--oracle", type=Path, default=Path(__file__).with_name("sage-10.9-oracle.json"))
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("selected-doctest-execution.json")
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    observed = capture(args.oracle.resolve())
    if args.check:
        expected = json.loads(args.output.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise SystemExit("selected doctest execution drift")
        return 0
    args.output.write_text(json.dumps(observed, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

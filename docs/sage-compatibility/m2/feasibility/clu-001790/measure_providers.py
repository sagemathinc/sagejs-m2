#!/usr/bin/env python3
"""Measure native and process providers for the exact 108-example replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any


CLUSTER_ID = "clu-001790"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(value: str, prefix: Path) -> str:
    try:
        return "$SAGE_PREFIX/" + Path(value).resolve().relative_to(prefix).as_posix()
    except (OSError, ValueError):
        return "$EXTERNAL/" + Path(value).name


def parse_execs(path: Path, prefix: Path) -> Counter[str]:
    result: Counter[str] = Counter()
    pattern = re.compile(r'execve\("([^"]+)"')
    for line in path.read_text(errors="replace").splitlines():
        match = pattern.search(line)
        if match:
            result[normalize(match.group(1), prefix)] += 1
    return result


def semantic_view(receipt: dict[str, Any]) -> dict[str, Any]:
    return {
        "clusterId": receipt["clusterId"],
        "executionContract": receipt["executionContract"],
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
            for row in receipt["groups"]
        ],
        "gates": receipt["gates"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    parser.add_argument("--interposer-builder", type=Path, required=True)
    parser.add_argument("--probe", type=Path, default=Path(__file__).with_name("run_selected_doctests.py"))
    parser.add_argument("--oracle", type=Path, default=Path(__file__).with_name("sage-10.9-oracle.json"))
    parser.add_argument(
        "--expected-execution",
        type=Path,
        default=Path(__file__).with_name("selected-doctest-execution.json"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prefix = args.sage_prefix.resolve()
    builder = args.interposer_builder.resolve()
    probe = args.probe.resolve()
    oracle = args.oracle.resolve()
    expected = json.loads(args.expected_execution.read_text())
    args.temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clu-001790-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [
                str(prefix / "bin/python"),
                str(builder),
                "--sage-prefix",
                str(prefix),
                "--output-directory",
                str(interposer),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        manifest = json.loads((interposer / "manifest.json").read_text())
        symbols = {
            row["symbolId"]: row
            for row in json.loads((interposer / "provider-symbols.json").read_text())
        }
        raw = temporary / "native.tsv"
        observed_path = temporary / "selected.json"
        process_log = temporary / "execve.log"
        baseline_process_log = temporary / "baseline-execve.log"
        baseline_source = (
            "import sage.all_cmdline; "
            "from sage.doctest.forker import init_sage; "
            "init_sage()"
        )
        baseline_process = subprocess.run(
            [
                "strace",
                "-f",
                "-qq",
                "-e",
                "trace=execve",
                "-o",
                str(baseline_process_log),
                str(prefix / "bin/python"),
                "-c",
                baseline_source,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
            check=False,
        )
        if baseline_process.returncode:
            raise RuntimeError(baseline_process.stderr.decode(errors="replace")[-8000:])
        token = "selected-toric-protocol"
        process = subprocess.run(
            [
                "strace",
                "-f",
                "-qq",
                "-e",
                "trace=execve",
                "-o",
                str(process_log),
                str(prefix / "bin/python"),
                str(probe),
                "--oracle",
                str(oracle),
                "--output",
                str(observed_path),
            ],
            env={
                **os.environ,
                "LD_PRELOAD": str(interposer / "libm2-provider-trace.so"),
                "M2_NATIVE_TRACE_RAW": str(raw),
                "M2_NATIVE_TRACE_INITIAL_TOKEN": "initialization",
                "M2_FEASIBILITY_TRACE_TOKEN": token,
                "PYTHONHASHSEED": "0",
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=180,
            check=False,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.decode(errors="replace")[-8000:])
        observed = json.loads(observed_path.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise RuntimeError("provider trace changed exact selected semantics")
        calls = {"initialization": Counter(), "selected": Counter()}
        functions: Counter[tuple[str, str]] = Counter()
        callsites: Counter[tuple[str, str, str, str]] = Counter()
        for path in sorted(temporary.glob("native.tsv.*")):
            for line in path.read_text().splitlines():
                case_token, symbol_id, caller, offset, count_text = line.split("\t")
                symbol = symbols[int(symbol_id)]
                phase = "selected" if case_token == token else "initialization"
                count = int(count_text)
                provider = symbol["providerId"]
                calls[phase][provider] += count
                if phase == "selected":
                    function = symbol["symbol"]
                    functions[(provider, function)] += count
                    callsites[(provider, function, normalize(caller, prefix), offset)] += count
        process_executions = parse_execs(process_log, prefix)
        baseline_process_executions = parse_execs(baseline_process_log, prefix)
        selected_additional_process_executions = process_executions - baseline_process_executions
        value = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-focused-provider-receipt",
            "clusterId": CLUSTER_ID,
            "target": {"sageVersion": "10.9", "machine": manifest["architecture"]},
            "inputs": {
                "runnerSha256": sha256(Path(__file__).resolve()),
                "probeSha256": sha256(probe),
                "oracleSha256": sha256(oracle),
                "expectedExecutionSha256": sha256(args.expected_execution),
                "interposerBuilderSha256": sha256(builder),
            },
            "collector": {
                "architecture": manifest["architecture"],
                "symbolCount": manifest["symbolCount"],
                "symbolsByProvider": manifest["symbolsByProvider"],
                "symbolFrameSha256": manifest["symbolFrameSha256"],
                "coveredNativeProviders": sorted(manifest["symbolsByProvider"]),
                "processExecCollector": "strace -f -e trace=execve",
                "zeroSemantics": (
                    "Omitted covered native providers have zero interposed selected-group calls. "
                    "Python and libraries outside the generated native-symbol frame are not claimed."
                ),
            },
            "initializationProviderCalls": dict(sorted(calls["initialization"].items())),
            "selectedProviderCalls": dict(sorted(calls["selected"].items())),
            "selectedNativeFunctions": [
                {"providerId": provider, "function": function, "count": count}
                for (provider, function), count in sorted(functions.items())
            ],
            "selectedNativeCallsites": [
                {
                    "providerId": provider,
                    "function": function,
                    "callerObject": caller,
                    "callerReturnOffset": offset,
                    "count": count,
                }
                for (provider, function, caller, offset), count in sorted(callsites.items())
            ],
            "processExecutions": dict(sorted(process_executions.items())),
            "initializationBaselineProcessExecutions": dict(sorted(baseline_process_executions.items())),
            "selectedAdditionalProcessExecutions": dict(sorted(selected_additional_process_executions.items())),
            "processPhaseQualification": (
                "Process events cannot carry the interposer's in-process token. The additional-process "
                "frame subtracts an independently traced init_sage baseline; it is bounded evidence, not "
                "a callsite-level proof for each selected example."
            ),
            "exactSelectedSemanticsMatched": True,
            "status": "passed",
        }
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

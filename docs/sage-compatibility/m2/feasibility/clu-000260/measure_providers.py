#!/usr/bin/env python3
"""Measure focused native and process providers for the selected oracle."""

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


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha256(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def semantic_view(receipt: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {
            "operationId": case["operationId"],
            "method": case["method"],
            "source": case["source"],
            "outcome": case["outcome"],
        }
        for case in receipt["cases"]
    ]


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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    parser.add_argument("--interposer-builder", type=Path, required=True)
    parser.add_argument("--probe", type=Path, default=Path(__file__).with_name("capture_sage_10_9.py"))
    parser.add_argument("--expected-oracle", type=Path, default=Path(__file__).with_name("sage-10.9-oracle.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    prefix = args.sage_prefix.resolve()
    builder = args.interposer_builder.resolve()
    probe = args.probe.resolve()
    expected = json.loads(args.expected_oracle.read_text())
    args.temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clu-000260-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [str(prefix / "bin/python"), str(builder), "--sage-prefix", str(prefix), "--output-directory", str(interposer)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        manifest = json.loads((interposer / "manifest.json").read_text())
        symbols = {
            row["symbolId"]: row
            for row in json.loads((interposer / "provider-symbols.json").read_text())
        }
        raw = temporary / "native.tsv"
        oracle = temporary / "oracle.json"
        process_log = temporary / "execve.log"
        token = "expression-ops"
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
                "--output",
                str(oracle),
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
            timeout=120,
            check=False,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.decode(errors="replace")[-4000:])
        observed = json.loads(oracle.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise RuntimeError("focused provider run changed semantic oracle outcomes")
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
        value = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-focused-provider-receipt",
            "clusterId": "clu-000260",
            "target": {"sageVersion": "10.9", "machine": manifest["architecture"]},
            "inputs": {
                "runnerSha256": sha256(Path(__file__).resolve()),
                "probeSha256": sha256(probe),
                "expectedOracleSha256": sha256(args.expected_oracle),
                "semanticOracleSha256": canonical_sha256(semantic_view(expected)),
                "interposerBuilderSha256": sha256(builder),
            },
            "collector": {
                "architecture": manifest["architecture"],
                "symbolCount": manifest["symbolCount"],
                "symbolsByProvider": manifest["symbolsByProvider"],
                "symbolFrameSha256": manifest["symbolFrameSha256"],
                "coveredNativeProviders": sorted(manifest["symbolsByProvider"]),
                "uncoveredNativeProviders": ["pynac-ginac", "scipy"],
                "processExecCollector": "strace -f -e trace=execve",
                "zeroSemantics": "Omitted covered native providers have zero interposed selected-case calls. Pynac/GiNaC and Python-level providers are outside the native symbol frame; execve events are reported separately.",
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
            "processExecutions": dict(sorted(parse_execs(process_log, prefix).items())),
            "semanticOracleMatched": True,
            "status": "passed",
        }
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

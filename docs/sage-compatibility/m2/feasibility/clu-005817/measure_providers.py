#!/usr/bin/env python3
"""Measure focused native provider crossings for the full selected oracle."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(value: str, prefix: Path) -> str:
    try:
        return "$SAGE_PREFIX/" + Path(value).resolve().relative_to(prefix).as_posix()
    except (OSError, ValueError):
        return "$EXTERNAL/" + Path(value).name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo_root.resolve()
    prefix = args.sage_prefix.resolve()
    runner = Path(__file__).resolve()
    probe = runner.with_name("capture_sage_10_9.py")
    builder = repo / "docs/sage-compatibility/m2/build-provider-interposer.py"
    args.temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clu-005817-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [str(prefix / "bin/python"), str(builder), "--sage-prefix", str(prefix), "--output-directory", str(interposer)],
            check=True,
            cwd=repo,
            stdout=subprocess.DEVNULL,
        )
        manifest = json.loads((interposer / "manifest.json").read_text())
        symbols = {
            row["symbolId"]: row
            for row in json.loads((interposer / "provider-symbols.json").read_text())
        }
        raw = temporary / "native.tsv"
        oracle = temporary / "oracle.json"
        token = "graph-generators"
        process = subprocess.run(
            [str(prefix / "bin/python"), str(probe), str(oracle)],
            cwd=repo,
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
            timeout=60,
            check=False,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.decode(errors="replace")[-4000:])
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
            "clusterId": "clu-005817",
            "target": {"sageVersion": "10.9", "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},
            "inputs": {
                "runnerSha256": sha256(runner),
                "probeSha256": sha256(probe),
                "interposerBuilderSha256": sha256(builder),
            },
            "collector": {
                "architecture": manifest["architecture"],
                "symbolCount": manifest["symbolCount"],
                "symbolsByProvider": manifest["symbolsByProvider"],
                "symbolFrameSha256": manifest["symbolFrameSha256"],
                "coveredProviders": sorted(manifest["symbolsByProvider"]),
                "uncoveredProviders": ["maxima", "scipy"],
                "zeroSemantics": "Omitted covered providers have zero interposed selected-case calls; Python-level SciPy and Maxima are outside this collector.",
            },
            "initializationProviderCalls": dict(sorted(calls["initialization"].items())),
            "selectedProviderCalls": dict(sorted(calls["selected"].items())),
            "selectedNativeFunctions": [
                {"providerId": provider, "function": function, "count": count}
                for (provider, function), count in sorted(functions.items())
            ],
            "selectedNativeCallsites": [
                {"providerId": provider, "function": function, "callerObject": caller, "callerReturnOffset": offset, "count": count}
                for (provider, function, caller, offset), count in sorted(callsites.items())
            ],
            "oracleSha256": sha256(oracle),
            "status": "passed",
        }
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

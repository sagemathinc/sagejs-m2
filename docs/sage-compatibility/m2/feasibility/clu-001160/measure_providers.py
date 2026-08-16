#!/usr/bin/env python3
"""Measure focused native provider crossings with the shared ELF collector."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any


FORBIDDEN = {"gap", "maxima", "pari", "singular"}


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
    with tempfile.TemporaryDirectory(prefix="clu-001160-", dir=args.temp_root) as name:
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
        case_token = "coalgebras"
        process = subprocess.run(
            [str(prefix / "bin/python"), str(probe), "--output", str(oracle)],
            cwd=repo,
            env={
                **os.environ,
                "LD_PRELOAD": str(interposer / "libm2-provider-trace.so"),
                "M2_NATIVE_TRACE_RAW": str(raw),
                "M2_NATIVE_TRACE_INITIAL_TOKEN": "initialization",
                "M2_FEASIBILITY_TRACE_TOKEN": case_token,
                "PYTHONHASHSEED": "0",
            },
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
            check=False,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.decode(errors="replace")[-4000:])
        focused_oracle = json.loads(oracle.read_text())
        calls: dict[str, Counter[str]] = {
            "initialization": Counter(),
            "selected": Counter(),
        }
        functions: Counter[tuple[str, str]] = Counter()
        callsites: Counter[tuple[str, str, str, str]] = Counter()
        for path in sorted(temporary.glob("native.tsv.*")):
            for line in path.read_text().splitlines():
                token, symbol_id, caller, offset, count_text = line.split("\t")
                symbol = symbols[int(symbol_id)]
                phase = "selected" if token == case_token else "initialization"
                count = int(count_text)
                provider = symbol["providerId"]
                calls[phase][provider] += count
                if phase == "selected":
                    function = symbol["symbol"]
                    functions[(provider, function)] += count
                    callsites[(provider, function, normalize(caller, prefix), offset)] += count
        covered = sorted(manifest["symbolsByProvider"])
        value: dict[str, Any] = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-focused-provider-receipt",
            "clusterId": "clu-001160",
            "evidenceKind": "linux-elf-symbol-interposition-boundary-count",
            "target": {
                "sageVersion": "10.9",
                "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            },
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
                "coveredProviders": covered,
                "uncoveredForbiddenProviders": sorted(FORBIDDEN - set(covered)),
                "zeroSemantics": "Omitted covered providers have zero interposed selected-case calls; uncovered providers have no numeric dynamic claim.",
            },
            "execution": {
                "pythonBoundaryProfilerEnabled": False,
                "processIsolation": True,
                "hardCapSeconds": 60,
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
            "oracleSha256": sha256(oracle),
            "oracleCaseDigest": focused_oracle["caseDigest"],
            "oracleSourceSha256": focused_oracle["source"]["sha256"],
            "status": "passed",
        }
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

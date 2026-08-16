#!/usr/bin/env python3
"""Measure focused native-provider crossings for the selected Sage oracle."""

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo_root.resolve()
    prefix = args.sage_prefix.resolve()
    runner = Path(__file__).resolve()
    probe = runner.with_name("capture_sage_10_9.py")
    builder = repo / "docs/sage-compatibility/m2/build-provider-interposer.py"
    args.temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clu-002494-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [str(prefix / "bin/python"), str(builder), "--sage-prefix", str(prefix), "--output-directory", str(interposer)],
            cwd=repo,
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
        token = "perm-002494"
        process = subprocess.run(
            [str(prefix / "bin/python"), str(probe), str(oracle), str(args.scope.resolve())],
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
            timeout=120,
            check=False,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.decode(errors="replace")[-4000:])
        calls = {"initialization": Counter(), "selected": Counter()}
        functions: Counter[tuple[str, str]] = Counter()
        observed_tokens: set[str] = set()
        for path in sorted(temporary.glob("native.tsv.*")):
            for line in path.read_text().splitlines():
                case_token, symbol_id, _caller, _offset, count_text = line.split("\t")
                observed_tokens.add(case_token)
                symbol = symbols[int(symbol_id)]
                phase = "selected" if case_token == token else "initialization"
                provider = symbol["providerId"]
                count = int(count_text)
                calls[phase][provider] += count
                if phase == "selected":
                    functions[(provider, symbol["symbol"])] += count
        if len(token.encode("ascii")) > 15 or token not in observed_tokens:
            raise RuntimeError(
                f"selected trace token did not round-trip: {token!r} not in {sorted(observed_tokens)!r}"
            )
        result = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-focused-provider-receipt",
            "clusterId": "clu-002494",
            "target": {"sageVersion": "10.9", "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},
            "inputs": {
                "runnerSha256": sha256(runner),
                "probeSha256": sha256(probe),
                "scopeSha256": sha256(args.scope),
                "interposerBuilderSha256": sha256(builder),
            },
            "collector": {
                "architecture": manifest["architecture"],
                "symbolCount": manifest["symbolCount"],
                "symbolsByProvider": manifest["symbolsByProvider"],
                "symbolFrameSha256": manifest["symbolFrameSha256"],
                "coveredProviders": sorted(manifest["symbolsByProvider"]),
                "uncoveredProviders": [],
                "zeroSemantics": "Omitted covered providers have zero interposed calls in the corresponding phase.",
            },
            "initializationProviderCalls": dict(sorted(calls["initialization"].items())),
            "selectedProviderCalls": dict(sorted(calls["selected"].items())),
            "traceToken": token,
            "observedTraceTokens": sorted(observed_tokens),
            "selectedNativeFunctions": [
                {"providerId": provider, "function": function, "count": count}
                for (provider, function), count in sorted(functions.items())
            ],
            "oracleSha256": sha256(oracle),
            "oracleResultDigest": hashlib.sha256(
                json.dumps(
                    [
                        [row["resultSha256"] for row in run["cases"]]
                        for run in json.loads(oracle.read_text())["runs"]
                    ],
                    separators=(",", ":"),
                ).encode()
            ).hexdigest(),
            "limitations": [
                "ELF interposition is Linux x64 evidence only and is not a source-callsite proof.",
                "The bounded representative corpus is not exhaustive over all 78 selected occurrences or input families.",
                "Provider observations are offline replacement evidence and do not authorize a Sage.js runtime dependency.",
            ],
            "status": "passed",
        }
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

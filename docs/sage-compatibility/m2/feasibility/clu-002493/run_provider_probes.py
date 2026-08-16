#!/usr/bin/env python3
"""Capture isolated native provider calls for all 29 selected operations."""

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


HERE = Path(__file__).resolve().parent


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {"path": path.name, "bytes": len(data), "sha256": digest(data)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    parser.add_argument("--scope", type=Path, default=HERE / "scope.json")
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument(
        "--output", type=Path, default=HERE / "provider-measurement.json"
    )
    args = parser.parse_args()
    if args.repetitions < 5:
        raise SystemExit("at least five repetitions are required")
    scope = json.loads(args.scope.read_text())
    cases = scope["selectedPublicNames"]
    args.temp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clu-002493-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [
                str(args.sage_prefix / "bin/python"),
                str(HERE / "build_provider_interposer.py"),
                "--sage-prefix",
                str(args.sage_prefix),
                "--output-directory",
                str(interposer),
            ],
            cwd=args.repo_root,
            check=True,
        )
        manifest = json.loads((interposer / "manifest.json").read_text())
        symbol_rows = json.loads((interposer / "provider-symbols.json").read_text())
        symbols = {row["symbolId"]: row for row in symbol_rows}
        results = []
        for repetition in range(args.repetitions):
            for index, public_name in enumerate(cases):
                raw = temporary / f"calls-{repetition:02d}-{index:02d}.tsv"
                initial_token = f"i{repetition:02d}-{index:02d}"
                case_token = f"c{repetition:02d}-{index:02d}"
                process = subprocess.run(
                    [
                        str(args.sage_prefix / "bin/python"),
                        str(HERE / "probe_case.py"),
                        "--case",
                        public_name,
                    ],
                    cwd=args.repo_root,
                    env={
                        **os.environ,
                        "LD_PRELOAD": str(interposer / "libm2-provider-trace.so"),
                        "M2_NATIVE_TRACE_RAW": str(raw),
                        "M2_NATIVE_TRACE_INITIAL_TOKEN": initial_token,
                        "M2_FEASIBILITY_TRACE_TOKEN": case_token,
                        "M2_SCOPE_PATH": str(args.scope.resolve()),
                        "PYTHONHASHSEED": "0",
                    },
                    capture_output=True,
                    timeout=300,
                    check=True,
                )
                payload = json.loads(process.stdout)
                semantic_hash = payload["cases"][0]["resultSha256"]
                calls: Counter[str] = Counter()
                functions: Counter[tuple[str, str]] = Counter()
                for path in sorted(temporary.glob(f"{raw.name}.*")):
                    for line in path.read_text().splitlines():
                        token, symbol_id, _caller, _offset, count_text = line.split(
                            "\t"
                        )
                        if token != case_token:
                            continue
                        symbol = symbols[int(symbol_id)]
                        count = int(count_text)
                        calls[symbol["providerId"]] += count
                        functions[(symbol["providerId"], symbol["symbol"])] += count
                results.append(
                    {
                        "repetition": repetition,
                        "publicName": public_name,
                        "status": "passed",
                        "semanticResultSha256": semantic_hash,
                        "stderrSha256": digest(process.stderr),
                        "providerCalls": dict(sorted(calls.items())),
                        "nativeFunctions": [
                            {
                                "providerId": provider,
                                "function": function,
                                "count": count,
                            }
                            for (provider, function), count in sorted(functions.items())
                        ],
                    }
                )
                print(
                    repetition,
                    public_name.rsplit(".", 1)[-1],
                    dict(sorted(calls.items())),
                    flush=True,
                )

        boundary_summary = []
        for public_name in cases:
            observations = [row for row in results if row["publicName"] == public_name]
            observed_providers = sorted(
                {provider for row in observations for provider in row["providerCalls"]}
            )
            provider_sets = {
                tuple(sorted(row["providerCalls"])) for row in observations
            }
            function_sets = {
                tuple(
                    sorted(
                        (item["providerId"], item["function"])
                        for item in row["nativeFunctions"]
                    )
                )
                for row in observations
            }
            boundary_summary.append(
                {
                    "publicName": public_name,
                    "semanticResultSha256": sorted(
                        {row["semanticResultSha256"] for row in observations}
                    ),
                    "providerPresenceStable": len(provider_sets) == 1,
                    "nativeFunctionPresenceStable": len(function_sets) == 1,
                    "observedProviders": observed_providers,
                    "providerCountRanges": {
                        provider: {
                            "minimum": min(
                                row["providerCalls"].get(provider, 0)
                                for row in observations
                            ),
                            "maximum": max(
                                row["providerCalls"].get(provider, 0)
                                for row in observations
                            ),
                        }
                        for provider in observed_providers
                    },
                }
            )
        output = {
            "schemaVersion": 2,
            "artifactKind": "sagejs-m2-designs-provider-measurement",
            "clusterId": "clu-002493",
            "evidenceKind": "linux-elf-symbol-interposition-boundary-count",
            "measurementSemantics": {
                "repetitionsPerPublicName": args.repetitions,
                "acceptanceSignal": "stable provider and native-function presence plus stable semantic result hashes",
                "diagnosticOnly": "exact native call counts are allocator- and cache-sensitive intensity observations, not reproducibility gates",
            },
            "inputs": {
                "scope": receipt(args.scope),
                "probe": receipt(HERE / "probe_case.py"),
                "runner": receipt(Path(__file__)),
                "builderAdapter": receipt(HERE / "build_provider_interposer.py"),
                "sharedBuilder": receipt(
                    args.repo_root
                    / "docs/sage-compatibility/m2/build-provider-interposer.py"
                ),
            },
            "interposer": manifest,
            "results": results,
            "boundarySummary": boundary_summary,
        }
        args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

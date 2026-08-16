#!/usr/bin/env python3
"""Measure native provider boundaries without the expensive Python profiler."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any


CASES = (
    ("representative-baseline", 30),
    ("normalize-number-field", 30),
    ("factory-prime", 60),
    ("factory-valuation", 60),
    ("factory-ideal", 90),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo_root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=repo_root, text=True, encoding="utf-8"
    ).strip()


def normalize_path(value: str, sage_prefix: Path, repo_root: Path) -> str:
    for root, token in ((sage_prefix, "$SAGE_PREFIX"), (repo_root, "$REPO")):
        try:
            return token + "/" + Path(value).resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            pass
    return "$EXTERNAL/" + Path(value).name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--temp-root", type=Path, required=True)
    args = parser.parse_args()
    repo_root = args.repo_root.resolve()
    sage_prefix = args.sage_prefix.resolve()
    sage_python = sage_prefix / "bin/python"
    cluster_dir = Path(__file__).resolve().parent
    probe = cluster_dir / "probe_case.py"
    builder = repo_root / "docs/sage-compatibility/m2/build-provider-interposer.py"
    args.temp_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(
        prefix="clu-005609-provider-", dir=args.temp_root
    ) as temporary_name:
        temporary = Path(temporary_name)
        interposer = temporary / "interposer"
        subprocess.run(
            [
                str(sage_python),
                str(builder),
                "--sage-prefix",
                str(sage_prefix),
                "--output-directory",
                str(interposer),
            ],
            cwd=repo_root,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        manifest = json.loads((interposer / "manifest.json").read_text())
        symbol_rows = json.loads((interposer / "provider-symbols.json").read_text())
        symbols = {row["symbolId"]: row for row in symbol_rows}
        results = []
        for index, (case_id, cap_seconds) in enumerate(CASES, start=1):
            raw_base = temporary / f"native-{index:02d}.tsv"
            initial_token = f"i{index:02d}"
            case_token = f"f{index:02d}"
            environment = {
                **os.environ,
                "LD_PRELOAD": str(interposer / "libm2-provider-trace.so"),
                "M2_NATIVE_TRACE_RAW": str(raw_base),
                "M2_NATIVE_TRACE_INITIAL_TOKEN": initial_token,
                "M2_FEASIBILITY_TRACE_TOKEN": case_token,
                "PYTHONHASHSEED": "0",
            }
            started = time.monotonic_ns()
            process = subprocess.run(
                [
                    str(sage_python),
                    str(probe),
                    "--case",
                    case_id,
                    "--repo-root",
                    str(repo_root),
                    "--sage-prefix",
                    str(sage_prefix),
                ],
                cwd=repo_root,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=cap_seconds,
                check=False,
            )
            if process.returncode != 0:
                raise RuntimeError(
                    f"provider probe {case_id} exited {process.returncode}: "
                    + process.stderr.decode(errors="replace")[-2000:]
                )
            by_phase_provider: dict[str, Counter[str]] = {
                "initialization": Counter(),
                "case": Counter(),
            }
            case_functions: Counter[tuple[str, str]] = Counter()
            case_callsites: Counter[tuple[str, str, str, str]] = Counter()
            raw_files = sorted(temporary.glob(f"{raw_base.name}.*"))
            for raw_path in raw_files:
                for line in raw_path.read_text(encoding="utf-8").splitlines():
                    token, symbol_text, caller, offset, count_text = line.split("\t")
                    symbol = symbols[int(symbol_text)]
                    phase = "case" if token == case_token else "initialization"
                    count = int(count_text)
                    provider = symbol["providerId"]
                    by_phase_provider[phase][provider] += count
                    if phase == "case":
                        function = symbol["symbol"]
                        case_functions[(provider, function)] += count
                        case_callsites[
                            (
                                provider,
                                function,
                                normalize_path(caller, sage_prefix, repo_root),
                                offset,
                            )
                        ] += count
            results.append(
                {
                    "caseId": case_id,
                    "capSeconds": cap_seconds,
                    "status": "passed",
                    "wallNanoseconds": time.monotonic_ns() - started,
                    "stdoutSha256": sha256(process.stdout),
                    "stderrSha256": sha256(process.stderr),
                    "providerCalls": dict(sorted(by_phase_provider["case"].items())),
                    "initializationProviderCalls": dict(
                        sorted(by_phase_provider["initialization"].items())
                    ),
                    "nativeFunctions": [
                        {"providerId": provider, "function": function, "count": count}
                        for (provider, function), count in sorted(case_functions.items())
                    ],
                    "nativeCallsites": [
                        {
                            "providerId": provider,
                            "function": function,
                            "callerObject": caller,
                            "callerReturnOffset": offset,
                            "count": count,
                        }
                        for (provider, function, caller, offset), count in sorted(
                            case_callsites.items()
                        )
                    ],
                }
            )
            print(
                f"{case_id}: {dict(sorted(by_phase_provider['case'].items()))}",
                flush=True,
            )

    receipt: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-provider-receipt",
        "clusterId": "clu-005609",
        "evidenceKind": "linux-elf-symbol-interposition-boundary-count",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo_root, "rev-parse", "HEAD^{commit}"),
        },
        "inputs": {
            "runnerSha256": sha256(Path(__file__).read_bytes()),
            "probeSha256": sha256(probe.read_bytes()),
            "interposerBuilderSha256": sha256(builder.read_bytes()),
        },
        "interposer": {
            "architecture": manifest["architecture"],
            "symbolCount": manifest["symbolCount"],
            "symbolsByProvider": manifest["symbolsByProvider"],
            "symbolFrameSha256": manifest["symbolFrameSha256"],
        },
        "collectorCoverage": {
            "coveredProviders": sorted(manifest["symbolsByProvider"]),
            "uncoveredForbiddenProviders": sorted(
                {"pari", "singular", "gap", "maxima"}
                - set(manifest["symbolsByProvider"])
            ),
            "zeroSemantics": "An omitted covered provider has zero interposed calls for that phase. An uncovered provider has no numeric zero claim.",
        },
        "execution": {
            "pythonBoundaryProfilerEnabled": False,
            "processIsolation": "one-sage-process-per-case",
            "externalHardCaps": True,
        },
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

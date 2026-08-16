#!/usr/bin/env python3
"""Trace covered native providers for each ternary-quadratic semantic group."""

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
    ("primitive-arithmetic", 30),
    ("reduction", 30),
    ("provider-zero-two", 30),
    ("provider-pseudorandom", 30),
    ("provider-zero-expansion", 30),
    ("provider-zero-wrapper", 30),
    ("form-enumeration", 30),
    ("p-neighbor", 30),
)


def sha256(path_or_bytes: Path | bytes) -> str:
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else path_or_bytes.read_bytes()
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=repo, text=True, encoding="utf-8"
    ).strip()


def normalize_path(value: str, prefix: Path, repo: Path) -> str:
    for root, token in ((prefix, "$SAGE_PREFIX"), (repo, "$REPO")):
        try:
            return token + "/" + Path(value).resolve().relative_to(root).as_posix()
        except (OSError, ValueError):
            pass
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
    sage_python = prefix / "bin/python"
    probe = Path(__file__).with_name("probe_case.py").resolve()
    builder = repo / "docs/sage-compatibility/m2/build-provider-interposer.py"
    args.temp_root.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="clu-003679-provider-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [
                str(sage_python),
                str(builder),
                "--sage-prefix",
                str(prefix),
                "--output-directory",
                str(interposer),
            ],
            cwd=repo,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        manifest = json.loads((interposer / "manifest.json").read_text(encoding="utf-8"))
        symbol_rows = json.loads(
            (interposer / "provider-symbols.json").read_text(encoding="utf-8")
        )
        symbols = {row["symbolId"]: row for row in symbol_rows}
        results: list[dict[str, Any]] = []

        for index, (case_id, cap_seconds) in enumerate(CASES, start=1):
            raw_base = temporary / f"native-{index:02d}.tsv"
            initial_token = f"i{index:02d}"
            case_token = f"t{index:02d}"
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
                [str(sage_python), str(probe), "--case", case_id],
                cwd=repo,
                env=environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=cap_seconds,
                check=False,
            )
            if process.returncode != 0:
                raise RuntimeError(
                    f"provider probe {case_id} exited {process.returncode}: "
                    + process.stderr.decode(errors="replace")[-4000:]
                )
            phase_counts = {"initialization": Counter(), "case": Counter()}
            case_functions: Counter[tuple[str, str]] = Counter()
            callsites: Counter[tuple[str, str, str, str]] = Counter()
            raw_files = sorted(temporary.glob(f"{raw_base.name}.*"))
            for raw_path in raw_files:
                for line in raw_path.read_text(encoding="utf-8").splitlines():
                    token, symbol_text, caller, offset, count_text = line.split("\t")
                    symbol = symbols[int(symbol_text)]
                    phase = "case" if token == case_token else "initialization"
                    provider = symbol["providerId"]
                    count = int(count_text)
                    phase_counts[phase][provider] += count
                    if phase == "case":
                        function = symbol["symbol"]
                        case_functions[(provider, function)] += count
                        callsites[
                            (
                                provider,
                                function,
                                normalize_path(caller, prefix, repo),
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
                    "providerCalls": dict(sorted(phase_counts["case"].items())),
                    "initializationProviderCalls": dict(
                        sorted(phase_counts["initialization"].items())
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
                        for (provider, function, caller, offset), count in sorted(callsites.items())
                    ],
                    "rawFiles": len(raw_files),
                }
            )
            print(f"{case_id}: {dict(sorted(phase_counts['case'].items()))}", flush=True)

    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-provider-measurement",
        "clusterId": "clu-003679",
        "evidenceKind": "linux-x86-64-elf-symbol-interposition-boundary-count",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo, "rev-parse", "HEAD^{commit}"),
        },
        "inputs": {
            "runnerSha256": sha256(Path(__file__)),
            "probeSha256": sha256(probe),
            "interposerBuilderSha256": sha256(builder),
            "scopeSha256": sha256(Path(__file__).with_name("scope.json")),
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
                {"pari", "singular", "gap", "maxima"} - set(manifest["symbolsByProvider"])
            ),
            "zeroSemantics": "An omitted covered provider has zero interposed calls in that phase; an uncovered provider has no numeric zero claim.",
        },
        "execution": {
            "pythonBoundaryProfilerEnabled": False,
            "processIsolation": "one-sage-process-per-semantic-group",
            "externalHardCaps": True,
        },
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

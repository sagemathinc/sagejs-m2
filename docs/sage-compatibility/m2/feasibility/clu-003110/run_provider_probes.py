#!/usr/bin/env python3
"""Capture exact native provider calls for every selected semantic case."""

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
    ("basic", 30),
    ("canonical", 90),
    ("lattice", 120),
    ("saturation", 90),
    ("units-and-primitive", 30),
    ("decomposition", 90),
    ("integer-valued", 180),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()


def normalize_path(value: str, sage_prefix: Path, repo: Path) -> str:
    for root, token in ((sage_prefix, "$SAGE_PREFIX"), (repo, "$REPO")):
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
    sage_prefix = args.sage_prefix.resolve()
    cluster = Path(__file__).resolve().parent
    probe = cluster / "probe_case.py"
    builder = cluster / "build_provider_interposer.py"
    shared_builder = repo / "docs/sage-compatibility/m2/build-provider-interposer.py"
    args.temp_root.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="clu-003110-", dir=args.temp_root) as name:
        temporary = Path(name)
        interposer = temporary / "interposer"
        subprocess.run(
            [
                str(sage_prefix / "bin/python"),
                str(builder),
                "--sage-prefix",
                str(sage_prefix),
                "--output-directory",
                str(interposer),
            ],
            cwd=repo,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        manifest = json.loads((interposer / "manifest.json").read_text())
        symbol_rows = json.loads((interposer / "provider-symbols.json").read_text())
        symbols = {row["symbolId"]: row for row in symbol_rows}
        for index, (case_id, cap_seconds) in enumerate(CASES, start=1):
            raw_base = temporary / f"native-{index:02d}.tsv"
            initial_token = f"i{index:02d}"
            case_token = f"f{index:02d}"
            started = time.monotonic_ns()
            process = subprocess.run(
                [str(sage_prefix / "bin/python"), str(probe), "--case", case_id],
                cwd=repo,
                env={
                    **os.environ,
                    "LD_PRELOAD": str(interposer / "libm2-provider-trace.so"),
                    "M2_NATIVE_TRACE_RAW": str(raw_base),
                    "M2_NATIVE_TRACE_INITIAL_TOKEN": initial_token,
                    "M2_FEASIBILITY_TRACE_TOKEN": case_token,
                    "PYTHONHASHSEED": "0",
                },
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=cap_seconds,
                check=False,
            )
            if process.returncode != 0:
                raise RuntimeError(
                    f"provider probe {case_id} failed ({process.returncode}): "
                    + process.stderr.decode(errors="replace")[-2000:]
                )
            phase_provider = {"initialization": Counter(), "case": Counter()}
            case_functions: Counter[tuple[str, str]] = Counter()
            callsites: Counter[tuple[str, str, str, str]] = Counter()
            for raw_path in sorted(temporary.glob(f"{raw_base.name}.*")):
                for line in raw_path.read_text(encoding="utf-8").splitlines():
                    token, symbol_id, caller, offset, count_text = line.split("\t")
                    symbol = symbols[int(symbol_id)]
                    provider = symbol["providerId"]
                    count = int(count_text)
                    phase = "case" if token == case_token else "initialization"
                    phase_provider[phase][provider] += count
                    if phase == "case":
                        function = symbol["symbol"]
                        case_functions[(provider, function)] += count
                        callsites[
                            (
                                provider,
                                function,
                                normalize_path(caller, sage_prefix, repo),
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
                    "providerCalls": dict(sorted(phase_provider["case"].items())),
                    "initializationProviderCalls": dict(
                        sorted(phase_provider["initialization"].items())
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
                            callsites.items()
                        )
                    ],
                }
            )
            print(f"{case_id}: {dict(sorted(phase_provider['case'].items()))}", flush=True)

    covered = sorted(manifest["symbolsByProvider"])
    receipt = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-provider-receipt",
        "clusterId": "clu-003110",
        "evidenceKind": "linux-elf-symbol-interposition-boundary-count",
        "target": {
            "sageVersion": "10.9",
            "sageCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "sagejsCommit": git(repo, "rev-parse", "HEAD^{commit}"),
        },
        "inputs": {
            "runnerSha256": sha256(Path(__file__).read_bytes()),
            "probeSha256": sha256(probe.read_bytes()),
            "builderAdapterSha256": sha256(builder.read_bytes()),
            "sharedBuilderSha256": sha256(shared_builder.read_bytes()),
        },
        "interposer": {
            "architecture": manifest["architecture"],
            "symbolCount": manifest["symbolCount"],
            "symbolsByProvider": manifest["symbolsByProvider"],
            "symbolFrameSha256": manifest["symbolFrameSha256"],
        },
        "collectorCoverage": {
            "coveredProviders": covered,
            "uncoveredSelectedProviders": {
                "linbox": "The installed liblinbox exports no dynamic symbol referenced by a Sage extension; Sage's template interface is compiled into the caller, so static source and output comparison are the applicable evidence."
            },
            "zeroSemantics": "An omitted covered provider has zero interposed calls for that phase. No numeric zero is claimed for LinBox.",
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

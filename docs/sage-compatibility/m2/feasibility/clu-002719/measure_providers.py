#!/usr/bin/env python3
"""Measure focused PARI/GAP/Singular calls for the eight Sage oracle cases."""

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


HERE = Path(__file__).resolve().parent
SHARED_BUILDER = HERE.parents[1] / "build-provider-interposer.py"
LIBRARY_PATTERNS = {
    "gap": "libgap*.so*",
    "pari": "libpari*.so*",
    "singular": "libSingular*.so*",
}
LIBRARY_NAMES = {
    "gap": "libgap.so",
    "pari": "libpari.so",
    "singular": "libSingular.so",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def semantic_view(value: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {key: row[key] for key in ("operationId", "case", "outcome")}
        for row in value["cases"]
    ]


def normalized_execs(path: Path, prefix: Path) -> dict[str, int]:
    counts: Counter[str] = Counter()
    pattern = re.compile(r'execve\("([^"]+)"')
    for line in path.read_text(errors="replace").splitlines():
        match = pattern.search(line)
        if not match:
            continue
        executable = Path(match.group(1))
        try:
            name = "$SAGE_PREFIX/" + executable.resolve().relative_to(prefix).as_posix()
        except (OSError, ValueError):
            name = "$EXTERNAL/" + executable.name
        counts[name] += 1
    return dict(sorted(counts.items()))


def make_builder_prefix(prefix: Path, target: Path) -> dict[str, Path]:
    lib = target / "lib"
    lib.mkdir(parents=True)
    site_packages = sorted((prefix / "lib").glob("python*/site-packages"))
    if len(site_packages) != 1:
        raise RuntimeError(f"expected one site-packages: {site_packages}")
    python_lib = lib / site_packages[0].parent.name
    python_lib.mkdir()
    (python_lib / "site-packages").symlink_to(site_packages[0], target_is_directory=True)
    wheel_libs = site_packages[0] / "sagelite.libs"
    resolved = {}
    for provider, pattern in LIBRARY_PATTERNS.items():
        matches = sorted(wheel_libs.glob(pattern))
        if len(matches) != 1:
            raise RuntimeError(f"expected one {provider} library: {matches}")
        destination = lib / LIBRARY_NAMES[provider]
        destination.symlink_to(matches[0])
        resolved[provider] = matches[0]
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-prefix", type=Path, default=Path("/opt/cocalc-webdev-python"))
    parser.add_argument("--sage-python", type=Path, default=Path("/opt/cocalc-webdev-python/bin/python"))
    parser.add_argument("--output", type=Path, default=HERE / "provider-measurement.json")
    parser.add_argument("--temp-root", type=Path, default=Path("/home/user/tmp"))
    args = parser.parse_args()
    args.temp_root.mkdir(parents=True, exist_ok=True)
    expected = json.loads((HERE / "sage-oracle.json").read_text())
    with tempfile.TemporaryDirectory(prefix="clu-002719-", dir=args.temp_root) as name:
        temporary = Path(name)
        builder_prefix = temporary / "sage-prefix"
        libraries = make_builder_prefix(args.sage_prefix.resolve(), builder_prefix)
        interposer = temporary / "interposer"
        subprocess.run(
            [
                "python3",
                str(SHARED_BUILDER),
                "--sage-prefix",
                str(builder_prefix),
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
        observed_path = temporary / "observed.json"
        execve = temporary / "execve.log"
        process = subprocess.run(
            [
                "strace",
                "-f",
                "-qq",
                "-e",
                "trace=execve",
                "-o",
                str(execve),
                str(args.sage_python),
                str(HERE / "capture_sage.py"),
                "--output",
                str(observed_path),
            ],
            env={
                **os.environ,
                "LD_PRELOAD": str(interposer / "libm2-provider-trace.so"),
                "M2_NATIVE_TRACE_RAW": str(raw),
                "M2_NATIVE_TRACE_INITIAL_TOKEN": "initialization",
                "M2_FEASIBILITY_TRACE_TOKEN": "enabled",
                "PYTHONHASHSEED": "0",
            },
            capture_output=True,
            text=True,
            timeout=180,
        )
        if process.returncode:
            raise RuntimeError(process.stderr[-4000:])
        observed = json.loads(observed_path.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise RuntimeError("provider run changed the semantic oracle")

        calls: Counter[tuple[str, str, str]] = Counter()
        callsites: Counter[tuple[str, str, str, str]] = Counter()
        for path in temporary.glob("native.tsv.*"):
            for line in path.read_text().splitlines():
                token, symbol_id, caller, offset, count_text = line.split("\t")
                symbol = symbols[int(symbol_id)]
                count = int(count_text)
                calls[(token, symbol["providerId"], symbol["symbol"])] += count
                callsites[
                    (
                        token,
                        symbol["providerId"],
                        symbol["symbol"],
                        Path(caller).name,
                        offset,
                    )
                ] += count

        value = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-focused-provider-receipt",
            "clusterId": "clu-002719",
            "runtime": expected["runtime"],
            "collector": {
                "architecture": manifest["architecture"],
                "symbolCount": manifest["symbolCount"],
                "symbolsByProvider": manifest["symbolsByProvider"],
                "libraryBytes": {
                    provider: path.stat().st_size for provider, path in sorted(libraries.items())
                },
                "qualification": "The interposer covers Sage extension references to PARI, GAP, and Singular. It does not infer provider ownership for Python, GMP, NTL, Arb, or FLINT calls.",
            },
            "inputs": {
                "captureScriptSha256": sha256(HERE / "capture_sage.py"),
                "oracleSha256": sha256(HERE / "sage-oracle.json"),
                "sharedBuilderSha256": sha256(SHARED_BUILDER),
            },
            "calls": [
                {
                    "traceToken": token,
                    "providerId": provider,
                    "function": function,
                    "count": count,
                }
                for (token, provider, function), count in sorted(calls.items())
            ],
            "callsites": [
                {
                    "traceToken": token,
                    "providerId": provider,
                    "function": function,
                    "callerObject": caller,
                    "callerReturnOffset": offset,
                    "count": count,
                }
                for (token, provider, function, caller, offset), count in sorted(callsites.items())
            ],
            "processExecutions": normalized_execs(execve, args.sage_prefix.resolve()),
            "semanticOracleMatched": True,
            "status": "passed",
        }
    args.output.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

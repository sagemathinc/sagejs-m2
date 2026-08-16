#!/usr/bin/env python3
"""Capture bounded Sage 10.9 observations for the Singular interface cluster.

Run this with the pinned Sage Python, not ordinary CPython.  The measurement is
bounded by a small deterministic benchmark ladder; callers should also impose
an outer process timeout.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import json
import os
import platform
import re
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from sage.all import PolynomialRing, QQ, latex
from sage.version import version


SOURCE_FILES = (
    "src/sage/libs/singular/option.pyx",
    "src/sage/libs/singular/polynomial.pyx",
    "src/sage/libs/singular/polynomial.pxd",
    "src/sage/libs/singular/ring.pyx",
    "src/sage/libs/singular/ring.pxd",
    "src/sage/libs/singular/singular.pyx",
    "src/sage/libs/singular/singular.pxd",
)
MODULES = (
    "sage.libs.singular.option",
    "sage.libs.singular.polynomial",
    "sage.libs.singular.ring",
    "sage.libs.singular.singular",
)
BENCHMARK_SIZES = (4, 16, 64, 128)
REPETITIONS = 7


def digest_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_hash(value: Any) -> str:
    return digest_bytes(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    )


def normalize_path(path: Path, source: Path, prefix: Path) -> str:
    text = str(path.resolve())
    for root, marker in ((source.resolve(), "$SAGE_SOURCE"), (prefix.resolve(), "$SAGE_PREFIX")):
        root_text = str(root)
        if text == root_text:
            return marker
        if text.startswith(root_text + os.sep):
            return marker + text[len(root_text) :]
    return text


def cpu_model() -> str:
    path = Path("/proc/cpuinfo")
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


def source_observations(source: Path) -> list[dict[str, Any]]:
    observations = []
    for relative in SOURCE_FILES:
        path = source / relative
        data = path.read_bytes()
        parse_result: dict[str, Any]
        try:
            ast.parse(data.decode(), filename=relative)
        except SyntaxError as error:
            parse_result = {
                "cpythonParseable": False,
                "line": error.lineno,
                "offset": error.offset,
                "message": error.msg,
            }
        else:
            parse_result = {"cpythonParseable": True}
        observations.append(
            {
                "path": relative,
                "bytes": len(data),
                "lines": len(data.splitlines()),
                "sha256": digest_bytes(data),
                "parse": parse_result,
            }
        )
    return observations


def resolved_dependency_closure(
    binary: Path, source: Path, prefix: Path
) -> list[dict[str, Any]]:
    """Return the resolved transitive dependency closure reported by `ldd`."""
    completed = subprocess.run(
        ["ldd", str(binary)], check=True, capture_output=True, text=True, timeout=15
    )
    libraries: dict[str, dict[str, Any]] = {}
    for line in completed.stdout.splitlines():
        match = re.search(
            r"^\s*(?:(?P<soname>\S+)\s+=>\s+)?(?P<path>/\S+)\s+\(0x",
            line,
        )
        if not match:
            continue
        path = Path(match.group("path")).resolve()
        if not path.exists():
            continue
        soname = match.group("soname") or path.name
        libraries[soname] = {
            "soname": soname,
            "path": normalize_path(path, source, prefix),
            "bytes": path.stat().st_size,
        }
    return [libraries[key] for key in sorted(libraries)]


def direct_needed_libraries(
    binary: Path,
    closure: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return actual ELF `DT_NEEDED` entries resolved through the `ldd` closure."""
    completed = subprocess.run(
        ["readelf", "-d", str(binary)],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    sonames = sorted(
        {
            match.group("soname")
            for line in completed.stdout.splitlines()
            if (
                match := re.search(
                    r"\(NEEDED\).*Shared library: \[(?P<soname>[^]]+)\]",
                    line,
                )
            )
        }
    )
    resolved = {item["soname"]: item for item in closure}
    missing = [soname for soname in sonames if soname not in resolved]
    if missing:
        raise RuntimeError(f"unresolved DT_NEEDED entries for {binary}: {missing}")
    return [resolved[soname] for soname in sonames]


def binary_observations(source: Path, prefix: Path) -> dict[str, Any]:
    modules = []
    all_direct: dict[str, dict[str, Any]] = {}
    all_closure: dict[str, dict[str, Any]] = {}
    for name in MODULES:
        module = importlib.import_module(name)
        path = Path(module.__file__).resolve()
        closure = resolved_dependency_closure(path, source, prefix)
        direct = direct_needed_libraries(path, closure)
        for item in direct:
            all_direct[item["path"]] = item
        for item in closure:
            all_closure[item["path"]] = item
        modules.append(
            {
                "module": name,
                "path": normalize_path(path, source, prefix),
                "bytes": path.stat().st_size,
                "sha256": digest_bytes(path.read_bytes()),
                "directNeededSonames": [item["soname"] for item in direct],
                "resolvedDependencyClosureSonames": [
                    item["soname"] for item in closure
                ],
            }
        )
    direct_libraries = [all_direct[key] for key in sorted(all_direct)]
    closure_libraries = [all_closure[key] for key in sorted(all_closure)]
    return {
        "extensionModules": modules,
        "extensionModuleBytes": sum(item["bytes"] for item in modules),
        "uniqueDirectNeededLibraries": direct_libraries,
        "uniqueDirectNeededLibraryBytes": sum(item["bytes"] for item in direct_libraries),
        "uniqueResolvedDependencyClosureLibraries": closure_libraries,
        "uniqueResolvedDependencyClosureBytes": sum(
            item["bytes"] for item in closure_libraries
        ),
    }


def semantic_probes() -> dict[str, Any]:
    from sage.libs.singular.option import opt, opt_ctx
    from sage.libs.singular.ring import currRing_wrapper, ring_wrapper_Py
    from sage.libs.singular.singular import get_resource

    ring = PolynomialRing(QQ, names=("x", "y", "z"), order="degrevlex")
    x, y, z = ring.gens()
    left = x + 2 * y - z + 1
    right = x * y + z + 3
    product = left * right
    power = (x + y + 1) ** 4
    before_option = bool(opt["red_tail"])
    with opt_ctx(red_tail=not before_option):
        inside_option = bool(opt["red_tail"])
    after_option = bool(opt["red_tail"])
    null_ring = ring_wrapper_Py()
    current_a = currRing_wrapper()
    current_b = currRing_wrapper()
    resources = {key: get_resource(key) for key in ("D", "i", "7")}
    normalized_resources = {
        key: None
        if value is None
        else {"defined": True, "basename": Path(value).name}
        for key, value in resources.items()
    }
    invariants = {
        "distributive": left * (right + x) == left * right + left * x,
        "powerMatchesRepeatedMultiplication": power
        == (x + y + 1) * (x + y + 1) * (x + y + 1) * (x + y + 1),
        "constantDivisionExact": (2 * left) / ring(2) == left,
        "zeroAbsorbing": left * ring(0) == ring(0),
        "optionContextChangedInside": inside_option != before_option,
        "optionContextRestored": after_option == before_option,
        "nullRingHashIsZero": hash(null_ring) == 0,
        "currentRingWrappersEqual": current_a == current_b,
        "undefinedResourceIsNone": resources["7"] is None,
    }
    if not all(invariants.values()):
        raise RuntimeError(f"semantic invariant failed: {invariants}")
    return {
        "ring": repr(ring),
        "termOrder": repr(ring.term_order()),
        "product": repr(product),
        "power": repr(power),
        "latexPower": latex(power),
        "constantDivision": repr((2 * left) / ring(2)),
        "ringWrapper": {
            "nullRepr": repr(null_ring),
            "nullEqualsCurrent": null_ring == current_a,
            "currentWrappersEqual": current_a == current_b,
        },
        "optionContext": {
            "before": before_option,
            "inside": inside_option,
            "after": after_option,
        },
        "resources": normalized_resources,
        "invariants": invariants,
    }


def doctest_observation(source: Path) -> dict[str, Any]:
    files = [str(source / relative) for relative in SOURCE_FILES if relative.endswith(".pyx")]
    command = [
        sys.executable,
        "-m",
        "sage.doctest",
        "--long",
        "--warn-long",
        "60",
        "--random-seed",
        "1909",
        "-p",
        "4",
        *files,
    ]
    started = time.perf_counter_ns()
    completed = subprocess.run(
        command,
        cwd=source,
        capture_output=True,
        text=True,
        timeout=120,
    )
    wall_nanoseconds = time.perf_counter_ns() - started
    combined = completed.stdout + completed.stderr
    summaries = []
    for match in re.finditer(
        r"(?:python3 -m sage\.doctest[^\n]* )(?P<path>\S*src/sage/libs/singular/\w+\.pyx)\n"
        r"\s+\[(?P<tests>\d+) tests?, (?P<wall>[0-9.]+)s wall\]",
        combined,
    ):
        summaries.append(
            {
                "path": "src/sage/libs/singular/" + Path(match.group("path")).name,
                "tests": int(match.group("tests")),
                "reportedWallSeconds": float(match.group("wall")),
            }
        )
    if completed.returncode != 0 or "All tests passed!" not in combined or len(summaries) != 4:
        raise RuntimeError(f"bounded Sage doctest run failed:\n{combined[-4000:]}")
    summaries.sort(key=lambda row: row["path"])
    return {
        "command": [
            "$SAGE_PREFIX/bin/python",
            "-m",
            "sage.doctest",
            "--long",
            "--warn-long",
            "60",
            "--random-seed",
            "1909",
            "-p",
            "4",
            *[path.replace(str(source) + os.sep, "$SAGE_SOURCE/") for path in files],
        ],
        "timeoutSeconds": 120,
        "exitCode": completed.returncode,
        "allTestsPassed": True,
        "files": summaries,
        "totalTests": sum(row["tests"] for row in summaries),
        "wallNanoseconds": wall_nanoseconds,
    }


def benchmark() -> list[dict[str, Any]]:
    ring = PolynomialRing(QQ, names=("x", "y", "z"), order="degrevlex")
    x, y, z = ring.gens()
    rows = []
    for size in BENCHMARK_SIZES:
        left = sum((index + 1) * x**index * y ** (size - index) for index in range(size))
        right = sum((index + 1) * x ** (size - index) * z**index for index in range(size))
        _ = left * right
        samples = []
        result = None
        for _repeat in range(REPETITIONS):
            started = time.perf_counter_ns()
            result = left * right
            samples.append(time.perf_counter_ns() - started)
        assert result is not None
        rows.append(
            {
                "inputTermsEach": size,
                "outputTerms": int(len(result.monomials())),
                "totalDegree": int(result.total_degree()),
                "samplesNanoseconds": samples,
                "minimumNanoseconds": min(samples),
                "medianNanoseconds": int(statistics.median(samples)),
                "maximumNanoseconds": max(samples),
                "resultReprSha256": digest_bytes(repr(result).encode()),
                "evaluationAtOne": str(result(1, 1, 1)),
            }
        )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", type=Path, required=True)
    parser.add_argument("--sage-prefix", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = time.perf_counter_ns()
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    observation: dict[str, Any] = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-measurement",
        "clusterId": "clu-001909",
        "environment": {
            "sageVersion": version,
            "pythonVersion": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "cpuModel": cpu_model(),
            "logicalCpuCount": os.cpu_count(),
            "sageSourceCommit": subprocess.run(
                ["git", "-C", str(args.sage_source), "rev-parse", "HEAD"],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            ).stdout.strip(),
            "benchmarkPolicy": {
                "warmupProducts": 1,
                "repetitions": REPETITIONS,
                "sizes": list(BENCHMARK_SIZES),
                "outerTimeoutSeconds": 180,
            },
        },
        "sourceFiles": source_observations(args.sage_source),
        "binaryFootprint": binary_observations(args.sage_source, args.sage_prefix),
        "doctestObservation": doctest_observation(args.sage_source),
        "semanticProbes": semantic_probes(),
        "benchmark": benchmark(),
    }
    observation["resourceObservations"] = {
        "wallNanoseconds": time.perf_counter_ns() - started,
        "parentMaxRssKilobytesBefore": rss_before,
        "parentMaxRssKilobytesAfter": resource.getrusage(
            resource.RUSAGE_SELF
        ).ru_maxrss,
        "rssAuthority": (
            "RUSAGE_SELF for the measurement parent only; excludes the four-process "
            "Sage doctest subprocess tree"
        ),
    }
    observation["measurementFactSha256"] = canonical_hash(observation)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(observation, indent=2, sort_keys=True) + "\n")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

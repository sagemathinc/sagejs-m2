#!/usr/bin/env python3
"""Validate the deterministic Conway authority and implementation evidence."""

from __future__ import annotations

import ast
import hashlib
import json
import pickle
import statistics
import subprocess
import sys
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
DATA = REPO / "src/lib/conway_polynomials/CPimport.txt"
ARTIFACTS = (
    ("scope.json", "scope.schema.json"),
    ("upstream-provenance.json", "provenance.schema.json"),
    ("sage-measurement.json", "sage-measurement.schema.json"),
    ("sagejs-measurement.json", "sagejs-measurement.schema.json"),
    ("invariants.json", "invariants.schema.json"),
    ("benchmark.json", "benchmark.schema.json"),
    ("review-receipt.json", "review-receipt.schema.json"),
    ("implementation-receipt.json", "implementation-receipt.schema.json"),
    ("platform-ci.json", "platform-ci.schema.json"),
    ("acceptance-review.json", "acceptance-review.schema.json"),
)


def load(name: str) -> dict[str, object]:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    subprocess.run(
        ["python3", str(HERE / "check_platform_ci.py")],
        cwd=REPO,
        check=True,
    )
    subprocess.run(
        ["python3", str(HERE / "generate_scope.py"), "--check"],
        cwd=REPO,
        check=True,
    )
    subprocess.run(
        [
            "python3",
            str(HERE / "verify_invariants.py"),
            "--data",
            str(DATA),
            "--check",
        ],
        cwd=REPO,
        check=True,
    )

    for artifact_name, schema_name in ARTIFACTS:
        schema = load(schema_name)
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.Draft202012Validator(schema).validate(load(artifact_name))

    scope = load("scope.json")
    if scope["coverage"] != {
        "allOccurrencesRunnable": True,
        "occurrenceCount": 42,
        "operationCount": 15,
        "reviewedAssignmentCount": 42,
    }:
        raise RuntimeError(
            "scope is not the exact 15-operation/42-occurrence authority"
        )
    operation_ids = [
        binding["operation"]["id"] for binding in scope["operationBindings"]
    ]
    occurrence_ids = [
        occurrence["id"]
        for binding in scope["operationBindings"]
        for occurrence in binding["occurrences"]
    ]
    if len(set(operation_ids)) != 15 or len(set(occurrence_ids)) != 42:
        raise RuntimeError(
            "scope contains duplicate operation or occurrence identities"
        )
    if scope["staticProviderClues"]["count"] != 0:
        raise RuntimeError("unexpected native/provider clue entered the cluster")

    provenance = load("upstream-provenance.json")
    if not all(provenance["integrityGates"].values()):
        raise RuntimeError("upstream provenance has a failed integrity gate")
    if digest(DATA) != provenance["data"]["uncompressedSha256"]:
        raise RuntimeError("packaged preferred source differs from pinned provenance")

    invariants = load("invariants.json")
    if not all(invariants["gates"].values()):
        raise RuntimeError("independent mathematical oracle has a failed gate")
    if invariants["recordCount"] != 47090 or invariants["primeCount"] != 10453:
        raise RuntimeError("independent parser counts changed")

    benchmark = load("benchmark.json")
    if [row["count"] for row in benchmark["ladders"]["warm"]] != [
        1,
        10,
        100,
        1000,
    ]:
        raise RuntimeError("warm benchmark ladder changed")
    if [row["count"] for row in benchmark["ladders"]["scan"]] != [
        1,
        100,
        1000,
        10000,
        47090,
    ]:
        raise RuntimeError("scan benchmark ladder changed")
    for row in (
        [benchmark["ladders"]["cold"]]
        + benchmark["ladders"]["warm"]
        + benchmark["ladders"]["scan"]
    ):
        if (
            not row["minimumMilliseconds"]
            <= row["medianMilliseconds"]
            <= row["maximumMilliseconds"]
        ):
            raise RuntimeError("benchmark order statistic is inconsistent")
    if not all(benchmark["gates"].values()):
        raise RuntimeError("benchmark has a failed resource or stability gate")

    sage_measurement = load("sage-measurement.json")
    gap = load("implementation-receipt.json")["performance"]["crossRuntimeColdGap"]
    sage_cold = sage_measurement["summaries"]["cold-load"]
    sagejs_cold = benchmark["ladders"]["cold"]
    if (
        gap["sage"]["samples"] != sage_cold["samples"]
        or gap["sage"]["medianMilliseconds"]
        != sage_cold["medianWallNanoseconds"] / 1_000_000
        or gap["sage"]["madMilliseconds"]
        != sage_cold["medianAbsoluteDeviationNanoseconds"] / 1_000_000
        or gap["sagejs"]["samples"] != sagejs_cold["repetitions"]
        or gap["sagejs"]["medianMilliseconds"] != sagejs_cold["medianMilliseconds"]
        or gap["sagejs"]["madMilliseconds"] != sagejs_cold["madMilliseconds"]
    ):
        raise RuntimeError("stale cross-runtime cold-gap measurement")
    if gap["boundariesComparable"] or gap["medianRatio"] is not None:
        raise RuntimeError("incomparable cold timing boundaries claim a ratio")

    receipt = load("implementation-receipt.json")
    expected_hashes = {
        "scopeSha256": digest(HERE / "scope.json"),
        "provenanceSha256": digest(HERE / "upstream-provenance.json"),
        "sageOracleSha256": digest(HERE / "sage-measurement.json"),
        "baselineGapSha256": digest(HERE / "sagejs-measurement.json"),
        "invariantsSha256": digest(HERE / "invariants.json"),
        "benchmarkSha256": digest(HERE / "benchmark.json"),
    }
    for name, expected in expected_hashes.items():
        if receipt["correctness"][name] != expected:
            raise RuntimeError(f"stale implementation receipt field {name}")
    review = load("review-receipt.json")
    if receipt["status"] != "accepted" or receipt["remainingIntegration"]:
        raise RuntimeError("implementation receipt is not accepted and closed")
    if receipt["review"]["reviewReceiptSha256"] != digest(HERE / "review-receipt.json"):
        raise RuntimeError("stale independent review receipt digest")
    if review["verdict"] != "APPROVE" or review["accepted"]:
        raise RuntimeError("independent review disposition changed")
    expected_integration_gates = {
        "shared-package-graph-ownership",
        "native-windows-x64-ci",
        "linux-arm64-ci",
        "macos-arm64-ci",
    }
    if {
        entry["gate"] for entry in review["remainingIntegration"]
    } != expected_integration_gates:
        raise RuntimeError("independent review integration gates changed")

    acceptance = load("acceptance-review.json")
    if acceptance["finalDisposition"] != "accepted-implementation":
        raise RuntimeError("final acceptance disposition changed")
    acceptance_files = {row["path"]: row for row in acceptance["receipts"]}
    expected_acceptance_files = {
        "implementation-receipt.json",
        "platform-ci.json",
        "platform-ci.schema.json",
        "check_platform_ci.py",
        "test_platform_ci.py",
    }
    if set(acceptance_files) != expected_acceptance_files:
        raise RuntimeError("acceptance receipt file set changed")
    for relative, row in acceptance_files.items():
        path = HERE / relative
        if row["bytes"] != path.stat().st_size or row["sha256"] != digest(path):
            raise RuntimeError(f"acceptance file receipt drifted: {relative}")
        blob = subprocess.check_output(
            ["git", "hash-object", str(path)], cwd=REPO, text=True
        ).strip()
        if row["gitBlob"] != blob:
            raise RuntimeError(f"acceptance git blob drifted: {relative}")

    imports: set[str] = set()
    for relative in (
        "src/lib/conway_polynomials/__init__.py",
        "src/lib/sage/databases/conway.py",
    ):
        source = REPO / relative
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
    forbidden = {"ctypes", "cffi", "lzma", "socket", "subprocess", "urllib"}
    if imports & forbidden:
        raise RuntimeError(
            "native, compressed, process, or network dependency entered source"
        )

    sys.path.insert(0, str(REPO / "src/lib"))
    from sage.databases.conway import ConwayPolynomials, DictInMapping

    conway = ConwayPolynomials()
    if len(conway) != 47090 or conway[60869, 3] != (60867, 2, 0, 1):
        raise RuntimeError("CPython API result differs from Sage oracle")
    expected_views = (
        "KeysView(Frank Lübeck's database of Conway polynomials)",
        "ItemsView(Frank Lübeck's database of Conway polynomials)",
        "ValuesView(Frank Lübeck's database of Conway polynomials)",
    )
    if tuple(map(repr, (conway.keys(), conway.items(), conway.values()))) != (
        expected_views
    ):
        raise RuntimeError("CPython mapping views differ from Sage")
    if conway.get((60869, 3)) != (60867, 2, 0, 1) or conway.get((97, 128), "x") != "x":
        raise RuntimeError("CPython Mapping.get semantics differ from Sage")
    if conway != dict(conway.items()):
        raise RuntimeError("CPython Mapping equality differs from Sage")
    if pickle.loads(pickle.dumps(conway)) != conway:
        raise RuntimeError("CPython reduction/pickle round trip differs")
    try:
        conway[[97, 12]]
    except TypeError as error:
        if str(error) != "unhashable type: 'list'":
            raise RuntimeError("CPython list-key error differs") from error
    else:
        raise RuntimeError("CPython list key unexpectedly succeeded")
    view = DictInMapping({0: 1})
    if not view or DictInMapping({}):
        raise RuntimeError("CPython Mapping truthiness differs from Sage")
    if tuple(map(repr, (view.keys(), view.items(), view.values()))) != (
        "KeysView({0: 1})",
        "ItemsView({0: 1})",
        "ValuesView({0: 1})",
    ):
        raise RuntimeError("CPython DictInMapping views differ from Sage")
    if view.get(0) != 1 or view.get(2, "x") != "x" or view != {0: 1}:
        raise RuntimeError("CPython DictInMapping mixins differ from Sage")
    try:
        view[2] = 3
    except TypeError as error:
        if str(error) != "'DictInMapping' object does not support item assignment":
            raise RuntimeError("CPython assignment error differs") from error
    else:
        raise RuntimeError("CPython immutable mapping accepted assignment")

    cold = benchmark["ladders"]["cold"]
    if (
        statistics.median(
            [
                cold["minimumMilliseconds"],
                cold["medianMilliseconds"],
                cold["maximumMilliseconds"],
            ]
        )
        != cold["medianMilliseconds"]
    ):
        raise RuntimeError("cold benchmark summary is inconsistent")
    print("Conway evidence passed: 15 operations, 42 occurrences, 47,090 records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

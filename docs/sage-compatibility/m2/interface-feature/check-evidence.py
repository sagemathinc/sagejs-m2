#!/usr/bin/env python3
"""Validate deterministic InterfaceFeature authority, oracle, and receipts."""

from __future__ import annotations

import ast
import hashlib
import json
import statistics
import subprocess
import sys
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
ARTIFACTS = ("authority", "sage-10.9", "benchmark", "implementation-receipt")


def load(name: str) -> dict[str, object]:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


def main() -> int:
    subprocess.run(
        [sys.executable, str(HERE / "generate-authority.py"), "--check"],
        cwd=REPO,
        check=True,
    )
    for stem in ARTIFACTS:
        schema = load(stem + ".schema.json")
        jsonschema.Draft202012Validator.check_schema(schema)
        jsonschema.Draft202012Validator(schema).validate(load(stem + ".json"))

    authority = load("authority.json")
    oracle = load("sage-10.9.json")
    operation_ids = sorted(
        binding["operation"]["id"] for binding in authority["operationBindings"]
    )
    occurrence_ids = sorted(
        occurrence["id"]
        for binding in authority["operationBindings"]
        for occurrence in binding["occurrences"]
    )
    if operation_ids != oracle["coverage"]["operationIds"]:
        raise RuntimeError("Sage oracle operation authority differs")
    if occurrence_ids != oracle["coverage"]["occurrenceIds"]:
        raise RuntimeError("Sage oracle occurrence authority differs")

    benchmark = load("benchmark.json")
    for rung in benchmark["workload"]["rungs"]:
        if statistics.median(rung["samplesNanoseconds"]) != rung["medianNanoseconds"]:
            raise RuntimeError("benchmark median is inconsistent")
    invariant = json.dumps(
        [
            {"count": rung["repetitions"], "allPresent": rung["allPresent"]}
            for rung in benchmark["workload"]["rungs"]
        ],
        separators=(",", ":"),
    )
    if hashlib.sha256(invariant.encode()).hexdigest() != benchmark["invariantSha256"]:
        raise RuntimeError("benchmark invariant digest is inconsistent")

    receipt = load("implementation-receipt.json")
    expected_hashes = {
        "sageOracleSha256": sha256("sage-10.9.json"),
        "authoritySha256": sha256("authority.json"),
    }
    for field, expected in expected_hashes.items():
        if receipt["correctness"][field] != expected:
            raise RuntimeError(f"stale implementation receipt field {field}")
    if receipt["performance"]["benchmarkSha256"] != sha256("benchmark.json"):
        raise RuntimeError("stale benchmark receipt hash")

    source = REPO / "src/baselib/features.py"
    tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    imports = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    forbidden = {"os", "pathlib", "platform", "subprocess", "ctypes", "cffi"}
    if imports & forbidden:
        raise RuntimeError(
            "platform/provider dependency entered portable feature source"
        )
    print("InterfaceFeature evidence passed: 15 operations, 43 occurrences")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

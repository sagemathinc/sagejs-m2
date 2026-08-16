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
ARTIFACTS = (
    "authority",
    "sage-10.9",
    "benchmark",
    "platform-ci",
    "implementation-receipt",
)


def load(name: str) -> dict[str, object]:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


def git_bytes(commit: str, path: str) -> bytes:
    return subprocess.run(
        ["git", "show", f"{commit}:{path}"],
        cwd=REPO,
        check=True,
        capture_output=True,
    ).stdout


def check_git_receipt(commit: str, receipt: dict[str, object]) -> None:
    path = str(receipt["path"])
    content = git_bytes(commit, path)
    blob = subprocess.run(
        ["git", "rev-parse", f"{commit}:{path}"],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if len(content) != receipt["bytes"]:
        raise RuntimeError(f"stale byte count for {commit}:{path}")
    if hashlib.sha256(content).hexdigest() != receipt["sha256"]:
        raise RuntimeError(f"stale SHA-256 for {commit}:{path}")
    if blob != receipt["gitBlob"]:
        raise RuntimeError(f"stale Git blob for {commit}:{path}")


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

    integration = receipt["integration"]
    expected_integration_paths = {
        "src/baselib/features.py",
        "tools/self.js",
        "test/features.cjs",
        "architecture/package-graph.json",
        "pyrightconfig.json",
    }
    integration_paths = {item["path"] for item in integration["receipts"]}
    if integration_paths != expected_integration_paths:
        raise RuntimeError("integration receipt path set differs")
    if len(integration["receipts"]) != len(integration_paths):
        raise RuntimeError("integration receipts contain duplicate paths")
    for item in integration["receipts"]:
        check_git_receipt(integration["commit"], item)

    platform_ci = load("platform-ci.json")
    platform = receipt["platformCi"]
    if platform["receiptSha256"] != sha256("platform-ci.json"):
        raise RuntimeError("stale platform CI receipt hash")
    check_git_receipt(platform_ci["run"]["headSha"], platform["workflow"])
    if platform_ci["run"]["id"] != platform["runId"]:
        raise RuntimeError("platform CI run differs from implementation receipt")
    if platform_ci["run"]["url"] != platform["runUrl"]:
        raise RuntimeError("platform CI URL differs from implementation receipt")
    if platform_ci["run"]["headSha"] != platform["headCommit"]:
        raise RuntimeError("platform CI head differs from implementation receipt")
    if platform["headCommit"] != integration["commit"]:
        raise RuntimeError("platform CI did not test the receipted integration commit")
    if platform["workflow"]["path"] != ".github/workflows/m2-interface-feature.yml":
        raise RuntimeError("platform CI workflow receipt path differs")

    for ancestor, descendant, label in (
        (
            receipt["review"]["secondIndependentReview"]["tip"],
            integration["commit"],
            "independent review tip",
        ),
        (integration["commit"], "HEAD", "integration commit"),
    ):
        result = subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=REPO,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"{label} is not in the accepted ancestry")

    expected_jobs = {
        "InterfaceFeature semantics (linux-x64)": platform["linuxJobId"],
        "InterfaceFeature semantics (windows-x64-native)": platform["windowsJobId"],
    }
    expected_steps = {
        "Build current source": 8,
        "Validate strict mathematical source": 9,
        "Run InterfaceFeature differential tests": 10,
        "Verify exact InterfaceFeature evidence": 11,
        "Verify package ownership and architecture budgets": 12,
    }
    if platform_ci["run"]["status"] != "completed" or platform_ci["run"]["conclusion"] != "success":
        raise RuntimeError("platform CI run did not complete successfully")
    for job in platform_ci["jobs"]:
        name = job["name"]
        if name not in expected_jobs or job["id"] != expected_jobs[name]:
            raise RuntimeError(f"unexpected platform CI job: {name}")
        if job["status"] != "completed" or job["conclusion"] != "success":
            raise RuntimeError(f"platform CI job failed: {name}")
        steps = {step["name"]: step for step in job["requiredSteps"]}
        if set(steps) != set(expected_steps):
            raise RuntimeError(f"platform CI step set differs: {name}")
        if any(steps[step]["number"] != number for step, number in expected_steps.items()):
            raise RuntimeError(f"platform CI step numbers differ: {name}")
        if any(
            step["status"] != "completed" or step["conclusion"] != "success"
            for step in steps.values()
        ):
            raise RuntimeError(f"required platform CI step failed: {name}")
        expected_url = (
            "https://github.com/sagemathinc/sagejs/actions/runs/31950964206/job/"
            f"{job['id']}"
        )
        if job["url"] != expected_url:
            raise RuntimeError(f"platform CI job URL differs: {name}")

    if set(expected_jobs.values()) != {job["id"] for job in platform_ci["jobs"]}:
        raise RuntimeError("platform CI jobs are incomplete")
    if not receipt["compatibilityAccepted"] or receipt["remainingIntegration"]:
        raise RuntimeError("accepted receipt retains unresolved integration work")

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

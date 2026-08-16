#!/usr/bin/env python3
"""Validate the immutable PlotMisc platform-CI receipt."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def git(*args: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True)
    return result.stdout if binary else result.stdout.decode().strip()


def main() -> int:
    receipt = json.loads((HERE / "platform-ci.json").read_text())
    schema = json.loads((HERE / "platform-ci.schema.json").read_text())
    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(receipt)

    expected_times = {
        "createdAt": "2026-08-16T15:32:49Z",
        "startedAt": "2026-08-16T15:32:49Z",
        "updatedAt": "2026-08-16T15:44:46Z",
    }
    if any(receipt["run"][key] != value for key, value in expected_times.items()):
        raise RuntimeError("platform CI run timestamps differ")

    head = receipt["run"]["headSha"]
    expected_paths = {
        ".github/workflows/m2-plot-misc.yml",
        "src/baselib/graphics.py",
        "docs/sage-compatibility/m2/implementations/clu-001307/test-sagejs.cjs",
        "docs/sage-compatibility/m2/implementations/clu-001307/scope.json",
        "architecture/package-graph.json",
        "pyrightconfig.json",
    }
    paths = [item["path"] for item in receipt["testedReceipts"]]
    if set(paths) != expected_paths or len(paths) != len(set(paths)):
        raise RuntimeError("tested CI receipt paths differ or contain duplicates")
    for item in receipt["testedReceipts"]:
        data = git("show", f"{head}:{item['path']}", binary=True)
        if len(data) != item["bytes"]:
            raise RuntimeError(f"byte count differs: {item['path']}")
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise RuntimeError(f"SHA-256 differs: {item['path']}")
        if git("rev-parse", f"{head}:{item['path']}") != item["gitBlob"]:
            raise RuntimeError(f"Git blob differs: {item['path']}")

    review = receipt["review"]
    for ancestor, descendant in (
        (review["integratedSemanticCommit"], head),
        (review["integratedEvidenceCommit"], head),
        (head, "HEAD"),
    ):
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=REPO,
            check=True,
        )
    for path in (
        "src/baselib/graphics.py",
        "docs/sage-compatibility/m2/implementations/clu-001307/test-sagejs.cjs",
        "docs/sage-compatibility/m2/implementations/clu-001307/scope.json",
    ):
        if git("rev-parse", f"{review['reviewedSemanticTip']}:{path}") != git(
            "rev-parse", f"{review['integratedSemanticCommit']}:{path}"
        ):
            raise RuntimeError(f"reviewed semantic blob differs: {path}")
    for path in (
        "docs/sage-compatibility/m2/implementations/clu-001307/evidence.json",
        "docs/sage-compatibility/m2/implementations/clu-001307/README.md",
    ):
        if git("rev-parse", f"{review['reviewedTip']}:{path}") != git(
            "rev-parse", f"{review['integratedEvidenceCommit']}:{path}"
        ):
            raise RuntimeError(f"reviewed evidence blob differs: {path}")

    expected_jobs = {
        "Plot misc semantics (linux-x64)": {
            "id": 95186562824,
            "startedAt": "2026-08-16T15:32:51Z",
            "completedAt": "2026-08-16T15:38:10Z",
        },
        "Plot misc semantics (windows-x64-native)": {
            "id": 95186562863,
            "startedAt": "2026-08-16T15:32:55Z",
            "completedAt": "2026-08-16T15:41:50Z",
        },
        "Plot misc semantics (linux-arm64)": {
            "id": 95186562911,
            "startedAt": "2026-08-16T15:32:54Z",
            "completedAt": "2026-08-16T15:44:46Z",
        },
        "Plot misc semantics (macos-arm64)": {
            "id": 95186563043,
            "startedAt": "2026-08-16T15:32:52Z",
            "completedAt": "2026-08-16T15:44:11Z",
        },
    }
    expected_steps = {
        "Build current source": 12,
        "Validate strict mathematical source": 13,
        "Run the plot-misc differential test": 14,
        "Verify exact plot-misc authority": 15,
        "Verify package ownership and architecture budgets": 16,
    }
    jobs = {job["name"]: job for job in receipt["jobs"]}
    if set(jobs) != set(expected_jobs):
        raise RuntimeError("platform CI job set differs")
    for name, expected_job in expected_jobs.items():
        job = jobs[name]
        job_id = expected_job["id"]
        if job["id"] != job_id:
            raise RuntimeError(f"platform CI job ID differs: {name}")
        if any(job[key] != expected_job[key] for key in ("startedAt", "completedAt")):
            raise RuntimeError(f"platform CI job timestamps differ: {name}")
        expected_url = f"{receipt['run']['url']}/job/{job_id}"
        if job["url"] != expected_url:
            raise RuntimeError(f"platform CI job URL differs: {name}")
        steps = {step["name"]: step for step in job["requiredSteps"]}
        if set(steps) != set(expected_steps):
            raise RuntimeError(f"platform CI step set differs: {name}")
        if any(steps[key]["number"] != value for key, value in expected_steps.items()):
            raise RuntimeError(f"platform CI step number differs: {name}")

    evidence = json.loads((HERE / "evidence.json").read_text())
    platform = evidence["platformValidation"]
    linux = platform["linux-x64"]
    linux_arm = platform["linux-arm64"]
    windows = platform["windows-x64"]
    macos = platform["macos-arm64"]
    expected_commands = [
        "pnpm test:baselib:strict",
        "node --test docs/sage-compatibility/m2/implementations/clu-001307/test-sagejs.cjs",
        "python -m unittest docs/sage-compatibility/m2/implementations/clu-001307/test-scope.py",
        "pnpm architecture:check",
    ]
    if linux["commands"] != expected_commands:
        raise RuntimeError("Linux CI command claims differ from the workflow")
    if (
        linux["runId"] != receipt["run"]["id"]
        or linux["jobId"] != expected_jobs["Plot misc semantics (linux-x64)"]["id"]
        or linux["commit"] != head
        or windows["runId"] != receipt["run"]["id"]
        or windows["jobId"]
        != expected_jobs["Plot misc semantics (windows-x64-native)"]["id"]
        or windows["headCommit"] != head
        or linux_arm["runId"] != receipt["run"]["id"]
        or linux_arm["jobId"]
        != expected_jobs["Plot misc semantics (linux-arm64)"]["id"]
        or linux_arm["headCommit"] != head
        or macos["runId"] != receipt["run"]["id"]
        or macos["jobId"] != expected_jobs["Plot misc semantics (macos-arm64)"]["id"]
        or macos["headCommit"] != head
    ):
        raise RuntimeError("evidence platform mappings differ from the CI receipt")
    if (
        linux_arm["status"] != "passed-github-actions"
        or macos["status"] != "passed-github-actions"
        or evidence["finalDisposition"] != "accepted-implementation"
        or evidence["compatibilityAccepted"] is not True
        or evidence["gates"]["exactPlatformCiReceipt"] is not True
        or evidence["gates"]["independentReviewApproved"] is not True
        or evidence["gates"]["eligibleForFinalDisposition"] is not True
    ):
        raise RuntimeError("accepted platform/final-disposition state differs")

    print(
        "PlotMisc platform CI receipt passed: Linux x64/ARM64, native Windows x64, and macOS ARM64"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

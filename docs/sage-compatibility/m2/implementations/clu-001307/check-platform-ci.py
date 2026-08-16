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
REVIEWED_TIP = "fb0103035a191f5435736d35ad2d0286d374438f"
REVIEWED_SEMANTIC_TIP = "a211674cff1b7e03728663e2c2365cdd92ae7494"
INTEGRATED_SEMANTIC_COMMIT = "bffedcce5e3dee5078609f346180814db79db429"
INTEGRATED_EVIDENCE_COMMIT = "d840fcbcd333bc095cb76d52b64f8349802f1f02"


def git(*args: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True)
    return result.stdout if binary else result.stdout.decode().strip()


def main() -> int:
    receipt = json.loads((HERE / "platform-ci.json").read_text())
    schema = json.loads((HERE / "platform-ci.schema.json").read_text())
    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(receipt)

    acceptance_review = json.loads((HERE / "acceptance-review.json").read_text())
    acceptance_schema = json.loads((HERE / "acceptance-review.schema.json").read_text())
    jsonschema.Draft202012Validator(acceptance_schema).validate(acceptance_review)
    reviewed_tip = acceptance_review["reviewedTip"]
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", reviewed_tip, "HEAD"],
        cwd=REPO,
        check=True,
    )
    expected_review_paths = {
        "docs/sage-compatibility/m2/implementations/clu-001307/check-platform-ci.py",
        "docs/sage-compatibility/m2/implementations/clu-001307/platform-ci.json",
        "docs/sage-compatibility/m2/implementations/clu-001307/platform-ci.schema.json",
        "docs/sage-compatibility/m2/implementations/clu-001307/evidence.json",
    }
    review_paths = [item["path"] for item in acceptance_review["artifactReceipts"]]
    if set(review_paths) != expected_review_paths or len(review_paths) != len(
        set(review_paths)
    ):
        raise RuntimeError("acceptance review artifact set differs")
    for item in acceptance_review["artifactReceipts"]:
        data = git("show", f"{reviewed_tip}:{item['path']}", binary=True)
        if len(data) != item["bytes"]:
            raise RuntimeError(f"acceptance-review byte count differs: {item['path']}")
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise RuntimeError(f"acceptance-review SHA-256 differs: {item['path']}")
        if git("rev-parse", f"{reviewed_tip}:{item['path']}") != item["gitBlob"]:
            raise RuntimeError(f"acceptance-review Git blob differs: {item['path']}")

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
    expected_review_commits = {
        "reviewedTip": REVIEWED_TIP,
        "reviewedSemanticTip": REVIEWED_SEMANTIC_TIP,
        "integratedSemanticCommit": INTEGRATED_SEMANTIC_COMMIT,
        "integratedEvidenceCommit": INTEGRATED_EVIDENCE_COMMIT,
    }
    if any(review[key] != value for key, value in expected_review_commits.items()):
        raise RuntimeError("pinned independent review commits differ")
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
    reviewed_evidence = json.loads(
        git(
            "show",
            f"{review['reviewedTip']}:docs/sage-compatibility/m2/implementations/clu-001307/evidence.json",
        )
    )
    acceptance_keys = {
        "progressDisposition",
        "finalDisposition",
        "compatibilityAccepted",
        "review",
        "platformValidation",
        "gates",
    }
    semantic_evidence = {
        key: value for key, value in evidence.items() if key not in acceptance_keys
    }
    reviewed_semantic_evidence = {
        key: value
        for key, value in reviewed_evidence.items()
        if key not in acceptance_keys
    }
    if semantic_evidence != reviewed_semantic_evidence:
        raise RuntimeError("semantic evidence differs from the reviewed tip")
    expected_review = {
        "status": "independent-re-review-approved",
        "blockedTip": "a608982d9532c39dc3511303007cd8361e269c63",
        "blockersResolved": [
            "CallableExpression-only formal argument authority with duck adversarial oracle",
            "non-string linestyle AttributeError instead of string coercion",
            "deterministic exact 4-operation/4-occurrence authority scope and complete receipts",
        ],
        "correctedSemanticTip": REVIEWED_SEMANTIC_TIP,
        "reviewer": review["reviewer"],
        "reviewCommit": REVIEWED_TIP,
        "reviewDisposition": review["decision"],
    }
    if evidence["review"] != expected_review:
        raise RuntimeError("independent semantic review evidence differs")
    platform = evidence["platformValidation"]
    expected_commands = [
        "pnpm test:baselib:strict",
        "node --test docs/sage-compatibility/m2/implementations/clu-001307/test-sagejs.cjs",
        "python -m unittest docs/sage-compatibility/m2/implementations/clu-001307/test-scope.py",
        "pnpm architecture:check",
    ]
    run_id = receipt["run"]["id"]
    run_url = receipt["run"]["url"]
    expected_platform = {
        "required": ["linux-x64", "linux-arm64", "windows-x64", "macos-arm64"],
        "linux-x64": {
            "status": "passed-github-actions",
            "commit": head,
            "host": "GitHub Actions ubuntu-24.04",
            "runId": run_id,
            "jobId": expected_jobs["Plot misc semantics (linux-x64)"]["id"],
            "runUrl": run_url,
            "commands": expected_commands,
        },
        "linux-arm64": {
            "status": "passed-github-actions",
            "runId": run_id,
            "jobId": expected_jobs["Plot misc semantics (linux-arm64)"]["id"],
            "runUrl": run_url,
            "headCommit": head,
        },
        "windows-x64": {
            "status": "passed-native-github-actions",
            "nativeWindowsRequired": True,
            "runId": run_id,
            "jobId": expected_jobs["Plot misc semantics (windows-x64-native)"]["id"],
            "runUrl": run_url,
            "headCommit": head,
        },
        "macos-arm64": {
            "status": "passed-github-actions",
            "runId": run_id,
            "jobId": expected_jobs["Plot misc semantics (macos-arm64)"]["id"],
            "runUrl": run_url,
            "headCommit": head,
        },
    }
    if platform != expected_platform:
        raise RuntimeError("complete evidence platform matrix differs from CI receipt")
    expected_gates = dict(reviewed_evidence["gates"])
    expected_gates.update(
        {
            "exactPlatformCiReceipt": True,
            "independentReviewApproved": True,
            "eligibleForFinalDisposition": True,
        }
    )
    if (
        evidence["progressDisposition"] != "accepted-implementation"
        or evidence["finalDisposition"] != "accepted-implementation"
        or evidence["compatibilityAccepted"] is not True
        or evidence["gates"] != expected_gates
    ):
        raise RuntimeError("accepted platform/final-disposition state differs")

    print(
        "PlotMisc platform CI receipt passed: Linux x64/ARM64, native Windows x64, and macOS ARM64"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

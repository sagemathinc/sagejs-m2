#!/usr/bin/env python3
"""Fail-closed validation for the Puiseux four-platform CI receipt."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import jsonschema


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
RECEIPT = HERE / "platform-ci.json"
SCHEMA = HERE / "platform-ci.schema.json"
RUN_ID = 31968592435
RUN_HEAD = "3677a6fe3041d471cee8e817f0b3a2c2ac9c1591"
REVIEWED_SEMANTIC_TIP = "810859b76eaec2d8a46810a6724a10a0fb124f56"
REVIEW_RECEIPT_COMMIT = "d6a1ca434d06472f5638221a53e57480fe0163e2"
INTEGRATED_IMPLEMENTATION_COMMIT = "b5629189bf2082d955358fdb7ff551cabad96176"
INTEGRATION_TIP = "f6ff66fe5399b0ff0ac7009c54b9c7108c557931"
REVIEW_RECEIPT_PATH = (
    "docs/sage-compatibility/m2/feasibility/clu-004868/review-receipt.json"
)
RUN = {
    "id": RUN_ID,
    "number": 4,
    "event": "push",
    "headBranch": "agent/sage-compatibility-m2-pilot",
    "headSha": RUN_HEAD,
    "name": "M2 Puiseux series platform validation",
    "status": "completed",
    "conclusion": "success",
    "url": "https://github.com/sagemathinc/sagejs/actions/runs/31968592435",
    "createdAt": "2026-08-16T19:46:47Z",
    "startedAt": "2026-08-16T19:46:47Z",
    "updatedAt": "2026-08-16T19:55:50Z",
}
SEMANTIC_REVIEW = {
    "reviewerRole": "independent-implementation-reviewer",
    "decision": "accepted",
    "reviewedTip": REVIEWED_SEMANTIC_TIP,
    "reviewReceiptCommit": REVIEW_RECEIPT_COMMIT,
    "reviewReceiptPath": REVIEW_RECEIPT_PATH,
}
INTEGRATION = {
    "integratedImplementationCommit": INTEGRATED_IMPLEMENTATION_COMMIT,
    "runHeadCommit": RUN_HEAD,
    "integrationTip": INTEGRATION_TIP,
}
ACCEPTED_PLATFORM_REVIEW = {
    "decision": "accepted",
    "reviewer": "/root/m2_clu_002494",
    "reviewedCandidate": "778c2ab26e62f98d3b908afeaf636f9bed30912e",
    "verdict": (
        "APPROVE corrected Puiseux platform-acceptance candidate exact SHA "
        "778c2ab26e62f98d3b908afeaf636f9bed30912e. Exact delta only removes "
        "the two flagged EOF blank lines and adds repo-root test import "
        "hardening; receipt/schema parsed semantics unchanged. Checker passes; "
        "both repo-root and discovery unittests 7/7; full f6ff66fe..tip "
        "diff-check and parallel:check pass. Prior substantive live run, tuple, "
        "ancestry/immutability, schema/FormatChecker, and adversarial review "
        "remains valid; no blockers."
    ),
}
PLATFORMS = {
    "linux-arm64": {
        "runnerLabel": "ubuntu-24.04-arm",
        "id": 95217418403,
        "name": "Puiseux series (linux-arm64)",
        "startedAt": "2026-08-16T19:46:51Z",
        "completedAt": "2026-08-16T19:52:08Z",
    },
    "linux-x64": {
        "runnerLabel": "ubuntu-24.04",
        "id": 95217418383,
        "name": "Puiseux series (linux-x64)",
        "startedAt": "2026-08-16T19:46:50Z",
        "completedAt": "2026-08-16T19:52:48Z",
    },
    "macos-arm64": {
        "runnerLabel": "macos-14",
        "id": 95217418342,
        "name": "Puiseux series (macos-arm64)",
        "startedAt": "2026-08-16T19:46:50Z",
        "completedAt": "2026-08-16T19:51:13Z",
    },
    "windows-x64-native": {
        "runnerLabel": "windows-2025",
        "id": 95217418407,
        "name": "Puiseux series (windows-x64-native)",
        "startedAt": "2026-08-16T19:46:49Z",
        "completedAt": "2026-08-16T19:55:49Z",
    },
}
STEPS = {
    11: "Build current source",
    12: "Validate strict mathematical source",
    13: "Run Puiseux and power-series differential tests",
    14: "Verify exact Puiseux evidence",
    15: "Verify package ownership and architecture budgets",
}
STEP_TIMES = {
    "linux-arm64": [
        ("2026-08-16T19:47:56Z", "2026-08-16T19:51:29Z"),
        ("2026-08-16T19:51:29Z", "2026-08-16T19:51:44Z"),
        ("2026-08-16T19:51:44Z", "2026-08-16T19:51:57Z"),
        ("2026-08-16T19:51:57Z", "2026-08-16T19:52:01Z"),
        ("2026-08-16T19:52:01Z", "2026-08-16T19:52:06Z"),
    ],
    "linux-x64": [
        ("2026-08-16T19:48:00Z", "2026-08-16T19:52:02Z"),
        ("2026-08-16T19:52:02Z", "2026-08-16T19:52:18Z"),
        ("2026-08-16T19:52:18Z", "2026-08-16T19:52:34Z"),
        ("2026-08-16T19:52:34Z", "2026-08-16T19:52:38Z"),
        ("2026-08-16T19:52:38Z", "2026-08-16T19:52:44Z"),
    ],
    "macos-arm64": [
        ("2026-08-16T19:47:47Z", "2026-08-16T19:50:39Z"),
        ("2026-08-16T19:50:39Z", "2026-08-16T19:50:52Z"),
        ("2026-08-16T19:50:52Z", "2026-08-16T19:51:03Z"),
        ("2026-08-16T19:51:03Z", "2026-08-16T19:51:06Z"),
        ("2026-08-16T19:51:06Z", "2026-08-16T19:51:09Z"),
    ],
    "windows-x64-native": [
        ("2026-08-16T19:50:07Z", "2026-08-16T19:54:29Z"),
        ("2026-08-16T19:54:29Z", "2026-08-16T19:54:46Z"),
        ("2026-08-16T19:54:46Z", "2026-08-16T19:55:03Z"),
        ("2026-08-16T19:55:03Z", "2026-08-16T19:55:09Z"),
        ("2026-08-16T19:55:09Z", "2026-08-16T19:55:16Z"),
    ],
}
TESTED_PATHS = {
    ".github/workflows/m2-puiseux-series.yml",
    "architecture/package-graph.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/README.md",
    "docs/sage-compatibility/m2/feasibility/clu-004868/assessment.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/assessment.schema.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/benchmark_sage.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/benchmark_workload.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/generate_assessment.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/generate_scope.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/measure_sage.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/measure_sagejs.cjs",
    "docs/sage-compatibility/m2/feasibility/clu-004868/probe_case.py",
    REVIEW_RECEIPT_PATH,
    "docs/sage-compatibility/m2/feasibility/clu-004868/sage-benchmark.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/sage-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/sagejs-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/sagejs-time.txt",
    "docs/sage-compatibility/m2/feasibility/clu-004868/scope.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/semantic-cases.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/test_implementation.py",
    "pyrightconfig.json",
    "src/baselib/series.py",
    "src/lib/sage/rings/puiseux_series_ring.py",
    "test/series.cjs",
}
REVIEWED_PATHS = {
    "src/lib/sage/rings/puiseux_series_ring.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/semantic-cases.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/probe_case.py",
    "docs/sage-compatibility/m2/feasibility/clu-004868/sage-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/sage-benchmark.json",
    "docs/sage-compatibility/m2/feasibility/clu-004868/sagejs-measurement.json",
}


def git(*args: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(
        ["git", *args], cwd=REPO, check=True, capture_output=True
    )
    return result.stdout if binary else result.stdout.decode().strip()


def validate(receipt: dict[str, object]) -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(receipt)

    if receipt["run"] != RUN:
        raise RuntimeError("run identity or timestamps drifted")
    if receipt["semanticReview"] != SEMANTIC_REVIEW:
        raise RuntimeError("semantic review identity drifted")
    if receipt["integration"] != INTEGRATION:
        raise RuntimeError("integration boundary drifted")
    if receipt["platformAcceptance"] != ACCEPTED_PLATFORM_REVIEW:
        raise RuntimeError("platform acceptance review drifted")

    jobs = {row["platform"]: row for row in receipt["jobs"]}
    if set(jobs) != set(PLATFORMS) or len(jobs) != len(receipt["jobs"]):
        raise RuntimeError("platform job set is not exact")
    for platform, expected in PLATFORMS.items():
        row = jobs[platform]
        if {key: row[key] for key in expected} != expected:
            raise RuntimeError(f"platform job metadata drifted: {platform}")
        if row["labels"] != [expected["runnerLabel"]]:
            raise RuntimeError(f"platform job labels drifted: {platform}")
        if row["status"] != "completed" or row["conclusion"] != "success":
            raise RuntimeError(f"platform job did not succeed: {platform}")
        expected_url = (
            f"https://github.com/sagemathinc/sagejs/actions/runs/{RUN_ID}/job/"
            f"{expected['id']}"
        )
        if row["url"] != expected_url:
            raise RuntimeError(f"platform job URL drifted: {platform}")
        job_steps = {step["number"]: step for step in row["requiredSteps"]}
        if set(job_steps) != set(STEPS) or len(job_steps) != len(
            row["requiredSteps"]
        ):
            raise RuntimeError(f"platform step set drifted: {platform}")
        for index, number in enumerate(STEPS):
            expected_step = {
                "number": number,
                "name": STEPS[number],
                "status": "completed",
                "conclusion": "success",
                "startedAt": STEP_TIMES[platform][index][0],
                "completedAt": STEP_TIMES[platform][index][1],
            }
            if job_steps[number] != expected_step:
                raise RuntimeError(
                    f"platform step metadata drifted: {platform}/{number}"
                )

    steps = {row["number"]: row["name"] for row in receipt["requiredSteps"]}
    if steps != STEPS or len(steps) != len(receipt["requiredSteps"]):
        raise RuntimeError("required CI step set is not exact")

    files = {row["path"]: row for row in receipt["testedFileReceipts"]}
    if set(files) != TESTED_PATHS or len(files) != len(
        receipt["testedFileReceipts"]
    ):
        raise RuntimeError("tested file receipt set is not exact")
    for path, row in files.items():
        data = git("show", f"{RUN_HEAD}:{path}", binary=True)
        if row["gitBlob"] != git("rev-parse", f"{RUN_HEAD}:{path}"):
            raise RuntimeError(f"Git blob drifted: {path}")
        if row["bytes"] != len(data):
            raise RuntimeError(f"byte count drifted: {path}")
        if row["sha256"] != hashlib.sha256(data).hexdigest():
            raise RuntimeError(f"SHA-256 drifted: {path}")

    review = json.loads(git("show", f"{REVIEW_RECEIPT_COMMIT}:{REVIEW_RECEIPT_PATH}"))
    if (
        review["reviewerRole"] != SEMANTIC_REVIEW["reviewerRole"]
        or review["currentDecision"] != SEMANTIC_REVIEW["decision"]
        or review["currentReviewedTip"] != REVIEWED_SEMANTIC_TIP
    ):
        raise RuntimeError("semantic review receipt content drifted")

    for ancestor, descendant in (
        (REVIEWED_SEMANTIC_TIP, REVIEW_RECEIPT_COMMIT),
        (REVIEW_RECEIPT_COMMIT, INTEGRATED_IMPLEMENTATION_COMMIT),
        (INTEGRATED_IMPLEMENTATION_COMMIT, RUN_HEAD),
        (RUN_HEAD, INTEGRATION_TIP),
        (INTEGRATION_TIP, "HEAD"),
    ):
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=REPO,
            check=True,
        )
    for path in REVIEWED_PATHS:
        if git("rev-parse", f"{REVIEWED_SEMANTIC_TIP}:{path}") != git(
            "rev-parse", f"{RUN_HEAD}:{path}"
        ):
            raise RuntimeError(f"reviewed semantic artifact drifted: {path}")


def main() -> int:
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    validate(receipt)
    print(
        "Puiseux platform CI receipt passed: Linux x64/ARM64, native Windows "
        "x64, and macOS ARM64; independent acceptance review is bound"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

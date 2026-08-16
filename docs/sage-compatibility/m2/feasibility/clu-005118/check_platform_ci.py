#!/usr/bin/env python3
"""Fail-closed validation for the PQ-tree four-platform CI receipt."""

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
RUN_ID = 31964566198
RUN_HEAD = "4185547191f93270dce5af552f113efd4ec91826"
REVIEWED_SEMANTIC_TIP = "e27454db246e6222f628f7afba3f4a782aff0936"
INTEGRATED_SEMANTIC_COMMIT = "2b871e12b286c48f8ebbfe76d6702df6bc483e59"
INTEGRATED_EVIDENCE_COMMIT = "e76de15a1ad59a4ecd6fb844839c565d954840b4"
INTEGRATION_BASE = "5bd8d8f0dc55c592f2aae29ab8599c8a9ddea825"
SEMANTIC_REVIEW = {
    "reviewer": "/root/review_pq_trees",
    "decision": "APPROVE",
    "reviewedTip": REVIEWED_SEMANTIC_TIP,
    "verdict": (
        "PQ-tree exact-tip independent review: APPROVE "
        "e27454db246e6222f628f7afba3f4a782aff0936 as an implementation "
        "candidate for integration (not yet final accepted M2 because native "
        "Windows x64/Linux arm64/macOS arm64 CI and integration "
        "registry/manifest work remain, exactly as receipt states)."
    ),
}
RUN_TIMES = {
    "createdAt": "2026-08-16T18:25:53Z",
    "startedAt": "2026-08-16T18:25:53Z",
    "updatedAt": "2026-08-16T18:32:05Z",
}
PLATFORMS = {
    "linux-arm64": {
        "runnerLabel": "ubuntu-24.04-arm",
        "id": 95207626354,
        "name": "PQ trees (linux-arm64)",
        "startedAt": "2026-08-16T18:25:58Z",
        "completedAt": "2026-08-16T18:30:18Z",
    },
    "linux-x64": {
        "runnerLabel": "ubuntu-24.04",
        "id": 95207626364,
        "name": "PQ trees (linux-x64)",
        "startedAt": "2026-08-16T18:25:56Z",
        "completedAt": "2026-08-16T18:30:40Z",
    },
    "windows-x64-native": {
        "runnerLabel": "windows-2025",
        "id": 95207626413,
        "name": "PQ trees (windows-x64-native)",
        "startedAt": "2026-08-16T18:25:56Z",
        "completedAt": "2026-08-16T18:32:05Z",
    },
    "macos-arm64": {
        "runnerLabel": "macos-14",
        "id": 95207626436,
        "name": "PQ trees (macos-arm64)",
        "startedAt": "2026-08-16T18:25:56Z",
        "completedAt": "2026-08-16T18:30:30Z",
    },
}
STEPS = {
    8: "Build current source",
    9: "Validate strict mathematical source",
    10: "Run PQ-tree differential tests",
    11: "Verify exact PQ-tree evidence",
    12: "Verify package ownership and architecture budgets",
}
STEP_TIMES = {
    "linux-arm64": [
        ("2026-08-16T18:26:33Z", "2026-08-16T18:29:46Z"),
        ("2026-08-16T18:29:46Z", "2026-08-16T18:30:02Z"),
        ("2026-08-16T18:30:02Z", "2026-08-16T18:30:05Z"),
        ("2026-08-16T18:30:05Z", "2026-08-16T18:30:11Z"),
        ("2026-08-16T18:30:11Z", "2026-08-16T18:30:15Z"),
    ],
    "linux-x64": [
        ("2026-08-16T18:26:29Z", "2026-08-16T18:30:06Z"),
        ("2026-08-16T18:30:06Z", "2026-08-16T18:30:21Z"),
        ("2026-08-16T18:30:21Z", "2026-08-16T18:30:25Z"),
        ("2026-08-16T18:30:25Z", "2026-08-16T18:30:33Z"),
        ("2026-08-16T18:30:33Z", "2026-08-16T18:30:38Z"),
    ],
    "windows-x64-native": [
        ("2026-08-16T18:27:12Z", "2026-08-16T18:31:17Z"),
        ("2026-08-16T18:31:17Z", "2026-08-16T18:31:34Z"),
        ("2026-08-16T18:31:34Z", "2026-08-16T18:31:39Z"),
        ("2026-08-16T18:31:39Z", "2026-08-16T18:31:50Z"),
        ("2026-08-16T18:31:50Z", "2026-08-16T18:31:58Z"),
    ],
    "macos-arm64": [
        ("2026-08-16T18:26:47Z", "2026-08-16T18:29:53Z"),
        ("2026-08-16T18:29:53Z", "2026-08-16T18:30:09Z"),
        ("2026-08-16T18:30:09Z", "2026-08-16T18:30:13Z"),
        ("2026-08-16T18:30:13Z", "2026-08-16T18:30:18Z"),
        ("2026-08-16T18:30:18Z", "2026-08-16T18:30:24Z"),
    ],
}
TESTED_PATHS = {
    ".github/workflows/m2-pq-trees.yml",
    "architecture/package-graph.json",
    "pyrightconfig.json",
    "src/lib/sage/graphs/pq_trees.py",
    "test/pq-trees.cjs",
    "docs/sage-compatibility/m2/feasibility/clu-005118/assessment.json",
    "docs/sage-compatibility/m2/feasibility/clu-005118/assessment.schema.json",
    "docs/sage-compatibility/m2/feasibility/clu-005118/generate_assessment.py",
    "docs/sage-compatibility/m2/feasibility/clu-005118/generate_scope.py",
    "docs/sage-compatibility/m2/feasibility/clu-005118/sage-10.9.json",
    "docs/sage-compatibility/m2/feasibility/clu-005118/sage-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-005118/sagejs-measurement.json",
    "docs/sage-compatibility/m2/feasibility/clu-005118/scope.json",
    "docs/sage-compatibility/m2/feasibility/clu-005118/test_implementation.py",
}
UNCHANGED_REVIEWED_PATHS = TESTED_PATHS - {
    ".github/workflows/m2-pq-trees.yml",
    "architecture/package-graph.json",
    "pyrightconfig.json",
    "src/lib/sage/graphs/pq_trees.py",
    "docs/sage-compatibility/m2/feasibility/clu-005118/assessment.json",
}


def git(*args: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(
        ["git", *args], cwd=REPO, check=True, capture_output=True
    )
    return result.stdout if binary else result.stdout.decode().strip()


def validate(receipt: dict[str, object]) -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(receipt)

    if {key: receipt["run"][key] for key in RUN_TIMES} != RUN_TIMES:
        raise RuntimeError("run timestamps drifted")
    if receipt["semanticReview"] != SEMANTIC_REVIEW:
        raise RuntimeError("semantic review approval drifted")
    expected_integration = {
        "integratedSemanticCommit": INTEGRATED_SEMANTIC_COMMIT,
        "integratedEvidenceCommit": INTEGRATED_EVIDENCE_COMMIT,
        "integrationBaseCommit": INTEGRATION_BASE,
    }
    if receipt["integration"] != expected_integration:
        raise RuntimeError("integration commit boundary drifted")

    jobs = {row["platform"]: row for row in receipt["jobs"]}
    if set(jobs) != set(PLATFORMS) or len(jobs) != len(receipt["jobs"]):
        raise RuntimeError("platform job set is not exact")
    for platform, expected in PLATFORMS.items():
        row = jobs[platform]
        actual = {key: row[key] for key in expected}
        if actual != expected:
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
            step = job_steps[number]
            expected_step = {
                "number": number,
                "name": STEPS[number],
                "status": "completed",
                "conclusion": "success",
                "startedAt": STEP_TIMES[platform][index][0],
                "completedAt": STEP_TIMES[platform][index][1],
            }
            if step != expected_step:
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

    for ancestor, descendant in (
        (REVIEWED_SEMANTIC_TIP, INTEGRATED_EVIDENCE_COMMIT),
        (INTEGRATED_SEMANTIC_COMMIT, INTEGRATED_EVIDENCE_COMMIT),
        (INTEGRATED_EVIDENCE_COMMIT, RUN_HEAD),
        (RUN_HEAD, INTEGRATION_BASE),
        (INTEGRATION_BASE, "HEAD"),
    ):
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", ancestor, descendant],
            cwd=REPO,
            check=True,
        )
    for path in UNCHANGED_REVIEWED_PATHS:
        if git("rev-parse", f"{REVIEWED_SEMANTIC_TIP}:{path}") != git(
            "rev-parse", f"{RUN_HEAD}:{path}"
        ):
            raise RuntimeError(f"reviewed semantic artifact drifted: {path}")


def main() -> int:
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    validate(receipt)
    print(
        "PQ-tree platform CI receipt passed: Linux x64/ARM64, native Windows "
        "x64, and macOS ARM64"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

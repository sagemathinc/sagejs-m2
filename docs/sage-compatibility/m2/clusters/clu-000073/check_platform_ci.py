#!/usr/bin/env python3
"""Fail-closed validation for the Conway four-platform CI receipt."""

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
RUN_HEAD = "13e81354b73fc8d911f67d7859e91bf06dd141eb"
REVIEWED_TIP = "f2c7d626f1c08bb6c4d787c4e8ac727df2da68b6"
PLATFORMS = {
    "linux-x64": ("ubuntu-24.04", 95202738162),
    "linux-arm64": ("ubuntu-24.04-arm", 95202738104),
    "windows-x64-native": ("windows-2025", 95202738118),
    "macos-arm64": ("macos-14", 95202738129),
}
RUN_TIMES = {
    "createdAt": "2026-08-16T17:46:07Z",
    "startedAt": "2026-08-16T17:46:07Z",
    "updatedAt": "2026-08-16T17:52:58Z",
}
JOB_DETAILS = {
    "linux-arm64": (
        "Conway polynomials (linux-arm64)",
        "2026-08-16T17:46:11Z",
        "2026-08-16T17:50:35Z",
    ),
    "windows-x64-native": (
        "Conway polynomials (windows-x64-native)",
        "2026-08-16T17:46:09Z",
        "2026-08-16T17:52:57Z",
    ),
    "macos-arm64": (
        "Conway polynomials (macos-arm64)",
        "2026-08-16T17:46:09Z",
        "2026-08-16T17:50:19Z",
    ),
    "linux-x64": (
        "Conway polynomials (linux-x64)",
        "2026-08-16T17:46:09Z",
        "2026-08-16T17:51:14Z",
    ),
}
STEPS = {
    8: "Build current source",
    9: "Validate strict mathematical source",
    10: "Run Conway polynomial differential tests",
    11: "Verify exact Conway evidence and packaged data",
    12: "Verify package ownership and architecture budgets",
}
STEP_TIMES = {
    "linux-arm64": [
        ("2026-08-16T17:46:43Z", "2026-08-16T17:49:57Z"),
        ("2026-08-16T17:49:57Z", "2026-08-16T17:50:13Z"),
        ("2026-08-16T17:50:13Z", "2026-08-16T17:50:22Z"),
        ("2026-08-16T17:50:22Z", "2026-08-16T17:50:28Z"),
        ("2026-08-16T17:50:28Z", "2026-08-16T17:50:33Z"),
    ],
    "windows-x64-native": [
        ("2026-08-16T17:47:28Z", "2026-08-16T17:51:54Z"),
        ("2026-08-16T17:51:54Z", "2026-08-16T17:52:15Z"),
        ("2026-08-16T17:52:15Z", "2026-08-16T17:52:30Z"),
        ("2026-08-16T17:52:30Z", "2026-08-16T17:52:41Z"),
        ("2026-08-16T17:52:41Z", "2026-08-16T17:52:49Z"),
    ],
    "macos-arm64": [
        ("2026-08-16T17:47:09Z", "2026-08-16T17:49:50Z"),
        ("2026-08-16T17:49:50Z", "2026-08-16T17:49:59Z"),
        ("2026-08-16T17:49:59Z", "2026-08-16T17:50:08Z"),
        ("2026-08-16T17:50:08Z", "2026-08-16T17:50:12Z"),
        ("2026-08-16T17:50:12Z", "2026-08-16T17:50:15Z"),
    ],
    "linux-x64": [
        ("2026-08-16T17:46:52Z", "2026-08-16T17:50:29Z"),
        ("2026-08-16T17:50:29Z", "2026-08-16T17:50:44Z"),
        ("2026-08-16T17:50:44Z", "2026-08-16T17:50:56Z"),
        ("2026-08-16T17:50:56Z", "2026-08-16T17:51:04Z"),
        ("2026-08-16T17:51:04Z", "2026-08-16T17:51:09Z"),
    ],
}
PATHS = {
    ".github/workflows/m2-conway-polynomials.yml",
    "src/lib/conway_polynomials/__init__.py",
    "src/lib/conway_polynomials/CPimport.txt",
    "src/lib/sage/databases/conway.py",
    "test/conway-polynomials.cjs",
    "docs/sage-compatibility/m2/clusters/clu-000073/generate_scope.py",
    "docs/sage-compatibility/m2/clusters/clu-000073/scope.json",
}


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO, text=True).strip()


def validate(receipt: dict[str, object]) -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(
        schema, format_checker=jsonschema.FormatChecker()
    ).validate(receipt)

    if {key: receipt["run"][key] for key in RUN_TIMES} != RUN_TIMES:
        raise RuntimeError("run timestamps drifted")

    jobs = {row["platform"]: row for row in receipt["jobs"]}
    if set(jobs) != set(PLATFORMS) or len(jobs) != len(receipt["jobs"]):
        raise RuntimeError("platform job set is not exact")
    for platform, (runner, job_id) in PLATFORMS.items():
        row = jobs[platform]
        if row["runner"] != runner or row["id"] != job_id:
            raise RuntimeError(f"platform job identity drifted: {platform}")
        expected_url = (
            "https://github.com/sagemathinc/sagejs/actions/runs/31962587444/job/"
            f"{job_id}"
        )
        if row["url"] != expected_url:
            raise RuntimeError(f"platform job URL drifted: {platform}")
        name, started_at, completed_at = JOB_DETAILS[platform]
        if (row["name"], row["startedAt"], row["completedAt"]) != (
            name,
            started_at,
            completed_at,
        ):
            raise RuntimeError(f"platform job metadata drifted: {platform}")
        job_steps = {step["number"]: step for step in row["requiredSteps"]}
        if set(job_steps) != set(STEPS) or len(job_steps) != len(row["requiredSteps"]):
            raise RuntimeError(f"platform step set drifted: {platform}")
        for index, number in enumerate(STEPS):
            step = job_steps[number]
            expected_times = STEP_TIMES[platform][index]
            actual = (
                step["name"],
                step["status"],
                step["conclusion"],
                step["startedAt"],
                step["completedAt"],
            )
            expected = (STEPS[number], "completed", "success", *expected_times)
            if actual != expected:
                raise RuntimeError(f"platform step metadata drifted: {platform}/{number}")

    steps = {row["number"]: row["name"] for row in receipt["requiredSteps"]}
    if steps != STEPS or len(steps) != len(receipt["requiredSteps"]):
        raise RuntimeError("required CI step set is not exact")

    files = {row["path"]: row for row in receipt["runHeadReceipts"]}
    if set(files) != PATHS or len(files) != len(receipt["runHeadReceipts"]):
        raise RuntimeError("run-head file receipt set is not exact")
    for path, row in files.items():
        blob = git("rev-parse", f"{RUN_HEAD}:{path}")
        data = subprocess.check_output(["git", "show", f"{RUN_HEAD}:{path}"], cwd=REPO)
        if row["gitBlob"] != blob:
            raise RuntimeError(f"git blob drifted: {path}")
        if row["bytes"] != len(data):
            raise RuntimeError(f"byte count drifted: {path}")
        if row["sha256"] != hashlib.sha256(data).hexdigest():
            raise RuntimeError(f"SHA-256 drifted: {path}")

    subprocess.run(
        ["git", "merge-base", "--is-ancestor", REVIEWED_TIP, RUN_HEAD],
        cwd=REPO,
        check=True,
    )
    subprocess.run(
        ["git", "merge-base", "--is-ancestor", RUN_HEAD, "HEAD"],
        cwd=REPO,
        check=True,
    )


def main() -> int:
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    validate(receipt)
    print("Conway platform CI receipt passed: four required platforms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

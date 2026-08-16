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
STEPS = {
    8: "Build current source",
    9: "Validate strict mathematical source",
    10: "Run Conway polynomial differential tests",
    11: "Verify exact Conway evidence and packaged data",
    12: "Verify package ownership and architecture budgets",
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

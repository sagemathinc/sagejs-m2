#!/usr/bin/env python3
"""Capture the current Sage.js result for the one same-name selected method."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def semantic_view(value: dict[str, Any]) -> dict[str, Any]:
    return {
        "operationId": value["operationId"],
        "method": value["method"],
        "source": value["source"],
        "sageOutcome": value["sageOutcome"],
        "sageJsOutcome": value["sageJsOutcome"],
        "exactSemanticMatch": value["exactSemanticMatch"],
    }


def capture(repo: Path) -> dict[str, Any]:
    oracle = json.loads((HERE / "sage-10.9-oracle.json").read_text())
    case = next(row for row in oracle["cases"] if row["method"] == "simplify")
    program = (
        'x = var("x")\n'
        "value = (sin(x)**2 + cos(x)**2).simplify()\n"
        "print(repr(value))\n"
        "print(type(value))\n"
    )
    process = subprocess.run(
        [str(repo / "bin/sagejs"), "--sage"],
        input=program,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
        timeout=30,
    )
    lines = [line for line in process.stdout.splitlines() if line]
    if len(lines) != 2:
        raise RuntimeError((lines, process.stderr))
    observed = {
        "status": "returned",
        "type": lines[1].removeprefix("<class '").removesuffix("'>"),
        "repr": lines[0],
        "reprSha256": hashlib.sha256(lines[0].encode()).hexdigest(),
    }
    expected = case["outcome"]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sagejs-prerequisite-observation",
        "clusterId": "clu-000260",
        "target": {
            "baseCommit": "b5629189bf2082d955358fdb7ff551cabad96176",
            "platform": platform.platform(),
            "machine": platform.machine(),
            "sageJsVersion": subprocess.check_output(
                [str(repo / "bin/sagejs"), "--version"], text=True
            ).strip(),
        },
        "operationId": case["operationId"],
        "method": "simplify",
        "source": case["source"],
        "programSha256": hashlib.sha256(program.encode()).hexdigest(),
        "sageOutcome": expected,
        "sageJsOutcome": observed,
        "exactSemanticMatch": observed == expected,
        "interpretation": "A same-name Expression method is present, but this selected oracle case contradicts exact output compatibility.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=REPO)
    parser.add_argument("--output", type=Path, default=HERE / "sagejs-prerequisite-observation.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    observed = capture(args.repo_root.resolve())
    if args.check:
        expected = json.loads(args.output.read_text())
        if semantic_view(observed) != semantic_view(expected):
            raise SystemExit("Sage.js prerequisite observation drift")
    else:
        args.output.write_text(json.dumps(observed, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

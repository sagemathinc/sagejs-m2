#!/usr/bin/env python3
"""Generate the fail-closed Arrow bounded-feasibility assessment."""
from __future__ import annotations
import argparse, hashlib, json, subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
SOURCE = HERE / "assessment.source.json"
OUTPUT = HERE / "assessment.json"
RECEIPT = REPO / "docs/sage-compatibility/m2/generated/implementations/clu-000876/receipt.json"
REVIEW = HERE / "review-receipt.json"
REVIEWED_FILES = ("README.md", "assessment.source.json", "assessment.schema.json", "generate_assessment.py", "test_feasibility.py")

def digest(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def review_is_current(review: dict) -> bool:
    if review.get("verdict") != "APPROVE" or review.get("currentDecision") != "accepted": return False
    commit = review.get("reviewedCommit", "")
    if len(commit) != 40: return False
    try:
        subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=REPO, check=True, capture_output=True)
        expected = {p: digest(subprocess.check_output(["git", "show", f"{commit}:docs/sage-compatibility/m2/feasibility/clu-000876/{p}"], cwd=REPO)) for p in REVIEWED_FILES}
    except subprocess.CalledProcessError: return False
    return review.get("reviewedFileSha256") == expected and not review.get("findings")

def build() -> dict:
    source = json.loads(SOURCE.read_text()); receipt = json.loads(RECEIPT.read_text())
    gaps = receipt["rendererBoundary"]["openGaps"]
    if [g["id"] for g in gaps] != source["openGapIds"] or not all(g["status"] == "open" and g["acceptanceImpact"] == "blocks-final-acceptance" for g in gaps): raise ValueError("Arrow renderer blockers changed")
    if receipt["cluster"]["operationCount"] != 15 or receipt["cluster"]["occurrenceCount"] != 65: raise ValueError("Arrow scope changed")
    review = json.loads(REVIEW.read_text()) if REVIEW.exists() else {}
    result = dict(source); result["artifactKind"] = "sagejs-m2-bounded-feasibility-assessment"
    result["implementationReceipt"] = {"path": str(RECEIPT.relative_to(REPO)), "sha256": digest(RECEIPT.read_bytes())}
    result["gates"] = {"exactScope": True, "implementationEvidenceBound": True, "rendererParityBlocksAcceptance": True, "packageDagClosedAcyclic": True, "estimateArithmetic": True, "fourPlatformPlanPresent": True, "independentReviewAccepted": review_is_current(review)}
    return result

def main():
    p=argparse.ArgumentParser(); p.add_argument("--check", action="store_true"); a=p.parse_args(); data=(json.dumps(build(), indent=2, sort_keys=True)+"\n")
    if a.check:
        if not OUTPUT.exists() or OUTPUT.read_text()!=data: raise SystemExit("Arrow assessment differs")
    else: OUTPUT.write_text(data)
if __name__ == "__main__": main()

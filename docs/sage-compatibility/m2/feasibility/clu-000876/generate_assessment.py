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
    current = {p: digest((HERE / p).read_bytes()) for p in REVIEWED_FILES}
    return review.get("reviewedFileSha256") == expected == current and not review.get("findings")

def validate_source(source: dict, receipt: dict) -> None:
    scope = {"operationCount": receipt["cluster"]["operationCount"], "occurrenceCount": receipt["cluster"]["occurrenceCount"]}
    if source["scope"] != scope or scope != {"operationCount": 15, "occurrenceCount": 65}: raise ValueError("Arrow scope changed")
    packages=source["packages"]; ids=[p["id"] for p in packages]
    if len(ids)!=len(set(ids)): raise ValueError("duplicate package ID")
    known=set(ids); by_id={p["id"]:p for p in packages}
    for p in packages:
        if p["id"] in p["dependsOn"] or not set(p["dependsOn"]) <= known: raise ValueError("invalid package dependency")
        b=p["personDays"]
        if not 0 < b["minimum"] <= b["maximum"]: raise ValueError("invalid estimate bounds")
    visiting=set(); done=set()
    def visit(node):
        if node in visiting: raise ValueError("cyclic package DAG")
        if node in done: return
        visiting.add(node)
        for dep in by_id[node]["dependsOn"]: visit(dep)
        visiting.remove(node); done.add(node)
    for node in ids: visit(node)
    total={k:sum(p["personDays"][k] for p in packages) for k in ("minimum","maximum")}
    def longest(node,key): return by_id[node]["personDays"][key]+max((longest(d,key) for d in by_id[node]["dependsOn"]),default=0)
    critical={k:max(longest(node,k) for node in ids) for k in ("minimum","maximum")}
    if source["estimate"] != {"totalPersonDays":total,"criticalPathPersonDays":critical}: raise ValueError("estimate arithmetic changed")
    if source["closurePlatforms"] != ["linux-x64","linux-arm64","windows-x64-native","macos-arm64"]: raise ValueError("four-platform plan changed")

def build() -> dict:
    source = json.loads(SOURCE.read_text()); receipt = json.loads(RECEIPT.read_text())
    gaps = receipt["rendererBoundary"]["openGaps"]
    if [g["id"] for g in gaps] != source["openGapIds"] or not all(g["status"] == "open" and g["acceptanceImpact"] == "blocks-final-acceptance" for g in gaps): raise ValueError("Arrow renderer blockers changed")
    validate_source(source, receipt)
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

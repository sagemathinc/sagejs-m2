#!/usr/bin/env python3
"""Generate a conservative progress index for the frozen 50-cluster M2 pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SELECTION = HERE / "pilot-selection.json"
OUTPUT = HERE / "generated" / "pilot-progress.json"
FINAL_DISPOSITIONS_LEDGER = HERE / "final-dispositions.json"
CLUSTER_RE = re.compile(r"^clu-\d{6}$")
FINAL_DISPOSITIONS = {
    "accepted-implementation",
    "bounded-feasibility",
    "invalid-cluster-boundary",
}
PRIMARY_NAMES = {
    "acceptance-review.json",
    "assessment.json",
    "evidence.json",
    "implementation-receipt.json",
    "platform-ci.json",
    "receipt.json",
    "review-receipt.json",
    "review.json",
}
EVIDENCE_ROOTS = (
    HERE / "clusters",
    HERE / "feasibility",
    HERE / "implementations",
    HERE / "generated" / "implementations",
    HERE / "interface-feature",
)


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    relative = path.relative_to(REPO).as_posix()
    blob = subprocess.check_output(
        ["git", "hash-object", "--", relative], cwd=REPO, text=True
    ).strip()
    return {
        "path": relative,
        "bytes": len(data),
        "sha256": sha256(data),
        "gitBlob": blob,
    }


def walk(value: Any) -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def cluster_id(path: Path, value: Any) -> str | None:
    for part in path.parts:
        if CLUSTER_RE.fullmatch(part):
            return part
    if isinstance(value, dict):
        direct = value.get("clusterId")
        if isinstance(direct, str) and CLUSTER_RE.fullmatch(direct):
            return direct
        cluster = value.get("cluster")
        if isinstance(cluster, dict):
            for key in ("id", "clusterId"):
                candidate = cluster.get(key)
                if isinstance(candidate, str) and CLUSTER_RE.fullmatch(candidate):
                    return candidate
    return None


def artifact_paths() -> list[Path]:
    result: set[Path] = set()
    for root in EVIDENCE_ROOTS:
        if not root.is_dir():
            continue
        for path in root.rglob("*.json"):
            if path.name in PRIMARY_NAMES:
                result.add(path)
    return sorted(result)


def accepted_review_signal(value: Any) -> bool:
    for key, item in walk(value):
        if key == "currentDecision" and item == "accepted":
            return True
        if key == "reviewState" and isinstance(item, str) and item.startswith(
            ("independently-reviewed", "independently-approved")
        ):
            return True
        if key in {
            "independentReviewApproved",
            "reviewedDispositionCandidate",
            "reviewedImplementationCandidate",
        } and item is True:
            return True
        if key == "status" and item in {"approved", "accepted"}:
            return True
        if key == "decision" and item in {"approved", "accepted"}:
            return True
    return False


def disposition_signals(value: Any) -> tuple[set[str], set[str]]:
    finals: set[str] = set()
    candidates: set[str] = set()
    for key, item in walk(value):
        if not isinstance(item, str):
            continue
        if key == "finalDisposition":
            if item in FINAL_DISPOSITIONS | {"pending"}:
                finals.add(item)
            elif item.endswith("-candidate"):
                candidate = item.removesuffix("-candidate")
                if candidate in FINAL_DISPOSITIONS:
                    candidates.add(candidate)
        if key in {"disposition", "dispositionCandidate"} and item in FINAL_DISPOSITIONS:
            candidates.add(item)
    return finals, candidates


def build() -> dict[str, Any]:
    selection = json.loads(SELECTION.read_text())
    selected = selection["clusters"]
    selected_ids = [row["clusterId"] for row in selected]
    if len(selected_ids) != 50 or len(set(selected_ids)) != 50:
        raise ValueError("pilot selection is not exactly 50 unique clusters")

    artifacts: dict[str, list[tuple[Path, Any]]] = {key: [] for key in selected_ids}
    for path in artifact_paths():
        value = json.loads(path.read_text())
        key = cluster_id(path.relative_to(HERE), value)
        if key in artifacts:
            artifacts[key].append((path, value))

    if FINAL_DISPOSITIONS_LEDGER.is_file():
        ledger = json.loads(FINAL_DISPOSITIONS_LEDGER.read_text())
        ledger_ids: set[str] = set()
        for record in ledger["records"]:
            key = record["clusterId"]
            if key not in artifacts:
                raise ValueError(f"final disposition is outside the pilot: {key}")
            if key in ledger_ids:
                raise ValueError(f"duplicate final disposition: {key}")
            ledger_ids.add(key)
            artifacts[key].append((FINAL_DISPOSITIONS_LEDGER, record))

    records = []
    for selected_row in selected:
        key = selected_row["clusterId"]
        rows = artifacts[key]
        final_signals: set[str] = set()
        candidate_signals: set[str] = set()
        review_accepted = False
        for _, value in rows:
            finals, candidates = disposition_signals(value)
            final_signals.update(finals)
            candidate_signals.update(candidates)
            review_accepted = review_accepted or accepted_review_signal(value)

        accepted_finals = sorted(final_signals & FINAL_DISPOSITIONS)
        if len(accepted_finals) > 1:
            raise ValueError(f"conflicting final dispositions for {key}: {accepted_finals}")
        if accepted_finals:
            stage = "final-disposition-recorded"
        elif rows and review_accepted and candidate_signals:
            stage = "independently-reviewed-candidate"
        elif rows:
            stage = "evidence-candidate"
        else:
            stage = "no-cluster-disposition-artifact"

        records.append(
            {
                "clusterId": key,
                "portfolioId": selected_row["portfolioId"],
                "selectionStratum": selected_row["selectionStratum"],
                "stage": stage,
                "finalDispositionSignals": sorted(final_signals),
                "candidateDispositionSignals": sorted(candidate_signals),
                "independentReviewSignal": review_accepted,
                "artifacts": [receipt(path) for path, _ in rows],
            }
        )

    counts = Counter(row["stage"] for row in records)
    closure_established = counts["final-disposition-recorded"] == len(records)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pilot-progress-index",
        "authority": receipt(SELECTION),
        "policy": {
            "conservative": True,
            "notAClosureReceipt": not closure_established,
            "finalDispositionRequiresExplicitSignal": True,
            "baselineGeneratedAssessmentsExcluded": True,
        },
        "summary": {
            "selectedClusters": len(records),
            "finalDispositionRecorded": counts["final-disposition-recorded"],
            "independentlyReviewedCandidate": counts[
                "independently-reviewed-candidate"
            ],
            "evidenceCandidate": counts["evidence-candidate"],
            "noClusterDispositionArtifact": counts[
                "no-cluster-disposition-artifact"
            ],
            "pilotClosureEstablished": closure_established,
        },
        "clusters": records,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = canonical_json(build())
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != data:
            raise SystemExit(f"stale generated artifact: {OUTPUT}")
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_bytes(data)
    print(json.dumps({"path": str(OUTPUT), "bytes": len(data), "sha256": sha256(data)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

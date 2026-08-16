#!/usr/bin/env python3
"""Generate coordinator dispositions from independently reviewed M2 evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
OUTPUT = HERE / "final-dispositions.json"
PRIMARY_NAMES = {
    "assessment.json",
    "evidence.json",
    "independent-review.json",
    "implementation-receipt.json",
    "receipt.json",
    "review-receipt.json",
    "review.json",
}
ROOTS = (
    HERE / "clusters",
    HERE / "feasibility",
    HERE / "implementations",
    HERE / "generated" / "implementations",
    HERE / "interface-feature",
)

# Adding an ID here is the coordinator's explicit final-disposition action.
# Generation fails unless the checked-in artifacts establish both a bounded
# candidate and an accepted independent review.
FINALIZED_BOUNDED_FEASIBILITY = (
    "clu-000001",
    "clu-000050",
    "clu-000075",
    "clu-000260",
    "clu-000291",
    "clu-000409",
    "clu-000577",
    "clu-000691",
    "clu-000694",
    "clu-000734",
    "clu-000756",
    "clu-000777",
    "clu-000876",
    "clu-000906",
    "clu-001011",
    "clu-001054",
    "clu-001063",
    "clu-001090",
    "clu-001160",
    "clu-001714",
    "clu-001790",
    "clu-001909",
    "clu-002001",
    "clu-002045",
    "clu-002048",
    "clu-002178",
    "clu-002264",
    "clu-002493",
    "clu-002494",
    "clu-002719",
    "clu-003110",
    "clu-003290",
    "clu-003390",
    "clu-003679",
    "clu-003774",
    "clu-003838",
    "clu-003985",
    "clu-004815",
    "clu-004983",
    "clu-004988",
    "clu-005565",
    "clu-005609",
    "clu-005784",
    "clu-005817",
    "clu-005850",
)


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def walk(value: Any) -> Iterable[tuple[str, Any]]:
    if isinstance(value, dict):
        for key, item in value.items():
            yield key, item
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def review_accepted(value: Any) -> bool:
    for key, item in walk(value):
        if key == "currentDecision" and item == "accepted":
            return True
        if (
            key == "reviewState"
            and isinstance(item, str)
            and item.startswith(("independently-reviewed", "independently-approved"))
        ):
            return True
        if (
            key
            in {
                "independentReviewApproved",
                "reviewedDispositionCandidate",
                "reviewedImplementationCandidate",
            }
            and item is True
        ):
            return True
        if key in {"status", "decision"} and item in {"approved", "accepted"}:
            return True
        if key == "verdict" and isinstance(item, str):
            normalized = item.lower()
            if normalized in {
                "accept",
                "accepted",
                "approve",
                "approved",
            } or normalized.startswith(
                ("accept-", "accepted-", "approve-", "approved-")
            ):
                return True
    return False


def bounded_candidate(value: Any) -> bool:
    for key, item in walk(value):
        if key == "artifactKind" and item == "sagejs-m2-bounded-feasibility-assessment":
            return True
        if key == "finalDisposition" and item == "bounded-feasibility-candidate":
            return True
        if (
            key in {"decision", "disposition", "dispositionCandidate"}
            and isinstance(item, str)
            and item.startswith("bounded-feasibility")
        ):
            return True
    return False


def receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    relative = path.relative_to(REPO).as_posix()
    blob = subprocess.check_output(
        ["git", "hash-object", "--", relative], cwd=REPO, text=True
    ).strip()
    return {
        "path": relative,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "gitBlob": blob,
    }


def evidence_paths(cluster_id: str) -> list[Path]:
    paths = []
    for root in ROOTS:
        if not root.is_dir():
            continue
        for path in root.rglob("*.json"):
            if path.name in PRIMARY_NAMES and cluster_id in path.parts:
                paths.append(path)
    return sorted(set(paths))


def build() -> dict[str, Any]:
    records = []
    for cluster_id in FINALIZED_BOUNDED_FEASIBILITY:
        paths = evidence_paths(cluster_id)
        if not paths:
            raise ValueError(f"no evidence artifacts for {cluster_id}")
        values = [json.loads(path.read_text()) for path in paths]
        if not any(bounded_candidate(value) for value in values):
            raise ValueError(f"no bounded-feasibility candidate for {cluster_id}")
        if not any(review_accepted(value) for value in values):
            raise ValueError(f"no accepted independent review for {cluster_id}")
        records.append(
            {
                "clusterId": cluster_id,
                "finalDisposition": "bounded-feasibility",
                "decision": "recorded-from-independent-review",
                "basis": [receipt(path) for path in paths],
            }
        )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-final-disposition-ledger",
        "records": records,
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
        OUTPUT.write_bytes(data)
    print(
        json.dumps(
            {
                "path": str(OUTPUT),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

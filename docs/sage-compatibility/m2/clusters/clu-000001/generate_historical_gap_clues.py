#!/usr/bin/env python3
"""Generate the fail-closed account of clu-000001 historical GAP clues."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]

AUTHORITIES = {
    "staticWorkflow": {
        "path": "docs/sage-compatibility/m2/generated/workflows/pilot-static-historical-clues.jsonl.gz",
        "sha256": "29395d1661943a6077e4df7fd6a2994be6b88da7490ba02c0d0dd86b9a7b865c",
    },
    "assessedDispositions": {
        "path": "docs/sage-compatibility/m2/generated/assessments/pilot-clue-dispositions.jsonl.gz",
        "sha256": "d7f8f5dd577f76c4eef5550f004f7cb7564294920feb362a834fb097695a8eb0",
    },
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected_rows(authority: dict[str, str]) -> dict[str, dict]:
    path = ROOT / authority["path"]
    observed_digest = digest(path)
    if observed_digest != authority["sha256"]:
        raise RuntimeError(f"authority hash drift for {authority['path']}: {observed_digest}")
    selected = {}
    with gzip.open(path, "rt") as source:
        for row_number, line in enumerate(source, 1):
            row = json.loads(line)
            if "clu-000001" not in row.get("clusterIds", []):
                continue
            selected[row["clueId"]] = {
                "rowNumber": row_number,
                "serializedRowSha256": hashlib.sha256(line.encode()).hexdigest(),
                "row": row,
            }
    return selected


def build() -> dict:
    static_rows = selected_rows(AUTHORITIES["staticWorkflow"])
    disposition_rows = selected_rows(AUTHORITIES["assessedDispositions"])
    if set(static_rows) != set(disposition_rows):
        raise RuntimeError("historical clue authority sets differ")

    rows = []
    for clue_id in sorted(static_rows):
        static = static_rows[clue_id]
        disposition = disposition_rows[clue_id]
        static_row = static["row"]
        disposition_row = disposition["row"]
        identity_fields = (
            "binding",
            "clueId",
            "clusterIds",
            "column",
            "confidence",
            "kind",
            "line",
            "ownershipStatus",
            "path",
            "providerId",
            "sourceBlob",
            "sourceModule",
            "staticInterpretation",
        )
        if any(static_row[field] != disposition_row[field] for field in identity_fields):
            raise RuntimeError(f"authority row identity differs for {clue_id}")
        rows.append(
            {
                "clueId": clue_id,
                "staticAuthority": {
                    "rowNumber": static["rowNumber"],
                    "serializedRowSha256": static["serializedRowSha256"],
                },
                "dispositionAuthority": {
                    "rowNumber": disposition["rowNumber"],
                    "serializedRowSha256": disposition["serializedRowSha256"],
                },
                "providerId": static_row["providerId"],
                "path": static_row["path"],
                "line": static_row["line"],
                "column": static_row["column"],
                "kind": static_row["kind"],
                "binding": static_row["binding"],
                "sourceBlob": static_row["sourceBlob"],
                "staticInterpretation": static_row["staticInterpretation"],
                "dynamicDisposition": disposition_row["dynamicDisposition"],
                "dynamicDispositionClass": disposition_row["dynamicDispositionClass"],
                "dynamicEvidenceAuthority": disposition_row["dynamicEvidenceAuthority"],
                "exactStaticClueCallsiteObserved": disposition_row[
                    "exactStaticClueCallsiteObserved"
                ],
                "sageJsQualification": "offline-replacement-evidence-only",
                "runtimeDependencyPermitted": False,
            }
        )

    observed_count = sum(
        row["dynamicDispositionClass"] == "observed" for row in rows
    )
    unresolved_count = sum(
        row["dynamicDispositionClass"] == "unresolved" for row in rows
    )
    return {
        "schemaVersion": 1,
        "clusterId": "clu-000001",
        "authorities": {
            key: {**authority, "selectedRowCount": len(selected_rows(authority))}
            for key, authority in AUTHORITIES.items()
        },
        "allowedDispositions": {
            "observed-module-python-boundary": {
                "class": "observed",
                "qualification": "module-level Sage observation; not exact-callsite proof and usable only as offline replacement evidence",
            },
            "unresolved-source-module-not-directly-exercised": {
                "class": "unresolved",
                "qualification": "no direct workflow exercise; static clue remains unresolved and usable only as offline replacement evidence",
            },
        },
        "counts": {
            "total": len(rows),
            "observedModuleBoundary": observed_count,
            "unresolvedSourceModule": unresolved_count,
        },
        "rows": rows,
        "gates": {
            "authorityHashesExact": True,
            "authorityClueSetsExact": set(static_rows) == set(disposition_rows),
            "exactHistoricalCount": len(rows) == 66,
            "everyRowHasAllowedDisposition": all(
                row["dynamicDisposition"]
                in {
                    "observed-module-python-boundary",
                    "unresolved-source-module-not-directly-exercised",
                }
                for row in rows
            ),
            "everyRowQualifiedOfflineOnly": all(
                row["sageJsQualification"] == "offline-replacement-evidence-only"
                and not row["runtimeDependencyPermitted"]
                for row in rows
            ),
            "noExactCallsiteClaim": all(
                not row["exactStaticClueCallsiteObserved"] for row in rows
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    target = HERE / "historical-gap-clue-account.json"
    if args.check:
        if not target.exists() or target.read_text() != text:
            raise SystemExit("historical-gap-clue-account.json is stale")
    else:
        target.write_text(text)


if __name__ == "__main__":
    main()

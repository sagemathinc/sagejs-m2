#!/usr/bin/env python3
"""Generate the exact focused-GMP clue and provider-decision account."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CLUES = ROOT / "docs/sage-compatibility/generated/sage-10.9/backend-attribution/backend-clues.jsonl.gz"
PROVIDERS = ROOT / "docs/sage-compatibility/providers.json"
EXPECTED_CLUES_SHA256 = "d705acb4e9524112a47c33f98d99f7bc51fc12a8939326fc490444553be8fd78"
EXPECTED_PROVIDERS_SHA256 = "e5f4279970624b76e3dc7698d1fb67b3df96f13d1b8d3b816e8d2c650087c0dd"
EXPECTED_IDS = {
    "backend-clue:64ef88e0bdc1a05d7f7f2b7d",
    "backend-clue:dd1ba05c6ef362cd47b2db2c",
    "backend-clue:9913b2140be904b2fd1b9bf9",
    "backend-clue:634f5e683e9308d13f3b24f1",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build() -> dict:
    if digest(CLUES) != EXPECTED_CLUES_SHA256 or digest(PROVIDERS) != EXPECTED_PROVIDERS_SHA256:
        raise RuntimeError("provider authority hash drift")
    rows = []
    with gzip.open(CLUES, "rt") as source:
        for row_number, line in enumerate(source, 1):
            row = json.loads(line)
            if row.get("clueId") not in EXPECTED_IDS:
                continue
            rows.append(
                {
                    "rowNumber": row_number,
                    "serializedRowSha256": hashlib.sha256(line.encode()).hexdigest(),
                    "clue": row,
                    "qualification": "static-lexical-clue-not-dynamic-call-proof",
                    "selectedRuntimeCallProven": False,
                }
            )
    rows.sort(key=lambda item: item["clue"]["clueId"])
    providers = json.loads(PROVIDERS.read_text())
    provider_index, decision = next(
        (index, row)
        for index, row in enumerate(providers["decisions"])
        if row["id"] == "gmp"
    )
    return {
        "schemaVersion": 1,
        "clusterId": "clu-000409",
        "authorities": {
            "clues": {
                "path": str(CLUES.relative_to(ROOT)),
                "sha256": EXPECTED_CLUES_SHA256,
            },
            "providers": {
                "path": str(PROVIDERS.relative_to(ROOT)),
                "sha256": EXPECTED_PROVIDERS_SHA256,
                "decisionIndex": provider_index,
            },
        },
        "providerDecision": decision,
        "rows": rows,
        "implementationQualification": {
            "padicLayer": "provider-free ordinary Python over public Sage.js Integer/QQ boundaries",
            "rawGmpApiPermitted": False,
            "externalFallbackPermitted": False,
            "windows": "use the existing public Integer/QQ substrate; no new native dependency",
        },
        "gates": {
            "authorityHashesExact": True,
            "exactClueIds": {item["clue"]["clueId"] for item in rows} == EXPECTED_IDS,
            "exactClueCount": len(rows) == 4,
            "exactRows": [item["rowNumber"] for item in rows] == [4647, 4644, 4646, 4645],
            "allFocusedGmp": all(item["clue"]["provider"]["id"] == "gmp" for item in rows),
            "allStaticOnly": all(not item["selectedRuntimeCallProven"] for item in rows),
            "providerDecisionBound": decision["decision"] == "integrated-deepen",
            "noRawGmpBoundary": True,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    target = HERE / "provider-clues.json"
    if args.check:
        if not target.exists() or target.read_text() != text:
            raise SystemExit("provider-clues.json is stale")
    else:
        target.write_text(text)


if __name__ == "__main__":
    main()

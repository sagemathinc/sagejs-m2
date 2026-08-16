#!/usr/bin/env python3
"""Dispose every Singular/msolve clue without promoting static clues to calls."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent


def receipt(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "path": path.name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def build() -> dict[str, Any]:
    scope = json.loads((HERE / "scope.json").read_text())
    rows = []
    for clue in scope["providerClues"]:
        provider = clue.get("providerId", clue.get("provider", {}).get("id"))
        source_module = clue.get(
            "sourceModule", clue.get("ownership", {}).get("sourceModule")
        )
        rows.append(
            {
                "clueId": clue["clueId"],
                "providerId": provider,
                "sourceModule": source_module,
                "path": clue["path"],
                "line": clue["line"],
                "relationToSelectedSurface": "selected-module-neighbor-not-selected-doctest-line",
                "evidenceAuthority": "static-lexical-clue-not-dynamic-call-proof",
                "ownerPackageId": (
                    "clu-002048-wp8-provider-packaging"
                    if provider == "singular"
                    else "clu-002048-wp7-weil-msolve"
                ),
                "disposition": (
                    "Singular replacement and capability-off correctness is owned by clu-002048-wp8-provider-packaging; the clue remains a provider-risk input."
                    if provider == "singular"
                    else "msolve is an optional focused accelerator owned by clu-002048-wp7-weil-msolve; missing capability must fail explicitly or use the complete provider-free route."
                ),
            }
        )
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-ideal-protocol-provider-assessment",
        "clusterId": "clu-002048",
        "inputs": {
            "scope": receipt(HERE / "scope.json"),
            "sageOracle": receipt(HERE / "sage-10.9.json"),
        },
        "pilotDynamicEvidence": {
            "selectedDoctestName": scope["pilotWorkflow"]["source"]["doctestName"],
            "statementCount": len(scope["pilotTrace"]["statementResults"]),
            "nativeCallsByProvider": scope["initialAssessment"][
                "nativeCallsByProvider"
            ],
            "nativeFunctionsByProvider": scope["initialAssessment"][
                "nativeFunctionsByProvider"
            ],
            "qualification": "This proves the Singular ring-change boundary for the five-example __deepcopy__ workflow only; it is not generalized to the other selected groups.",
        },
        "providerContracts": {
            "singular": {
                "category": "forbidden-whole-cas-runtime",
                "selectedRuntimePolicy": "No Sage, Singular executable, WSL, MSYS2, or MinGW subprocess fallback. A narrow library boundary is eligible only with native support on all four platforms and forced-capability-off correctness; otherwise implement provider-free algorithms.",
                "statePolicy": "Ring/global provider state must restore on success and exception and cannot leak across contexts or workers.",
            },
            "msolve": {
                "category": "optional-focused-accelerator",
                "selectedRuntimePolicy": "A reviewed direct library/provider adapter may accelerate eligible commutative Groebner/variety paths. Absence must be explicit and deterministic unless the full provider-free path is semantically equivalent.",
                "statePolicy": "Forced-off tests must not initialize or mutate msolve/Singular state and must preserve output/error equivalence.",
            },
        },
        "rows": rows,
        "gates": {
            "everyClueDisposedExactlyOnce": len(rows) == 581
            and len({row["clueId"] for row in rows}) == 581,
            "providersExact": {
                provider: sum(row["providerId"] == provider for row in rows)
                for provider in ("singular", "msolve")
            }
            == {"singular": 577, "msolve": 4},
            "staticEvidenceNotPromoted": all(
                row["evidenceAuthority"] == "static-lexical-clue-not-dynamic-call-proof"
                for row in rows
            ),
            "rowOwnersExact": all(
                row["ownerPackageId"]
                == (
                    "clu-002048-wp8-provider-packaging"
                    if row["providerId"] == "singular"
                    else "clu-002048-wp7-weil-msolve"
                )
                for row in rows
            ),
            "pilotEvidenceNarrow": scope["initialAssessment"]["nativeCallsByProvider"]
            == {"singular": 2}
            and len(scope["workflowScopeFinding"]["selectedSurfaceExercised"]) == 1,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--output", type=Path, default=HERE / "provider-assessment.json"
    )
    args = parser.parse_args()
    encoded = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.exists() or args.output.read_text() != encoded:
            raise SystemExit(f"stale provider assessment: {args.output}")
        return 0
    args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

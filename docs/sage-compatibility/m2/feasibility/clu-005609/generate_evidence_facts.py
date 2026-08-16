#!/usr/bin/env python3
"""Derive deterministic review facts from the retained raw receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
PROVIDERS = ("pari", "singular", "gap", "maxima")


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def receipt(name: str) -> dict[str, Any]:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": sha256(path)}


def generate(repo_root: Path) -> dict[str, Any]:
    scope = load("scope.json")
    semantic = load("measurement.json")
    provider = load("provider-measurement.json")
    results = {row["caseId"]: row for row in semantic["results"]}
    provider_results = {row["caseId"]: row for row in provider["results"]}
    covered = set(provider["collectorCoverage"]["coveredProviders"])

    operation_ids = [row["id"] for row in scope["operations"]]
    occurrence_ids = sorted(
        occurrence["id"]
        for operation in scope["operations"]
        for occurrence in operation["occurrences"]
    )
    static_clues = [row["clueId"] for row in scope["focusedProviderClueResolutions"]]
    case_provider_facts = []
    for case_id, row in provider_results.items():
        case_provider_facts.append(
            {
                "caseId": case_id,
                "counts": {
                    name: row["providerCalls"].get(name, 0) if name in covered else None
                    for name in PROVIDERS
                },
                "coverage": {
                    name: "elf-symbol-frame-covered" if name in covered else "not-covered-by-collector"
                    for name in PROVIDERS
                },
            }
        )

    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-derived-facts",
        "clusterId": "clu-005609",
        "inputs": {
            "scope": receipt("scope.json"),
            "semantic": receipt("measurement.json"),
            "providers": receipt("provider-measurement.json"),
            "operationFrame": receipt("operation-frame.json"),
            "scopeGenerator": receipt("generate_scope.py"),
            "semanticCollector": receipt("run_capped_probes.py"),
            "providerCollector": receipt("run_provider_probes.py"),
            "probe": receipt("probe_case.py"),
            "interposerBuilder": {
                "path": "docs/sage-compatibility/m2/build-provider-interposer.py",
                "bytes": (repo_root / "docs/sage-compatibility/m2/build-provider-interposer.py").stat().st_size,
                "sha256": sha256(repo_root / "docs/sage-compatibility/m2/build-provider-interposer.py"),
            },
        },
        "staticFrame": {
            "operationIds": operation_ids,
            "occurrenceIds": occurrence_ids,
            "authoritativeOccurrenceBindings": scope[
                "authoritativeOccurrenceBindings"
            ],
            "authoritativeInputOccurrenceShards": scope[
                "authoritativeInputOccurrenceShards"
            ],
            "focusedClueIds": static_clues,
            "historicalClueIds": [],
            "sourceFiles": scope["sourceFiles"],
        },
        "semanticFacts": {
            "passedCaseIds": sorted(
                case_id for case_id, row in results.items() if row["status"] == "passed"
            ),
            "hardTimeoutCaseIds": sorted(
                case_id for case_id, row in results.items() if row["status"] == "hard-timeout"
            ),
            "maximumCaseNanosecondsAfterImport": max(
                row["observation"]["timing"]["caseNanoseconds"]
                for row in results.values()
                if row["observation"] is not None
            ),
            "maximumRssKilobytes": max(
                row["observation"]["maxRssKilobytes"]
                for row in results.values()
                if row["observation"] is not None
            ),
        },
        "providerCollectorFacts": {
            "evidenceKind": provider["evidenceKind"],
            "architecture": provider["interposer"]["architecture"],
            "symbolFrameSha256": provider["interposer"]["symbolFrameSha256"],
            "coveredProviders": sorted(covered),
            "uncoveredProviders": sorted(set(PROVIDERS) - covered),
            "caseFacts": case_provider_facts,
            "coveredCaseTotals": {
                name: sum(row["providerCalls"].get(name, 0) for row in provider_results.values())
                for name in sorted(covered)
            },
            "zeroSemantics": "A numeric zero means the named provider was present in the interposed symbol frame and no covered symbol crossed the case token. Null means the collector did not cover that provider and makes no zero-call claim.",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=HERE.parents[4])
    parser.add_argument("--output", type=Path, default=HERE / "evidence-facts.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(generate(args.repo_root.resolve()), indent=2) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != rendered:
            raise SystemExit(f"stale evidence facts: {args.output}")
    else:
        args.output.write_text(rendered, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

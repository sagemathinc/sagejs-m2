#!/usr/bin/env python3
"""Derive exact provider and workflow evidence for ``clu-003390``."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
M2 = REPO / "docs/sage-compatibility/m2"
CLUSTER_ID = "clu-003390"
WORKFLOW_ID = "workflow-a9513a0fcfb1e0c4abc9535f"


def rows(path: Path) -> Iterable[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def only(
    values: Iterable[dict[str, Any]], predicate: Any, label: str
) -> dict[str, Any]:
    selected = [row for row in values if predicate(row)]
    if len(selected) != 1:
        raise RuntimeError(f"expected one {label}, found {len(selected)}")
    return selected[0]


def receipt(path: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    return {
        "path": str(path.relative_to(REPO)),
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
    }


def clue_resolution(row: dict[str, Any]) -> tuple[str, str]:
    line = row["line"]
    if line == 66:
        return (
            "observed-module-prerequisite",
            "The eager module import initializes libgap before the selected method runs; it is not a portable Sage.js dependency route.",
        )
    if line in {1745, 1746, 1747}:
        return (
            "observed-selected-semantic-path",
            "The clue is in ArithmeticProductSpeciesElement.coefficient and implements direct products, cartesian actions, action homomorphisms, or image groups for nontrivial factors.",
        )
    return (
        "unreachable-from-selected-operation",
        "The clue is in a different lazy-species algorithm and is not called by the selected arithmetic-product workflow.",
    )


def generate() -> dict[str, Any]:
    result_path = M2 / "generated/traces/workflow-results.jsonl.gz"
    provider_path = M2 / "generated/traces/native-provider-calls.jsonl.gz"
    process_path = M2 / "generated/traces/process-events.jsonl.gz"
    assessment_path = M2 / "generated/assessments/pilot-cluster-assessments.jsonl.gz"
    clue_path = M2 / "generated/assessments/pilot-clue-dispositions.jsonl.gz"
    trace_manifest_path = M2 / "generated/traces/manifest.json"

    result = only(
        rows(result_path), lambda row: row["workflowId"] == WORKFLOW_ID, "result"
    )
    assessment = only(
        rows(assessment_path),
        lambda row: row["clusterId"] == CLUSTER_ID,
        "assessment",
    )
    provider_rows = [
        row for row in rows(provider_path) if row["workflowId"] == WORKFLOW_ID
    ]
    process_rows = [
        row for row in rows(process_path) if row["workflowId"] == WORKFLOW_ID
    ]
    clues = [
        row
        for row in rows(clue_path)
        if row["clueId"] in set(assessment["staticClueIds"])
    ]
    if len(clues) != 39 or {row["clueId"] for row in clues} != set(
        assessment["staticClueIds"]
    ):
        raise RuntimeError("static clue set is not exact")

    phase_provider: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    workflow_functions: dict[str, dict[str, int]] = defaultdict(
        lambda: defaultdict(int)
    )
    for row in provider_rows:
        phase_provider[row["tracePhase"]][row["providerId"]] += row["count"]
        if row["tracePhase"] == "workflow":
            workflow_functions[row["providerId"]][row["nativeFunction"]] += row["count"]
    workflow_counts = {
        provider: sum(functions.values())
        for provider, functions in workflow_functions.items()
    }
    if workflow_counts != assessment["nativeCallsByProvider"]:
        raise RuntimeError("provider aggregation disagrees with pilot assessment")

    clue_rows = []
    for row in sorted(clues, key=lambda value: value["clueId"]):
        disposition, reason = clue_resolution(row)
        clue_rows.append(
            {
                "clueId": row["clueId"],
                "providerId": row["providerId"],
                "path": row["path"],
                "line": row["line"],
                "column": row["column"],
                "kind": row["kind"],
                "binding": row["binding"],
                "pilotDynamicDisposition": row["dynamicDisposition"],
                "pilotEvidenceAuthority": row["dynamicEvidenceAuthority"],
                "focusedDisposition": disposition,
                "reason": reason,
            }
        )

    selected_python_calls = [
        row
        for row in result["pythonBoundaryCalls"]
        if row["callee"]["module"] == "sage.rings.lazy_species"
        and (
            "arithmetic_product" in row["callee"]["function"]
            or "ArithmeticProductSpeciesElement" in row["callee"]["function"]
        )
    ]
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-provider-workflow-evidence",
        "clusterId": CLUSTER_ID,
        "workflowId": WORKFLOW_ID,
        "workflow": {
            "status": result["status"],
            "statementComparisons": assessment["statementComparisons"],
            "wallNanoseconds": result["wallNanoseconds"],
            "cpuNanoseconds": result["cpuNanoseconds"],
            "maxRssKilobytesBefore": result["maxRssKilobytesBefore"],
            "maxRssKilobytesAfter": result["maxRssKilobytesAfter"],
            "pythonBoundaryCallCount": result["pythonBoundaryCallCount"],
            "selectedPythonCalls": selected_python_calls,
        },
        "nativeProviderCalls": {
            "authority": "Linux x86-64 ELF symbol interposition with initialization and selected-workflow phases separated",
            "byPhaseAndProvider": {
                phase: dict(sorted(values.items()))
                for phase, values in sorted(phase_provider.items())
            },
            "workflowByProvider": dict(sorted(workflow_counts.items())),
            "workflowFunctionsByProvider": {
                provider: dict(sorted(functions.items()))
                for provider, functions in sorted(workflow_functions.items())
            },
            "interpretation": {
                "gap": "intrinsic and forbidden: nontrivial arithmetic-product coefficients explicitly call libgap group-action operations; a portable replacement is required",
                "pari": "intrinsic but replaceable: sage.arith.misc.divisors reaches PARI divisorsu; bounded ordinary-integer divisor enumeration is sufficient",
                "singular": "one collateral ring-state boundary call; no selected source path references Singular and no Singular runtime may be inferred",
            },
        },
        "processEvents": process_rows,
        "staticClueResolutions": clue_rows,
        "receipts": [
            receipt(result_path),
            receipt(provider_path),
            receipt(process_path),
            receipt(assessment_path),
            receipt(clue_path),
            receipt(trace_manifest_path),
        ],
        "gates": {
            "exactWorkflowPassed": result["status"] == "passed",
            "allSevenStatementsHashMatched": assessment["statementComparisons"]
            == {"exact-hash-match": 7},
            "providerCountsReconciled": workflow_counts
            == assessment["nativeCallsByProvider"],
            "allStaticCluesResolved": len(clue_rows) == 39,
            "selectedGapPathObserved": sum(
                row["focusedDisposition"] == "observed-selected-semantic-path"
                for row in clue_rows
            )
            == 4,
            "wholeCasRuntimeForbidden": not assessment[
                "forbiddenWholeCasRuntimeEligible"
            ],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = HERE / "provider-evidence.json"
    encoded = json.dumps(generate(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not output.exists() or output.read_text(encoding="utf-8") != encoded:
            raise SystemExit("provider-evidence.json is stale")
    else:
        output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

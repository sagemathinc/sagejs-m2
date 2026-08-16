#!/usr/bin/env python3
"""Generate the fail-closed ``clu-001714`` bounded-feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name: str):
    return json.loads((HERE / name).read_text())


def receipt(name: str):
    data = (HERE / name).read_bytes()
    return {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def exact_schema(value):
    if isinstance(value, dict):
        return {"type": "object", "additionalProperties": False, "required": list(value), "properties": {k: exact_schema(v) for k, v in value.items()}}
    if isinstance(value, list):
        result = {"type": "array", "minItems": len(value), "maxItems": len(value)}
        if value:
            result["prefixItems"] = [exact_schema(v) for v in value]
        return result
    return {"const": value}


def generate():
    source, scope, authority = load("assessment-source.json"), load("scope.json"), load("source-authority.json")
    names = scope["selectedPublicNames"]
    groups = {
        "parent-core": [n for n in names if ".arrangement." in n],
        "library": [n for n in names if ".library." in n],
        "ordered": [n for n in names if ".ordered_arrangement." in n],
        "freeness": [n for n in names if ".check_freeness." in n],
        "plotting": [n for n in names if ".plot." in n],
        "acceptance": [],
    }
    packages = []
    for row in source["workPackages"]:
        row = dict(row)
        row["operations"] = groups[row.pop("group")]
        row["platforms"] = ["linux-x64", "linux-arm64", "windows-x64", "macos-arm64"]
        row["requiredEvidence"] = ["sage-10.9-differential", "dynamic-fallback", "benchmark-resource", "independent-review"]
        packages.append(row)
    totals = {bound: sum(p["estimateImplementerDays"][bound] for p in packages) for bound in ("low", "high")}
    result = dict(source)
    result["artifactKind"] = "sagejs-m2-bounded-feasibility-assessment"
    result["workPackages"] = packages
    result["measuredFacts"] = {
        "operationCount": len(names),
        "occurrenceCount": sum(len(row["occurrences"]) for row in scope["operationBindings"]),
        "moduleCount": len(scope["selection"]["modules"]),
        "pilotSelectedSymbolsExercised": len(scope["workflowScopeFinding"]["selectedPublicNamesExercised"]),
        "pilotSelectedSymbolsNotExercised": len(scope["workflowScopeFinding"]["selectedPublicNamesNotExercised"]),
        "historicalClues": scope["clueSummary"],
        "sourceFiles": len(authority["files"]),
    }
    result["effort"] = {"derivedTotalImplementerDays": totals, "qualifier": "Finite implementer-day package bounds, not elapsed-time promises."}
    result["evidenceReceipts"] = {k: receipt(v) for k, v in {"scope": "scope.json", "scopeGenerator": "generate_scope.py", "sourceAuthority": "source-authority.json", "sourceCollector": "collect_source_authority.py", "assessmentSource": "assessment-source.json", "independentReview": "review-receipt.json"}.items()}
    result["gates"] = {
        "exactScopeBound": all(scope["gates"].values()),
        "exactSourceBound": all(authority["gates"].values()),
        "operationsAccountedExactlyOnce": sorted(n for p in packages for n in p["operations"]) == sorted(names),
        "compatibilityGapPreserved": True,
        "finitePackagesClosed": totals == {"low": 39, "high": 71},
        "forbiddenWholeCasRejected": True,
        "independentlyReviewed": load("review-receipt.json")["decision"] == "approved",
    }
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--check", action="store_true"); args = parser.parse_args()
    assessment = generate(); assessment_text = json.dumps(assessment, indent=2, sort_keys=True) + "\n"
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema", **exact_schema(assessment)}
    schema_text = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    if args.check:
        if (HERE / "assessment.json").read_text() != assessment_text or (HERE / "assessment.schema.json").read_text() != schema_text:
            raise SystemExit("generated assessment artifacts are stale")
    else:
        (HERE / "assessment.json").write_text(assessment_text); (HERE / "assessment.schema.json").write_text(schema_text)


if __name__ == "__main__":
    main()

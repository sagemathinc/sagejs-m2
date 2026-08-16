#!/usr/bin/env python3
"""Generate the receipt-bound clu-002178 bounded-feasibility assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name: str):
    return json.loads((HERE / name).read_text())


def receipt(name: str) -> dict:
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def exact_schema(value):
    if isinstance(value, dict):
        return {"type": "object", "additionalProperties": False, "required": list(value),
                "properties": {key: exact_schema(item) for key, item in value.items()}}
    if isinstance(value, list):
        result = {"type": "array", "minItems": len(value), "maxItems": len(value), "items": False}
        if value:
            result["prefixItems"] = [exact_schema(item) for item in value]
        return result
    return {"const": value}


def generate():
    source, scope = load("assessment.source.json"), load("scope.json")
    oracle, benchmark = load("sage-10.9-oracle.json"), load("benchmark-sage-10.9.json")
    provider, audit = load("provider-measurement.json"), load("prerequisite-audit.json")
    assigned = [op for package in source["workPackages"] for op in package["operationIds"]]
    ids = {row["id"] for row in scope["operations"]}
    packages = {row["id"] for row in source["workPackages"]}
    deps = {dep for row in source["workPackages"] for dep in row["dependsOn"]}
    expected_signatures = {
        row["publicName"].removeprefix("sage.calculus.riemann.")
        for row in scope["operations"]
    }
    dependency_map = {
        row["id"]: row["dependsOn"] for row in source["workPackages"]
    }

    def acyclic() -> bool:
        visiting = set()
        visited = set()

        def visit(package_id):
            if package_id in visiting:
                return False
            if package_id in visited:
                return True
            visiting.add(package_id)
            if not all(visit(dependency) for dependency in dependency_map[package_id]):
                return False
            visiting.remove(package_id)
            visited.add(package_id)
            return True

        return all(visit(package_id) for package_id in dependency_map)

    result = {**source,
              "scopeReceipt": receipt("scope.json"),
              "measurementReceipts": {name: receipt(name) for name in (
                  "sage-10.9-oracle.json", "benchmark-sage-10.9.json",
                  "provider-measurement.json", "prerequisite-audit.json")},
              "generatorReceipts": {name: receipt(name) for name in (
                  "generate_scope.py", "capture_sage_10_9.py", "benchmark_sage_10_9.py",
                  "measure_providers.py", "audit_prerequisites.py", "assessment.source.json")},
              "resourceConclusion": {"largestCollocationPoints": benchmark["policy"]["sizes"][-1],
                                     "largestMaximumNanoseconds": benchmark["rows"][-1]["maximumNanoseconds"],
                                     "processMaximumRssKiB": benchmark["processMaximumRssKiB"]},
              "gates": {
                  "exactFrozenScope": scope["counts"] == {"operations": 15, "occurrences": 15} and all(scope["gates"].values()),
                  "sageSourcePinned": oracle["authority"]["sourceSha256"] == scope["sourceAuthority"]["sourceSha256"],
                  "all15SignaturesCaptured": set(oracle["signatures"]) == expected_signatures,
                  "independentInvariantsPass": all(oracle["independentInvariants"].values()),
                  "benchmarkBounded": benchmark["policy"]["sizes"] == [8, 16, 32, 64] and all(row["invariantPassed"] for row in benchmark["rows"]),
                  "providerLimitationExplicit": provider["inProcessProviderCallsMeasured"] is False
                  and provider["selectedWorkloadChildProcesses"] == []
                  and provider["observedProviderChildProcesses"] == [],
                  "prerequisiteGapDerived": audit["decision"]["leafImplementationSound"] is False,
                  "operationPartitionExact": len(assigned) == len(set(assigned)) == 15 and set(assigned) == ids,
                  "packageDependenciesClosedAndAcyclic": deps <= packages and acyclic(),
                  "partialImplementationRejected": True,
              }}
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema",
              "$id": "https://sagejs.org/schemas/m2/clu-002178-bounded-feasibility.schema.json",
              **exact_schema(result)}
    return result, schema


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result, schema = generate()
    outputs = {HERE / "assessment.json": json.dumps(result, indent=2, sort_keys=True) + "\n",
               HERE / "assessment.schema.json": json.dumps(schema, indent=2, sort_keys=True) + "\n"}
    if args.check:
        stale = [str(path) for path, text in outputs.items() if not path.exists() or path.read_text() != text]
        if stale:
            raise SystemExit(f"stale generated assessment: {stale}")
    else:
        for path, text in outputs.items():
            path.write_text(text)


if __name__ == "__main__":
    main()

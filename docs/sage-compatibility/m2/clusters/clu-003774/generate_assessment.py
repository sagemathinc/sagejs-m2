#!/usr/bin/env python3
"""Generate and receipt-bind the closed super-tableau assessment."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EVIDENCE = ("scope.json", "sage-10.9-oracle.json", "benchmark-sage-10.9.json", "prerequisite-audit.json", "host-resources.json")


def load(name):
    return json.loads((HERE / name).read_text())


def receipt(name):
    path = HERE / name
    return {"path": name, "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def is_finite_acyclic(packages):
    """Return whether the materialized package dependency graph is a DAG."""
    package_ids = {package["id"] for package in packages}
    if len(package_ids) != len(packages):
        return False
    dependencies = {package["id"]: set(package["dependsOn"]) for package in packages}
    if any(not edges <= package_ids for edges in dependencies.values()):
        return False
    remaining = set(package_ids)
    resolved = set()
    while remaining:
        ready = {package for package in remaining if dependencies[package] <= resolved}
        if not ready:
            return False
        remaining -= ready
        resolved |= ready
    return True


def build():
    source, scope, oracle, benchmark, audit, host = (load(name) for name in ("assessment-source.json", *EVIDENCE))
    selected = {x["id"] for x in scope["operations"]}
    covered = [op for package in source["workPackages"] for op in package["selectedOperationIds"]]
    package_ids = {x["id"] for x in source["workPackages"]}
    if len(covered) != len(set(covered)) or set(covered) != selected:
        raise RuntimeError("work-package operation partition is not exact")
    if not is_finite_acyclic(source["workPackages"]):
        raise RuntimeError("work-package dependency graph is not a finite DAG")
    total = {key: sum(x["personDays"][key] for x in source["workPackages"]) for key in ("minimum", "maximum")}
    gates = {
        "scopeClosed": all(scope["gates"].values()),
        "oracleClosed": all(oracle["gates"].values()),
        "prerequisiteAuditClosed": all(audit["gates"].values()),
        "exactOperationPartition": set(covered) == selected and len(covered) == len(set(covered)) == 15,
        "finiteAcyclicPackageGraph": len(package_ids) == 5 and is_finite_acyclic(source["workPackages"]),
        "noWholeCasRuntime": not oracle["providerBoundary"]["providerModulesLoadedBySelectedProbe"],
        "portableImplementationDeferred": source["disposition"] == "bounded-feasibility" and not audit["conclusion"]["soundLeafImplementationPossible"],
        "resourceEnvelopeBound": host["reproductionEnvelope"]["minimumRamBytes"] <= host["memoryBytes"]["MemTotal"]
        and host["reproductionEnvelope"]["minimumFreeDiskBytes"] <= host["persistentVolume"]["freeBytes"],
    }
    if not all(gates.values()):
        raise RuntimeError(f"assessment gate failed: {gates}")
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-bounded-feasibility-assessment",
        "assessmentContract": "sagejs-m2-bounded-feasibility-v1",
        "clusterId": "clu-003774",
        "disposition": source["disposition"],
        "reviewState": "unreviewed-candidate",
        "rationale": source["rationale"],
        "acceptedLimitations": source["acceptedLimitations"],
        "authority": {"operations": scope["operations"], "occurrences": scope["occurrences"], "source": scope["sourceAuthority"]},
        "semanticOracle": oracle,
        "benchmark": benchmark,
        "compatibilityGap": audit,
        "hostResources": host,
        "workPackages": source["workPackages"],
        "effort": {"totalPersonDays": total, "criticalPathPersonDays": total, "derivation": "All implementation packages depend transitively on foundations and integration follows the three selected-surface packages; conservative critical path equals the full package sum."},
        "evidenceReceipts": {name: receipt(name) for name in EVIDENCE},
        "gates": gates,
    }


def schema(value, title):
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "title": title, "const": value}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = load("assessment-source.json")
    outputs = {
        "assessment.json": build(),
        "assessment-source.schema.json": schema(source, "Closed super-tableau assessment source"),
    }
    outputs["assessment.schema.json"] = schema(outputs["assessment.json"], "Closed super-tableau bounded-feasibility assessment")
    for name, value in outputs.items():
        rendered = json.dumps(value, indent=2, sort_keys=True) + "\n"
        path = HERE / name
        if args.check:
            if not path.is_file() or path.read_text() != rendered:
                raise SystemExit(f"stale generated artifact: {path}")
        else:
            path.write_text(rendered)


if __name__ == "__main__":
    main()

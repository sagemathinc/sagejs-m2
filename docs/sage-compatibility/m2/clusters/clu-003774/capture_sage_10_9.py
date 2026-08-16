#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 super-tableau semantics and measurements."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import resource
import statistics
import sys
import time
from pathlib import Path

SOURCE_SHA256 = "c6753b14b708c81ac9fbedd8204829b136446b9ed78c4a9795405181cf1afddf"


def stable(value):
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    if isinstance(value, (list, tuple)):
        return [stable(x) for x in value]
    if isinstance(value, dict):
        return {str(k): stable(v) for k, v in value.items()}
    return repr(value)


def outcome(fn):
    try:
        return {"status": "returned", "value": stable(fn())}
    except Exception as error:
        return {"status": "raised", "type": type(error).__name__, "message": str(error)}


def rows(tableau):
    return [[repr(entry) for entry in row] for row in tableau]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--oracle-output", type=Path, required=True)
    parser.add_argument("--benchmark-output", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise SystemExit("pinned source drift")

    import sage.all  # noqa: F401 -- initialize Sage's coercion universe
    provider_names = ("sage.interfaces.gap", "sage.interfaces.maxima", "sage.interfaces.singular", "cypari2", "sage.libs.gap", "sage.libs.pari", "sage.libs.singular")
    provider_baseline = {name for name in sys.modules if name.startswith(provider_names)}
    from sage.combinat.shifted_primed_tableau import PrimedEntry
    from sage.combinat.super_tableau import (
        SemistandardSuperTableau,
        SemistandardSuperTableaux,
        SemistandardSuperTableaux_all,
        StandardSuperTableau,
        StandardSuperTableaux,
        StandardSuperTableaux_all,
        StandardSuperTableaux_shape,
        StandardSuperTableaux_size,
    )

    cases = {
        "semistandardConstruction": outcome(lambda: rows(SemistandardSuperTableau([["1p", 2, "3'"], [2, 3]]))),
        "semistandardEmpty": outcome(lambda: rows(SemistandardSuperTableau([]))),
        "semistandardParent": outcome(lambda: repr(SemistandardSuperTableaux())),
        "semistandardAllIdentity": outcome(lambda: SemistandardSuperTableaux() is SemistandardSuperTableaux_all()),
        "semistandardElementBinding": outcome(lambda: SemistandardSuperTableaux.Element is SemistandardSuperTableau),
        "semistandardMembershipTrue": outcome(lambda: [[1, 2], [2]] in SemistandardSuperTableaux()),
        "semistandardMembershipFalse": outcome(lambda: [[1, 2], [1]] in SemistandardSuperTableaux()),
        "semistandardBadRow": outcome(lambda: SemistandardSuperTableau([[1, 3, 2]])),
        "semistandardBadColumn": outcome(lambda: SemistandardSuperTableau([[1, 2], [1]])),
        "semistandardPrimedRepeat": outcome(lambda: SemistandardSuperTableau([["1p", "1p"]])),
        "standardConstruction": outcome(lambda: rows(StandardSuperTableau([["1p", 1, "2p"], [2]]))),
        "standardIsStandard": outcome(lambda: StandardSuperTableau([["1p", 1]]).is_standard()),
        "standardBadBijection": outcome(lambda: StandardSuperTableau([[1, 2, 3], [4, 5]])),
        "standardAllIdentity": outcome(lambda: StandardSuperTableaux() is StandardSuperTableaux_all()),
        "standardElementBinding": outcome(lambda: StandardSuperTableaux.Element is StandardSuperTableau),
        "standardNegative": outcome(lambda: StandardSuperTableaux(-1)),
        "standardSkew": outcome(lambda: StandardSuperTableaux([[2, 1], [1]])),
        "sizeClass": outcome(lambda: type(StandardSuperTableaux(4)) is StandardSuperTableaux_size),
        "shapeClass": outcome(lambda: type(StandardSuperTableaux([3, 2])) is StandardSuperTableaux_shape),
        "sizeFourList": outcome(lambda: [rows(x) for x in StandardSuperTableaux(4)]),
        "shape32List": outcome(lambda: [rows(x) for x in StandardSuperTableaux([3, 2])]),
        "sizeCardinalities": outcome(lambda: [int(StandardSuperTableaux(n).cardinality()) for n in range(11)]),
        "shapeCardinalities": outcome(lambda: {str(p): int(StandardSuperTableaux(p).cardinality()) for p in ([], [5], [2, 2], [3, 2, 1], [6, 5, 5, 3])}),
        "sizeMembership": outcome(lambda: [x in StandardSuperTableaux(3) for x in ([["1p", 1, "2p"]], [["1p", 1]], 1)]),
        "primedOrder": outcome(lambda: [repr(PrimedEntry("1p").increase_half()), repr(PrimedEntry("1p").increase_half().increase_half())]),
    }

    tree = ast.parse(source.decode())
    imports = sorted({node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module})
    selected_prefixes = ("sage.combinat.super_tableau", "sage.combinat.tableau", "sage.combinat.shifted_primed_tableau", "sage.combinat.partition", "sage.combinat.skew_partition", "sage.sets.", "sage.categories.", "sage.structure.parent")
    loaded = sorted(name for name in sys.modules if name.startswith(selected_prefixes))
    provider_loaded = {name for name in sys.modules if name.startswith(provider_names)}
    provider_delta = sorted(provider_loaded - provider_baseline)
    oracle = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-super-tableau-sage-10.9-oracle",
        "clusterId": "clu-003774",
        "source": {"path": str(args.source), "bytes": len(source), "lines": len(source.splitlines()), "sha256": SOURCE_SHA256},
        "runtime": {"python": sys.version.split()[0], "sageVersion": outcome(lambda: __import__("sage.env", fromlist=["SAGE_VERSION"]).SAGE_VERSION)["value"], "platform": platform.platform()},
        "cases": cases,
        "providerBoundary": {"sourceImports": imports, "loadedSelectedModules": loaded, "providerModulesAtSageStartup": sorted(provider_baseline), "providerModulesLoadedBySelectedProbe": provider_delta, "qualification": "The selected source has no whole-CAS import or static provider clue. The delta is measured after Sage startup because sage.all itself initializes optional provider bindings; loaded-module evidence is supporting process evidence, not an ELF-call claim."},
        "gates": {"caseCount": len(cases), "allCasesObserved": len(cases) == 25, "sourceDigestBound": True, "noProviderModulesLoadedBySelectedProbe": not provider_delta},
    }
    args.oracle_output.write_text(json.dumps(oracle, indent=2, sort_keys=True) + "\n")

    benchmarks = []
    for n in (4, 6, 8, 10, 12):
        samples = []
        observed = None
        for i in range(9):
            start = time.perf_counter_ns()
            parent = StandardSuperTableaux(n)
            observed = int(parent.cardinality())
            if n <= 10:
                materialized = list(parent)
                if len(materialized) != observed:
                    raise RuntimeError("enumeration/cardinality mismatch")
            elapsed = time.perf_counter_ns() - start
            if i >= 2:
                samples.append(elapsed)
        benchmarks.append({"size": n, "cardinality": observed, "operation": "construct, cardinality, and materialize when size <= 10", "samplesNanoseconds": samples, "medianNanoseconds": int(statistics.median(samples))})
    benchmark = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-super-tableau-sage-10.9-benchmark",
        "clusterId": "clu-003774",
        "host": {"hostname": platform.node(), "platform": platform.platform(), "logicalCpuCount": os.cpu_count()},
        "policy": {"warmups": 2, "samples": 7, "freshParentEachSample": True, "equivalenceGate": "enumerated length equals cardinality for sizes through 10"},
        "benchmarks": benchmarks,
        "resources": {"maxRssKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
    }
    args.benchmark_output.write_text(json.dumps(benchmark, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()

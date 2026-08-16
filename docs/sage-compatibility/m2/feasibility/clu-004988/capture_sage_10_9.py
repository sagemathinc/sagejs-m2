#!/usr/bin/env python3
"""Capture a deterministic Sage 10.9 semantic oracle for lazy species."""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import sys
from pathlib import Path

from sage.all import QQ, SymmetricGroup
from sage.rings.lazy_species import LazyCombinatorialSpecies


def stable(value: object) -> object:
    if isinstance(value, dict):
        return {str(key): stable(item) for key, item in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [stable(item) for item in value]
    return str(value)


def main() -> int:
    output = Path(sys.argv[1])
    scope = json.loads(Path(sys.argv[2]).read_text())
    os.environ["M2_FEASIBILITY_TRACE_TOKEN"] = "lazy-species"
    ring = LazyCombinatorialSpecies(QQ, "X")
    x = ring._first_ngens(1)[0]
    sets = ring.Sets()
    group_species = ring(SymmetricGroup)
    inverse_group_species = 1 / group_species
    probes = {
        "element": {"parent": repr(ring), "x": repr(x)},
        "polynomial": repr(sets.polynomial(4)),
        "restrict": repr(sets.restrict(1, 4).polynomial(3)),
        "revert": stable((x + x * x).revert()[:6]),
        "structures": stable(list(sets.structures([1, 2, 3]))),
        "generating_series": stable(sets.generating_series()[:6]),
        "isotype_generating_series": stable(sets.isotype_generating_series()[:6]),
        "cycle_index_series": stable(sets.cycle_index_series()[:4]),
        "multivariate": repr(LazyCombinatorialSpecies(QQ, "X, Y")),
        "repr": repr(ring),
        "inverse_group_species": stable(inverse_group_species[:6]),
    }
    cases = []
    module = sys.modules["sage.rings.lazy_species"]
    for operation in scope["operations"]:
        name = operation["doctestName"]
        short = name.rsplit(".", 1)[-1]
        key = {
            "polynomial": "polynomial",
            "restrict": "restrict",
            "revert": "revert",
            "structures": "structures",
            "generating_series": "generating_series",
            "isotype_generating_series": "isotype_generating_series",
            "cycle_index_series": "cycle_index_series",
            "_repr_": "repr",
            "__init__": "multivariate",
        }.get(short, "element")
        target: object = module
        resolved = True
        try:
            for part in name.removeprefix("sage.rings.lazy_species.").split("."):
                target = getattr(target, part)
            signature = str(inspect.signature(target))
            qualname = getattr(target, "__qualname__", None)
            source_line = inspect.getsourcelines(target)[1]
        except (AttributeError, OSError, TypeError, ValueError):
            resolved = False
            signature = None
            qualname = None
            source_line = None
        cases.append(
            {
                "operationId": operation["id"],
                "doctestName": name,
                "occurrenceCount": len(operation["occurrenceIds"]),
                "resolvedCallable": resolved,
                "signature": signature,
                "qualname": qualname,
                "sourceLine": source_line,
                "probe": key,
                "result": probes[key],
            }
        )
    invariants = {
        "exactCaseSet": len(cases) == 23 and {row["operationId"] for row in cases} == {row["id"] for row in scope["operations"]},
        "setExponentialSeries": probes["generating_series"] == ["1", "1", "1/2", "1/6", "1/24", "1/120"],
        "setIsotypeSeries": probes["isotype_generating_series"] == ["1", "1", "1", "1", "1", "1"],
        "setCycleIndexHomogeneous": probes["cycle_index_series"] == ["h[]", "h[1]", "h[2]", "h[3]"],
        "restrictionBounds": probes["restrict"] == "X + E_2 + E_3",
        "reversionCatalanSigns": probes["revert"] == ["X", "-X^2", "2*X^3", "-5*X^4", "14*X^5"],
        "setStructureUnique": probes["structures"] == [["1", "2", "3"]],
        "multivariateParent": "X, Y" in probes["multivariate"],
        "groupSpeciesInverse": len(probes["inverse_group_species"]) == 6,
    }
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-oracle",
        "clusterId": "clu-004988",
        "target": {"version": "10.9", "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},
        "cases": cases,
        "invariants": invariants,
    }
    payload["caseDigest"] = hashlib.sha256(json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if not all(invariants.values()):
        raise RuntimeError(invariants)
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

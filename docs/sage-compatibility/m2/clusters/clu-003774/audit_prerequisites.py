#!/usr/bin/env python3
"""Measure the Sage.js prerequisite boundary for super tableaux."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
ROOTS = (REPO / "src/baselib", REPO / "src/lib")
SELECTED = (
    "SemistandardSuperTableau", "StandardSuperTableau", "SemistandardSuperTableaux",
    "StandardSuperTableaux", "PrimedEntry", "Tableau", "Tableaux",
    "SemistandardTableaux", "StandardTableaux", "Partition", "Partitions_n",
    "DisjointUnionEnumeratedSets", "FiniteEnumeratedSets", "InfiniteEnumeratedSets",
    "Family", "UniqueRepresentation",
)


def build():
    files = sorted(path for root in ROOTS for path in root.rglob("*.py"))
    hits = {name: [] for name in SELECTED}
    hashed = []
    for path in files:
        text = path.read_text(errors="replace")
        found = []
        for name in SELECTED:
            lines = [i for i, line in enumerate(text.splitlines(), 1) if name in line]
            if lines:
                hits[name].append({"path": path.relative_to(REPO).as_posix(), "lines": lines})
                found.append(name)
        if found:
            hashed.append({"path": path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "matchedNames": found})
    exact_selected = [name for name in SELECTED[:4] if hits[name]]
    required_stack = {name: bool(hits[name]) for name in SELECTED[4:]}
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-super-tableau-prerequisite-audit",
        "clusterId": "clu-003774",
        "searchedRoots": [path.relative_to(REPO).as_posix() for path in ROOTS],
        "searchedPythonFiles": len(files),
        "symbolHits": hits,
        "matchedFileReceipts": hashed,
        "conclusion": {
            "selectedSurfaceAlreadyImplemented": not not exact_selected,
            "implementedSelectedNames": exact_selected,
            "requiredStackAvailability": required_stack,
            "soundLeafImplementationPossible": False,
            "reason": "Sage.js lacks the tableau value hierarchy, primed-entry alphabet, partition enumeration, and enumerated-parent protocols that define construction, parent identity, iteration, containment, and cardinality for the selected surface.",
        },
        "gates": {
            "selectedSurfaceAbsent": not exact_selected,
            "tableauStackAbsent": not any(required_stack[name] for name in ("PrimedEntry", "Tableau", "Tableaux", "SemistandardTableaux", "StandardTableaux")),
            "enumeratedParentStackAbsent": not any(required_stack[name] for name in ("DisjointUnionEnumeratedSets", "FiniteEnumeratedSets", "InfiniteEnumeratedSets", "Family")),
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=HERE / "prerequisite-audit.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != rendered:
            raise SystemExit(f"stale audit: {args.output}")
    else:
        args.output.write_text(rendered)


if __name__ == "__main__":
    main()

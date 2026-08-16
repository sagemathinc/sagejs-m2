#!/usr/bin/env python3
"""Audit the current Sage.js prerequisites for ``clu-002494``."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(root: Path) -> dict:
    baselib = root / "src/baselib/groups.py"
    source = baselib.read_text()
    canonical = root / "src/lib/sage/groups/perm_gps"
    families = [
        {
            "id": "lightweight-permutation-core",
            "status": "partial",
            "evidence": "src/baselib/groups.py provides enumerative PermutationGroupParent/Element for small guided-tour groups.",
            "missing": "labelled-domain SymmetricGroup parents, cross-parent element conversion, subgroup ambient identity, coercion maps, and scalable stabilizer chains",
        },
        {
            "id": "canonical-perm-gps-package",
            "status": "missing",
            "evidence": "src/lib/sage/groups/perm_gps is absent",
            "missing": "all six selected canonical modules and publication imports",
        },
        {
            "id": "partition-refinement-engine",
            "status": "missing",
            "evidence": "no Sage.js PartitionStack/StabilizerChain/get_aut_gp_and_can_lab implementation",
            "missing": "owned canonical labeling, coset representatives, bases, strong generators, and canonical relabeling",
        },
        {
            "id": "binary-code-structures",
            "status": "missing",
            "evidence": "LinearBinaryCodeStruct and NonlinearBinaryCodeStruct are absent",
            "missing": "code-word refinement callbacks and automorphism group contracts",
        },
        {
            "id": "matrix-refinement-structures",
            "status": "missing",
            "evidence": "MatrixStruct partition-refinement wrapper is absent despite general matrix arithmetic",
            "missing": "symbol-cell refinement and canonical matrix automorphism output",
        },
        {
            "id": "portable-group-identification",
            "status": "missing",
            "evidence": "group_id, primitive identification, and simple-group type information are absent",
            "missing": "Sage.js-owned algorithms and deterministic repository-owned identification data",
        },
        {
            "id": "primitive-small-group-data",
            "status": "missing",
            "evidence": "PrimitiveGroup and SmallPermutationGroup catalogs are absent",
            "missing": "repository-owned data with provenance/license review and stable group construction",
        },
        {
            "id": "cactus-coercion",
            "status": "missing",
            "evidence": "CactusGroup and SymmetricGroup coercion maps are absent",
            "missing": "parent-aware cactus-to-permutation conversion",
        },
        {
            "id": "portable-provider-policy",
            "status": "missing",
            "evidence": "selected upstream behavior uses GAP-backed identities/catalog objects, while M2 forbids a GAP runtime dependency",
            "missing": "owned algorithms/data or deterministic Sage.js capability failures, tested without provider probes",
        },
        {
            "id": "four-platform-publication",
            "status": "missing",
            "evidence": "no selected module implementation or platform receipt exists",
            "missing": "Linux x64/arm64, native Windows x64, and macOS arm64 differential/resource receipts",
        },
    ]
    partial = sum(row["status"] == "partial" for row in families)
    missing = sum(row["status"] == "missing" for row in families)
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-permutation-group-prerequisite-audit",
        "clusterId": "clu-002494",
        "repositoryFacts": {
            "canonicalPackageExists": canonical.exists(),
            "baselibGroupsSha256": sha256(baselib),
            "baselibHasPermutationGroup": "def PermutationGroup(" in source,
            "baselibHasSymmetricGroup": "def SymmetricGroup(" in source,
            "baselibHasGroupId": "def group_id(" in source,
            "baselibHasAmbientGroup": "def ambient_group(" in source,
            "baselibHasCrossParentConversion": "_set_permutation_group_element" in source,
        },
        "families": families,
        "summary": {
            "partial": partial,
            "missing": missing,
            "completeSelectedSurfaceImplementableInClaim": False,
        },
        "gates": {
            "canonicalPackageAbsent": not canonical.exists(),
            "partialCoreQualified": partial == 1,
            "missingFamiliesExact": missing == 9,
            "noCompleteLeafClaim": not canonical.exists() and missing == 9,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[5])
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("prerequisite-audit.json"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    encoded = (json.dumps(build(args.repo_root.resolve()), indent=2) + "\n").encode()
    if args.check:
        if not args.output.exists() or args.output.read_bytes() != encoded:
            raise SystemExit(f"stale prerequisite audit: {args.output}")
        return 0
    args.output.write_bytes(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

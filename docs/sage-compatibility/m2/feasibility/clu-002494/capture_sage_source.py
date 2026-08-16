#!/usr/bin/env python3
"""Capture pinned Sage source boundaries for the selected doctest owners."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
DEFINITIONS = {
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label": (
        "src/sage/groups/perm_gps/partn_ref/automorphism_group_canonical_label.pyx",
        1,
        137,
        "module contract and Cython partition-refinement ABI",
    ),
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.?": (
        "src/sage/groups/perm_gps/partn_ref/automorphism_group_canonical_label.pyx",
        138,
        174,
        "test_get_aut_gp_and_can_lab_trivially",
    ),
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.test_intersect_parabolic_with_alternating": (
        "src/sage/groups/perm_gps/partn_ref/automorphism_group_canonical_label.pyx",
        175,
        215,
        "test_intersect_parabolic_with_alternating",
    ),
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.coset_rep": (
        "src/sage/groups/perm_gps/partn_ref/automorphism_group_canonical_label.pyx",
        227,
        297,
        "coset_rep",
    ),
    "sage.groups.perm_gps.partn_ref.refinement_binary.LinearBinaryCodeStruct.automorphism_group": (
        "src/sage/groups/perm_gps/partn_ref/refinement_binary.pyx",
        254,
        280,
        "LinearBinaryCodeStruct.automorphism_group",
    ),
    "sage.groups.perm_gps.partn_ref.refinement_binary.NonlinearBinaryCodeStruct.automorphism_group": (
        "src/sage/groups/perm_gps/partn_ref/refinement_binary.pyx",
        529,
        561,
        "NonlinearBinaryCodeStruct.automorphism_group",
    ),
    "sage.groups.perm_gps.partn_ref.refinement_matrices.MatrixStruct.automorphism_group": (
        "src/sage/groups/perm_gps/partn_ref/refinement_matrices.pyx",
        172,
        200,
        "MatrixStruct.automorphism_group",
    ),
    "sage.groups.perm_gps.permgroup.PermutationGroup_generic.group_id": (
        "src/sage/groups/perm_gps/permgroup.py",
        2382,
        2397,
        "PermutationGroup_generic.group_id",
    ),
    "sage.groups.perm_gps.permgroup.PermutationGroup_generic.group_primitive_id": (
        "src/sage/groups/perm_gps/permgroup.py",
        2409,
        2440,
        "PermutationGroup_generic.group_primitive_id",
    ),
    "sage.groups.perm_gps.permgroup.PermutationGroup_generic.isomorphism_type_info_simple_group": (
        "src/sage/groups/perm_gps/permgroup.py",
        4181,
        4223,
        "PermutationGroup_generic.isomorphism_type_info_simple_group",
    ),
    "sage.groups.perm_gps.permgroup.PermutationGroup_subgroup.ambient_group": (
        "src/sage/groups/perm_gps/permgroup.py",
        5283,
        5302,
        "PermutationGroup_subgroup.ambient_group",
    ),
    "sage.groups.perm_gps.permgroup_element.PermutationGroupElement._set_permutation_group_element": (
        "src/sage/groups/perm_gps/permgroup_element.pyx",
        607,
        660,
        "PermutationGroupElement._set_permutation_group_element",
    ),
    "sage.groups.perm_gps.permgroup_named.SymmetricGroup._from_cactus_group_element": (
        "src/sage/groups/perm_gps/permgroup_named.py",
        359,
        374,
        "SymmetricGroup._from_cactus_group_element",
    ),
    "sage.groups.perm_gps.permgroup_named.PrimitiveGroup.group_primitive_id": (
        "src/sage/groups/perm_gps/permgroup_named.py",
        2329,
        2342,
        "PrimitiveGroup.group_primitive_id",
    ),
    "sage.groups.perm_gps.permgroup_named.SmallPermutationGroup.gap_small_group": (
        "src/sage/groups/perm_gps/permgroup_named.py",
        3577,
        3594,
        "SmallPermutationGroup.gap_small_group",
    ),
}
PROVIDER_PATTERN = re.compile(
    r"\b(?:libgap|_libgap_|IdGroup|PrimitiveIdentification|SmallGroup|gap_small_group)\b"
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-root", type=Path, required=True)
    parser.add_argument("--scope", type=Path, default=Path(__file__).with_name("scope.json"))
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).with_name("source-authority.json")
    )
    args = parser.parse_args()
    sage_root = args.sage_root.resolve()
    observed_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=sage_root, text=True
    ).strip()
    if observed_commit != COMMIT:
        raise SystemExit(f"expected Sage {COMMIT}, got {observed_commit}")
    scope = json.loads(args.scope.read_text())
    by_name = {
        row["operation"]["doctestName"]: row for row in scope["operationBindings"]
    }
    if set(by_name) != set(DEFINITIONS):
        raise SystemExit("selected doctest/source-boundary map drifted")
    files = {}
    definitions = []
    for name, (path_text, start, end, symbol) in sorted(DEFINITIONS.items()):
        path = sage_root / path_text
        data = path.read_bytes()
        lines = data.decode("utf-8").splitlines()
        segment = "\n".join(lines[start - 1 : end]) + "\n"
        frozen_hashes = {
            row["provenance"]["sourceFileSha256"]
            for row in by_name[name]["occurrences"]
        }
        if frozen_hashes != {sha256(data)}:
            raise SystemExit(f"frozen source hash mismatch for {name}")
        provider_lines = [
            {"line": start + offset, "textSha256": sha256(line.encode()), "tokens": sorted(set(PROVIDER_PATTERN.findall(line)))}
            for offset, line in enumerate(lines[start - 1 : end])
            if PROVIDER_PATTERN.search(line)
        ]
        files[path_text] = {"bytes": len(data), "sha256": sha256(data)}
        definitions.append(
            {
                "doctestName": name,
                "operationId": by_name[name]["operation"]["id"],
                "path": path_text,
                "startLine": start,
                "endLine": end,
                "symbol": symbol,
                "segmentSha256": sha256(segment.encode()),
                "providerLines": provider_lines,
            }
        )
    direct = [row for row in definitions if row["providerLines"]]
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-source-authority",
        "clusterId": "clu-002494",
        "target": {"version": "10.9", "commit": COMMIT},
        "files": [{"path": path, **facts} for path, facts in sorted(files.items())],
        "definitions": definitions,
        "directProviderDefinitions": [row["operationId"] for row in direct],
        "limitations": [
            "Provider-line matches prove source-local lexical use, not runtime call counts.",
            "The 107 historical clues are separate module-level evidence and are not attributed to selected definitions by proximity.",
            "Constructors and prerequisites outside a selected method body can still be essential to that method's observable behavior.",
        ],
        "gates": {
            "commitExact": observed_commit == COMMIT,
            "allDefinitionsBound": len(definitions) == 15,
            "allOperationsBound": {row["operationId"] for row in definitions}
            == {row["operation"]["id"] for row in scope["operationBindings"]},
            "allFileHashesMatchFrozenOccurrences": True,
            "providerMatchesQualified": all(row["providerLines"] for row in direct),
        },
    }
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

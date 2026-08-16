#!/usr/bin/env python3
"""Capture bounded direct-operation Sage 10.9 oracle/resource evidence."""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import hashlib
import io
import json
import platform
import resource
import time
from pathlib import Path

from sage.all import (
    CyclicPermutationGroup,
    DihedralGroup,
    GF,
    KleinFourGroup,
    PermutationGroup,
    PrimitiveGroup,
    SmallPermutationGroup,
    SymmetricGroup,
    groups,
    matrix,
)
from sage.groups.perm_gps.partn_ref import automorphism_group_canonical_label as agcl
from sage.groups.perm_gps.partn_ref.refinement_binary import (
    LinearBinaryCodeStruct,
    NonlinearBinaryCodeStruct,
)
from sage.groups.perm_gps.partn_ref.refinement_matrices import MatrixStruct
from sage.groups.perm_gps.permgroup import PermutationGroup_subgroup
from sage.version import version as sage_version


CLUSTER_ID = "clu-002494"


def set_trace_token() -> None:
    token = __import__("os").environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if not token:
        return
    encoded = token.encode("ascii")
    if len(encoded) > 15:
        raise RuntimeError("native trace token exceeds the 15-byte interposer limit")
    setter = ctypes.CDLL(None).m2_trace_set_token
    setter.argtypes = [ctypes.c_char_p]
    setter.restype = None
    setter(encoded)


def digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def printed(callable_):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        result = callable_()
    return {"stdout": stream.getvalue(), "returnIsNone": result is None}


def module_import():
    return {
        "module": agcl.__name__,
        "exports": all(
            hasattr(agcl, name)
            for name in (
                "test_get_aut_gp_and_can_lab_trivially",
                "test_intersect_parabolic_with_alternating",
                "coset_rep",
            )
        ),
    }


def trivial_refinement():
    return printed(lambda: agcl.test_get_aut_gp_and_can_lab_trivially())


def alternating_refinement():
    return printed(lambda: agcl.test_intersect_parabolic_with_alternating())


def coset_representative():
    return list(agcl.coset_rep())


def linear_code_automorphism():
    generators, order, base = LinearBinaryCodeStruct(
        matrix(GF(2), [[1, 1, 1, 1]])
    ).automorphism_group()
    return {"generators": generators, "order": int(order), "base": base}


def nonlinear_code_automorphism():
    value = MatrixStruct  # keep import initialization outside the measured constructor
    del value
    code = NonlinearBinaryCodeStruct(
        matrix(
            GF(2),
            [
                [1, 1, 1, 0, 0, 0],
                [1, 1, 0, 1, 0, 0],
                [1, 0, 1, 1, 0, 0],
                [0, 1, 1, 1, 0, 0],
                [0, 0, 0, 0, 1, 0],
                [0, 0, 0, 0, 0, 1],
            ],
        )
    )
    generators, order, base = code.automorphism_group()
    return {"generators": generators, "order": int(order), "base": base}


def matrix_automorphism():
    generators, order, base = MatrixStruct(
        matrix(GF(3), [[0, 1, 2], [0, 2, 1]])
    ).automorphism_group()
    return {"generators": generators, "order": int(order), "base": base}


def group_id():
    group = PermutationGroup([[(1, 2, 3), (4, 5)], [(1, 2)]])
    return [int(value) for value in group.group_id()]


def group_primitive_id():
    group = PermutationGroup([[(1, 2, 3, 4, 5)], [(1, 5), (2, 4)]])
    return {"id": int(group.group_primitive_id()), "degree": int(group.degree())}


def simple_group_info():
    info = CyclicPermutationGroup(5).isomorphism_type_info_simple_group()
    return {name: str(info[name]) for name in ("name", "parameter", "series", "shortname")}


def ambient_group():
    ambient = DihedralGroup(4)
    subgroup = PermutationGroup_subgroup(
        ambient, list(CyclicPermutationGroup(4).gens())
    )
    return {
        "identityPreserved": subgroup.ambient_group() is ambient,
        "equal": subgroup.ambient_group() == ambient,
        "ambientOrder": int(ambient.order()),
    }


def cross_parent_conversion():
    s1 = SymmetricGroup(5)
    s2 = SymmetricGroup(6)
    s3 = SymmetricGroup([1, 3, 5])
    equalities = [
        bool(left(right((1, 3))) == left((1, 3)))
        for left in (s1, s2, s3)
        for right in (s1, s2, s3)
    ]
    failures = []
    for callable_ in (lambda: s3(s2("(1,2,3)")), lambda: s1(s2("(1,6)"))):
        try:
            callable_()
        except Exception as error:
            failures.append({"type": type(error).__name__, "message": str(error)})
    return {"equalities": equalities, "failures": failures}


def cactus_conversion():
    cactus = groups.misc.Cactus(3)
    s12, s13, s23 = cactus.gens()
    return repr(SymmetricGroup(5)._from_cactus_group_element(s12 * s23 * s13))


def named_primitive_id():
    group = PrimitiveGroup(5, 2)
    return {"id": int(group.group_primitive_id()), "degree": int(group.degree())}


def small_group_object():
    group = SmallPermutationGroup(168, 41)
    gap_group = group.gap_small_group()
    return {
        "order": int(group.order()),
        "gapOrder": int(gap_group.Size()),
        "isPcGroup": bool(gap_group.IsPcGroup()),
    }


CASES = {
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label": module_import,
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.?": trivial_refinement,
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.coset_rep": coset_representative,
    "sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.test_intersect_parabolic_with_alternating": alternating_refinement,
    "sage.groups.perm_gps.partn_ref.refinement_binary.LinearBinaryCodeStruct.automorphism_group": linear_code_automorphism,
    "sage.groups.perm_gps.partn_ref.refinement_binary.NonlinearBinaryCodeStruct.automorphism_group": nonlinear_code_automorphism,
    "sage.groups.perm_gps.partn_ref.refinement_matrices.MatrixStruct.automorphism_group": matrix_automorphism,
    "sage.groups.perm_gps.permgroup.PermutationGroup_generic.group_id": group_id,
    "sage.groups.perm_gps.permgroup.PermutationGroup_generic.group_primitive_id": group_primitive_id,
    "sage.groups.perm_gps.permgroup.PermutationGroup_generic.isomorphism_type_info_simple_group": simple_group_info,
    "sage.groups.perm_gps.permgroup.PermutationGroup_subgroup.ambient_group": ambient_group,
    "sage.groups.perm_gps.permgroup_element.PermutationGroupElement._set_permutation_group_element": cross_parent_conversion,
    "sage.groups.perm_gps.permgroup_named.PrimitiveGroup.group_primitive_id": named_primitive_id,
    "sage.groups.perm_gps.permgroup_named.SmallPermutationGroup.gap_small_group": small_group_object,
    "sage.groups.perm_gps.permgroup_named.SymmetricGroup._from_cactus_group_element": cactus_conversion,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("scope", type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    scope = json.loads(args.scope.read_text())
    by_name = {
        row["operation"]["doctestName"]: row["operation"]["id"]
        for row in scope["operationBindings"]
    }
    if set(by_name) != set(CASES):
        raise RuntimeError("oracle case map does not exactly cover selected operations")
    set_trace_token()
    runs = []
    for repetition in range(args.repetitions):
        cases = []
        for name, callable_ in CASES.items():
            rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            started = time.perf_counter_ns()
            result = callable_()
            elapsed = time.perf_counter_ns() - started
            rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            cases.append(
                {
                    "operationId": by_name[name],
                    "doctestName": name,
                    "directInvocation": True,
                    "result": result,
                    "resultSha256": digest(result),
                    "wallNanoseconds": elapsed,
                    "maxRssKilobytesBefore": rss_before,
                    "maxRssKilobytesAfter": rss_after,
                }
            )
        runs.append({"repetition": repetition, "cases": cases})
    stable = {
        name: len(
            {
                row["resultSha256"]
                for run in runs
                for row in run["cases"]
                if row["doctestName"] == name
            }
        )
        == 1
        for name in CASES
    }
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-permutation-group-oracle",
        "clusterId": CLUSTER_ID,
        "target": {
            "runtimeVersion": sage_version,
            "sourceAuthorityVersion": "10.9",
            "sourceAuthorityCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "runs": runs,
        "stableResults": stable,
        "limitations": [
            "Each selected doctest block has one direct representative; this does not replay all 78 frozen occurrences.",
            "Resource observations are Linux x64 process high-water marks and must not be transferred to other platforms.",
            "Provider attribution is established separately; elapsed times include any lazy initialization in the shared Sage process.",
        ],
        "gates": {
            "allOperationsDirect": all(
                len(run["cases"]) == 15 and all(row["directInvocation"] for row in run["cases"])
                for run in runs
            ),
            "operationIdsExact": all(
                {row["operationId"] for row in run["cases"]} == set(by_name.values())
                for run in runs
            ),
            "threeRuns": len(runs) == 3,
            "resultsStable": all(stable.values()),
            "runtimeIsSage10_9": sage_version.startswith("10.9"),
        },
    }
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Capture direct Sage 10.9 semantics for every `clu-000050` operation."""

from __future__ import annotations

import ctypes
import hashlib
import importlib
import inspect
import json
import os
import sys
from pathlib import Path

from sage.all import J0
from sage.modular.abvar.abvar import ModularAbelianVariety_abstract
from sage.modular.abvar.cuspidal_subgroup import (
    CuspidalSubgroup,
    CuspidalSubgroup_generic,
    RationalCuspSubgroup,
    RationalCuspidalSubgroup,
)


def set_trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if not token:
        return
    encoded = token.encode("ascii")
    if len(encoded) > 15:
        raise RuntimeError("native trace token exceeds the 15-byte interposer limit")
    setter = ctypes.CDLL(None).m2_trace_set_token
    setter.argtypes = [ctypes.c_char_p]
    setter.restype = None
    setter(encoded)


def observed(callable_) -> dict[str, object]:
    try:
        value = callable_()
        text = repr(value)
        return {
            "status": "returned",
            "type": type(value).__name__,
            "reprPreview": text[:500],
            "reprSha256": hashlib.sha256(text.encode()).hexdigest(),
        }
    except Exception as exc:  # pragma: no cover - captured as authority evidence
        text = str(exc)
        return {
            "status": "raised",
            "type": type(exc).__name__,
            "messagePreview": text[:500],
            "messageSha256": hashlib.sha256(text.encode()).hexdigest(),
        }


def signature(target) -> str:
    try:
        return str(inspect.signature(target))
    except (TypeError, ValueError):
        return "direct-language-operation"


def main() -> int:
    output = Path(sys.argv[1])
    scope = json.loads(Path(sys.argv[2]).read_text())
    set_trace_token()

    module = importlib.import_module("sage.modular.abvar.cuspidal_subgroup")
    variety = J0(27)
    cuspidal = CuspidalSubgroup(variety)
    rational_cusp = RationalCuspSubgroup(variety)
    rational_cuspidal = RationalCuspidalSubgroup(variety)
    actions = {
        "sage.modular.abvar.cuspidal_subgroup": (
            module,
            lambda: importlib.import_module("sage.modular.abvar.cuspidal_subgroup"),
        ),
        "sage.modular.abvar.cuspidal_subgroup.bool": (bool, lambda: bool(cuspidal)),
        "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup": (
            CuspidalSubgroup,
            lambda: CuspidalSubgroup(variety),
        ),
        "sage.modular.abvar.cuspidal_subgroup.RationalCuspSubgroup": (
            RationalCuspSubgroup,
            lambda: RationalCuspSubgroup(variety),
        ),
        "sage.modular.abvar.cuspidal_subgroup.RationalCuspidalSubgroup": (
            RationalCuspidalSubgroup,
            lambda: RationalCuspidalSubgroup(variety),
        ),
        "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup._repr_": (
            CuspidalSubgroup._repr_,
            lambda: cuspidal._repr_(),
        ),
        "sage.modular.abvar.cuspidal_subgroup.RationalCuspSubgroup._repr_": (
            RationalCuspSubgroup._repr_,
            lambda: rational_cusp._repr_(),
        ),
        "sage.modular.abvar.cuspidal_subgroup.RationalCuspidalSubgroup._repr_": (
            RationalCuspidalSubgroup._repr_,
            lambda: rational_cuspidal._repr_(),
        ),
        "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup.lattice": (
            CuspidalSubgroup.lattice,
            lambda: cuspidal.lattice(),
        ),
        "sage.modular.abvar.cuspidal_subgroup.RationalCuspSubgroup.lattice": (
            RationalCuspSubgroup.lattice,
            lambda: rational_cusp.lattice(),
        ),
        "sage.modular.abvar.cuspidal_subgroup.RationalCuspidalSubgroup.lattice": (
            RationalCuspidalSubgroup.lattice,
            lambda: rational_cuspidal.lattice(),
        ),
        "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup_generic._compute_lattice": (
            CuspidalSubgroup_generic._compute_lattice,
            lambda: cuspidal._compute_lattice(),
        ),
        "sage.modular.abvar.abvar.ModularAbelianVariety_abstract._ambient_cuspidal_subgroup": (
            ModularAbelianVariety_abstract._ambient_cuspidal_subgroup,
            lambda: variety._ambient_cuspidal_subgroup(),
        ),
        "sage.modular.abvar.abvar.ModularAbelianVariety_abstract.cuspidal_subgroup": (
            ModularAbelianVariety_abstract.cuspidal_subgroup,
            lambda: variety.cuspidal_subgroup(),
        ),
        "sage.modular.abvar.abvar.ModularAbelianVariety_abstract.rational_cuspidal_subgroup": (
            ModularAbelianVariety_abstract.rational_cuspidal_subgroup,
            lambda: variety.rational_cuspidal_subgroup(),
        ),
    }
    selected = {row["doctestName"]: row for row in scope["operations"]}
    if set(selected) != set(actions):
        raise RuntimeError("selected operation/action mapping drifted")
    cases = []
    for name in sorted(actions):
        target, action = actions[name]
        cases.append(
            {
                "operationId": selected[name]["id"],
                "doctestName": name,
                "signature": signature(target),
                "directInvocation": True,
                "observed": observed(action),
            }
        )
    if not all(row["observed"]["status"] == "returned" for row in cases):
        raise RuntimeError("not every selected operation returned")
    by_name = {row["doctestName"]: row["observed"] for row in cases}
    cusp_lattice = (
        "Free module of degree 2 and rank 2 over Integer Ring\n"
        "Echelon basis matrix:\n[1/3   0]\n[  0 1/3]"
    )
    rational_lattice = (
        "Free module of degree 2 and rank 2 over Integer Ring\n"
        "Echelon basis matrix:\n[1/3   0]\n[  0   1]"
    )
    invariants = {
        "cuspidalClassExact": by_name[
            "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup"
        ]["reprPreview"]
        == "Cuspidal subgroup with invariants [3, 3] over QQ of Abelian variety J0(27) of dimension 1",
        "rationalCuspClassExact": by_name[
            "sage.modular.abvar.cuspidal_subgroup.RationalCuspSubgroup"
        ]["reprPreview"]
        == "Subgroup generated by differences of rational cusps with invariants [3] over QQ of Abelian variety J0(27) of dimension 1",
        "rationalCuspidalClassExact": by_name[
            "sage.modular.abvar.cuspidal_subgroup.RationalCuspidalSubgroup"
        ]["reprPreview"]
        == "Rational cuspidal subgroup with invariants [3] over QQ of Abelian variety J0(27) of dimension 1",
        "cuspidalLatticeExact": by_name[
            "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup.lattice"
        ]["reprPreview"]
        == cusp_lattice,
        "rationalLatticesExact": all(
            by_name[name]["reprPreview"] == rational_lattice
            for name in (
                "sage.modular.abvar.cuspidal_subgroup.RationalCuspSubgroup.lattice",
                "sage.modular.abvar.cuspidal_subgroup.RationalCuspidalSubgroup.lattice",
            )
        ),
        "representationsExact": all(
            "J0(27) of dimension 1" in by_name[name]["reprPreview"]
            for name in (
                "sage.modular.abvar.cuspidal_subgroup.CuspidalSubgroup._repr_",
                "sage.modular.abvar.cuspidal_subgroup.RationalCuspSubgroup._repr_",
                "sage.modular.abvar.cuspidal_subgroup.RationalCuspidalSubgroup._repr_",
            )
        ),
        "ambientSubgroupExact": by_name[
            "sage.modular.abvar.abvar.ModularAbelianVariety_abstract._ambient_cuspidal_subgroup"
        ]["reprPreview"]
        == "Finite subgroup with invariants [3, 3] over QQ of Abelian variety J0(27) of dimension 1",
        "publicSubgroupsExact": by_name[
            "sage.modular.abvar.abvar.ModularAbelianVariety_abstract.cuspidal_subgroup"
        ]["reprPreview"]
        == "Finite subgroup with invariants [3, 3] over QQ of Abelian variety J0(27) of dimension 1"
        and by_name[
            "sage.modular.abvar.abvar.ModularAbelianVariety_abstract.rational_cuspidal_subgroup"
        ]["reprPreview"]
        == "Finite subgroup with invariants [3] over QQ of Abelian variety J0(27) of dimension 1",
        "truthinessExact": by_name[
            "sage.modular.abvar.cuspidal_subgroup.bool"
        ]["reprPreview"]
        == "True",
    }
    if len(cases) != 15 or len(invariants) != 9 or not all(invariants.values()):
        raise RuntimeError({"cases": cases, "invariants": invariants})
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-direct-operation-oracle",
        "clusterId": "clu-000050",
        "target": {
            "version": "10.9",
            "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        },
        "fixture": "J0(27)",
        "cases": cases,
        "invariants": invariants,
    }
    payload["caseDigest"] = hashlib.sha256(
        json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

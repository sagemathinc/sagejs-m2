#!/usr/bin/env python3
"""Capture direct per-symbol Sage 10.9 evidence for modular forms."""

from __future__ import annotations

import ctypes
import hashlib
import inspect
import json
import os
import sys
from pathlib import Path

from sage.all import (
    GF,
    ZZ,
    CyclotomicField,
    DirichletGroup,
    Gamma1,
    GammaH,
    prime_range,
)
from sage.modular.modform.constructor import (
    CuspForms,
    EisensteinForms,
    canonical_parameters,
)
from sage.modular.modform.cuspidal_submodule import CuspidalSubmodule
from sage.modular.modform.eis_series import (
    compute_eisenstein_params,
    eisenstein_series_lseries,
    eisenstein_series_qexp,
)
from sage.modular.modform.eis_series_cython import eisenstein_series_poly
from sage.modular.modform.eisenstein_submodule import (
    EisensteinSubmodule_eps,
    EisensteinSubmodule_g0_Q,
    EisensteinSubmodule_g1_Q,
    EisensteinSubmodule_gH_Q,
    EisensteinSubmodule_params,
    cyclotomic_restriction,
    cyclotomic_restriction_tower,
)
from sage.modular.modform.element import EisensteinSeries, delta_lseries
from sage.modular.modform.l_series_gross_zagier_coeffs import bqf_theta_series
from sage.modular.modform.space import contains_each
from sage.modular.modform.vm_basis import delta_qexp


TARGETS = {
    "sage.modular.modform.element.EisensteinSeries.L": EisensteinSeries.L,
    "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_gH_Q": EisensteinSubmodule_gH_Q,
    "sage.modular.modform.element.EisensteinSeries.psi": EisensteinSeries.psi,
    "sage.modular.modform.element.EisensteinSeries.chi": EisensteinSeries.chi,
    "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_params.parameters": EisensteinSubmodule_params.parameters,
    "sage.modular.modform.eisenstein_submodule.cyclotomic_restriction_tower": cyclotomic_restriction_tower,
    "sage.modular.modform.eis_series.eisenstein_series_qexp": eisenstein_series_qexp,
    "sage.modular.modform.element.EisensteinSeries.character": EisensteinSeries.character,
    "sage.modular.modform.eis_series.eisenstein_series_lseries": eisenstein_series_lseries,
    "sage.modular.modform.constructor.CuspForms": CuspForms,
    "sage.modular.modform.constructor.canonical_parameters": canonical_parameters,
    "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_g1_Q": EisensteinSubmodule_g1_Q,
    "sage.modular.modform.element.EisensteinSeries.new_level": EisensteinSeries.new_level,
    "sage.modular.modform.eis_series_cython.eisenstein_series_poly": eisenstein_series_poly,
    "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_eps": EisensteinSubmodule_eps,
    "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_params.change_ring": EisensteinSubmodule_params.change_ring,
    "sage.modular.modform.element.EisensteinSeries.M": EisensteinSeries.M,
    "sage.modular.modform.constructor.EisensteinForms": EisensteinForms,
    "sage.modular.modform.space.contains_each": contains_each,
    "sage.modular.modform.element.EisensteinSeries.t": EisensteinSeries.t,
    "sage.modular.modform.element.delta_lseries": delta_lseries,
    "sage.modular.modform.eis_series.compute_eisenstein_params": compute_eisenstein_params,
    "sage.modular.modform.cuspidal_submodule.CuspidalSubmodule.modular_symbols": CuspidalSubmodule.modular_symbols,
    "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_g0_Q": EisensteinSubmodule_g0_Q,
    "sage.modular.modform.element.EisensteinSeries.parameters": EisensteinSeries.parameters,
    "sage.modular.modform.eisenstein_submodule.cyclotomic_restriction": cyclotomic_restriction,
    "sage.modular.modform.element.EisensteinSeries": EisensteinSeries,
    "sage.modular.modform.vm_basis.delta_qexp": delta_qexp,
    "sage.modular.modform.l_series_gross_zagier_coeffs.bqf_theta_series": bqf_theta_series,
}


def set_trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        if len(token.encode("ascii")) > 15:
            raise RuntimeError(
                "native trace token exceeds the 15-byte interposer limit"
            )
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def signature(target: object) -> str:
    try:
        return str(inspect.signature(target))
    except (TypeError, ValueError):
        wrapped = getattr(target, "f", None)
        if wrapped is None:
            raise
        return str(inspect.signature(wrapped))


def observed(callable_: object) -> dict[str, object]:
    try:
        value = callable_()
        text = repr(value)
        return {
            "status": "returned",
            "type": type(value).__name__,
            "reprSha256": hashlib.sha256(text.encode()).hexdigest(),
            "reprPreview": text[:300].replace("\n", " "),
        }
    except Exception as exc:
        text = str(exc)
        return {
            "status": "raised",
            "type": type(exc).__name__,
            "messageSha256": hashlib.sha256(text.encode()).hexdigest(),
            "messagePreview": text[:300].replace("\n", " "),
        }


def main() -> int:
    output = Path(sys.argv[1])
    scope = json.loads(Path(sys.argv[2]).read_text())
    set_trace_token()

    g0 = EisensteinForms(11, 2)
    g1 = EisensteinForms(Gamma1(5), 4)
    gh = EisensteinForms(GammaH(5, [4]), 4)
    eps = EisensteinForms(DirichletGroup(5).gen(0) ** 2, 4)
    rich_series = eps.eisenstein_series()[0]
    chi, psi, t = rich_series.parameters()
    cusp = CuspForms(11, 2)
    field12 = CyclotomicField(12)
    field6 = CyclotomicField(6)
    field33 = CyclotomicField(33)

    actions = {
        "sage.modular.modform.element.EisensteinSeries.L": lambda: EisensteinSeries.L(
            rich_series
        ),
        "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_gH_Q": lambda: (
            EisensteinSubmodule_gH_Q(gh.ambient_module())
        ),
        "sage.modular.modform.element.EisensteinSeries.psi": lambda: (
            EisensteinSeries.psi(rich_series)
        ),
        "sage.modular.modform.element.EisensteinSeries.chi": lambda: (
            EisensteinSeries.chi(rich_series)
        ),
        "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_params.parameters": lambda: (
            EisensteinSubmodule_params.parameters.f(g0)
        ),
        "sage.modular.modform.eisenstein_submodule.cyclotomic_restriction_tower": lambda: (
            cyclotomic_restriction_tower(field12, field6)(
                field12.gen() ** 2 + field12.gen()
            )
        ),
        "sage.modular.modform.eis_series.eisenstein_series_qexp": lambda: (
            eisenstein_series_qexp(4, 6, ZZ, normalization="integral")
        ),
        "sage.modular.modform.element.EisensteinSeries.character": lambda: (
            EisensteinSeries.character.f(rich_series)
        ),
        "sage.modular.modform.eis_series.eisenstein_series_lseries": lambda: (
            eisenstein_series_lseries(16)
        ),
        "sage.modular.modform.constructor.CuspForms": lambda: CuspForms(11, 2),
        "sage.modular.modform.constructor.canonical_parameters": lambda: (
            canonical_parameters(5, 5, 7, ZZ)
        ),
        "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_g1_Q": lambda: (
            EisensteinSubmodule_g1_Q(g1.ambient_module())
        ),
        "sage.modular.modform.element.EisensteinSeries.new_level": lambda: (
            EisensteinSeries.new_level(rich_series)
        ),
        "sage.modular.modform.eis_series_cython.eisenstein_series_poly": lambda: (
            eisenstein_series_poly(12, 5)
        ),
        "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_eps": lambda: (
            EisensteinSubmodule_eps(eps.ambient_module())
        ),
        "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_params.change_ring": lambda: (
            EisensteinSubmodule_params.change_ring(g0, GF(5))
        ),
        "sage.modular.modform.element.EisensteinSeries.M": lambda: EisensteinSeries.M(
            rich_series
        ),
        "sage.modular.modform.constructor.EisensteinForms": lambda: EisensteinForms(
            11, 2
        ),
        "sage.modular.modform.space.contains_each": lambda: (
            contains_each(range(20), prime_range(20)),
            contains_each(range(20), range(30)),
        ),
        "sage.modular.modform.element.EisensteinSeries.t": lambda: EisensteinSeries.t(
            rich_series
        ),
        "sage.modular.modform.element.delta_lseries": lambda: delta_lseries(),
        "sage.modular.modform.eis_series.compute_eisenstein_params": lambda: (
            compute_eisenstein_params(15, 1)
        ),
        "sage.modular.modform.cuspidal_submodule.CuspidalSubmodule.modular_symbols": lambda: (
            CuspidalSubmodule.modular_symbols(cusp, sign=1)
        ),
        "sage.modular.modform.eisenstein_submodule.EisensteinSubmodule_g0_Q": lambda: (
            EisensteinSubmodule_g0_Q(g0.ambient_module())
        ),
        "sage.modular.modform.element.EisensteinSeries.parameters": lambda: (
            EisensteinSeries.parameters(rich_series)
        ),
        "sage.modular.modform.eisenstein_submodule.cyclotomic_restriction": lambda: (
            lambda pair: (pair[0](field12.gen()), pair[1])
        )(cyclotomic_restriction(field12, field33)),
        "sage.modular.modform.element.EisensteinSeries": lambda: EisensteinSeries(
            rich_series.parent(), None, t, chi, psi
        ),
        "sage.modular.modform.vm_basis.delta_qexp": lambda: delta_qexp(7),
        "sage.modular.modform.l_series_gross_zagier_coeffs.bqf_theta_series": lambda: (
            bqf_theta_series([2, 1, 5], 10)
        ),
    }
    operations = {row["publicName"]: row for row in scope["operations"]}
    if set(operations) != set(TARGETS) or set(actions) != set(TARGETS):
        raise RuntimeError("selected symbol set drifted")
    cases = []
    for public_name in sorted(TARGETS):
        target = TARGETS[public_name]
        cases.append(
            {
                "operationId": operations[public_name]["id"],
                "publicName": public_name,
                "signature": signature(target),
                "directInvocation": True,
                "observed": observed(actions[public_name]),
            }
        )

    qexp = eisenstein_series_qexp(4, 6, ZZ, normalization="integral")
    delta = delta_qexp(7)
    theta = bqf_theta_series([2, 1, 5], 10)
    canonical = canonical_parameters(5, 5, 7, ZZ)
    modular_symbols = CuspidalSubmodule.modular_symbols(cusp, sign=1)
    eisenstein_lvalue = float(eisenstein_series_lseries(16)(1))
    delta_lvalue = float(delta_lseries()(1))
    invariants = {
        "integralEisensteinQexpExact": str(qexp)
        == "1 + 240*q + 2160*q^2 + 6720*q^3 + 17520*q^4 + 30240*q^5 + O(q^6)",
        "deltaQexpExact": str(delta)
        == "q - 24*q^2 + 252*q^3 - 1472*q^4 + 4830*q^5 - 6048*q^6 + O(q^7)",
        "binaryThetaExact": theta == [1, 0, 2, 0, 0, 2, 2, 0, 4, 0, 0],
        "containmentSemanticsExact": contains_each(range(20), prime_range(20))
        and not contains_each(range(20), range(30)),
        "canonicalParametersExact": canonical[0] == 5
        and canonical[1].level() == 5
        and canonical[2] == 7
        and canonical[3] is ZZ,
        "eisensteinSubclassDimensionsExact": [
            g0.dimension(),
            g1.dimension(),
            gh.dimension(),
            eps.dimension(),
        ]
        == [1, 4, 4, 2],
        "eisensteinParameterIdentityExact": rich_series.character()
        == rich_series.chi() * rich_series.psi()
        and (rich_series.L(), rich_series.M(), rich_series.t(), rich_series.new_level())
        == (1, 5, 1, 5),
        "cuspidalModularSymbolsExact": (
            modular_symbols.dimension(),
            modular_symbols.sign(),
            modular_symbols.level(),
            modular_symbols.weight(),
        )
        == (1, 1, 11, 2),
        "lSeriesValuesExact": abs(eisenstein_lvalue - (-0.2916577247438735)) < 1e-14
        and abs(delta_lvalue - 0.03744128126851554) < 1e-14,
    }
    metadata_complete = (
        len(cases) == 29
        and {row["operationId"] for row in cases}
        == {row["id"] for row in scope["operations"]}
        and all(row["directInvocation"] and row["signature"] for row in cases)
    )
    if not metadata_complete or len(invariants) != 9 or not all(invariants.values()):
        raise RuntimeError(
            {
                "metadataComplete": metadata_complete,
                "invariants": invariants,
                "cases": cases,
            }
        )
    payload = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-direct-symbol-oracle",
        "clusterId": "clu-004983",
        "target": {
            "version": "10.9",
            "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
        },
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

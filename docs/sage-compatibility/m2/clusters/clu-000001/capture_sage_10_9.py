#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 permutation-group witnesses."""

from __future__ import annotations

import hashlib
import inspect
import json
import platform
import sys

from sage.all import AlternatingGroup, PermutationGroup, SymmetricGroup, TransitiveGroup, TransitiveGroups
from sage.groups.perm_gps.permgroup import direct_product_permgroups, from_gap_list
import sage.groups.perm_gps.permgroup as generic_module
import sage.groups.perm_gps.permgroup_named as named_module


def error(call):
    try:
        call()
    except Exception as exc:
        return {"type": type(exc).__name__, "message": str(exc)}
    raise RuntimeError("expected exception")


def source_receipt(module):
    path = inspect.getsourcefile(module)
    data = open(path, "rb").read()
    return {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def signature(value):
    try:
        return str(inspect.signature(value))
    except (TypeError, ValueError):
        return str(inspect.signature(value.f))


def main() -> None:
    c4 = PermutationGroup([[(1, 2, 3, 4)]])
    v4 = PermutationGroup([[(1, 2), (3, 4)], [(1, 3), (2, 4)]])
    s3 = SymmetricGroup(3)
    a4 = AlternatingGroup(4)
    copied = c4.__copy__()
    elements = list(c4)
    parsed = from_gap_list(c4, "[(1,2,3,4), (1,3)(2,4)]")
    action = generic_module.PermutationGroup_action(None, lambda x: (2 * x) % 7, range(7))
    direct = direct_product_permgroups([c4, s3])
    load_hap_error = error(generic_module.load_hap)
    original_load_hap = generic_module.load_hap
    generic_module.load_hap = lambda: None

    @generic_module.hap_decorator
    def hap_probe(_self, n, p=0):
        return [n, p]

    hap_decorator_cases = {
        "defaultPrime": hap_probe(None, 3),
        "explicitPrime": hap_probe(None, 3, 5),
        "compositeError": error(lambda: hap_probe(None, 3, 4)),
    }
    generic_module.load_hap = original_load_hap
    named = TransitiveGroups(4)
    counts = [int(TransitiveGroups(degree).cardinality()) for degree in range(13)]
    selected_names = {
        row
        for row in (
            "_magma_init_", "_order", "_coerce_map_from_", "_has_natural_domain",
            "_element_constructor_", "_domain_gap", "__iter__", "are_conjugate",
            "__richcmp__", "_regular_subgroup_gap", "_repr_", "__copy__", "_latex_",
            "_Hom_", "__hash__", "_subgroup_constructor", "_iteration_monogen",
        )
        if hasattr(generic_module.PermutationGroup_generic, row)
    }
    signatures = {
        name: signature(getattr(generic_module.PermutationGroup_generic, name))
        for name in sorted(selected_names)
    }
    signatures.update(
        {
            "from_gap_list": signature(from_gap_list),
            "load_hap": signature(generic_module.load_hap),
            "direct_product_permgroups": signature(direct_product_permgroups),
            "hap_decorator": signature(generic_module.hap_decorator),
            "PermutationGroup_action": signature(generic_module.PermutationGroup_action),
            "PermutationGroup_action.__init__": signature(generic_module.PermutationGroup_action.__init__),
            "PermutationGroup_action.orbits": signature(generic_module.PermutationGroup_action.orbits),
            "TransitiveGroupsOfDegree": signature(named_module.TransitiveGroupsOfDegree),
            "TransitiveGroupsOfDegree._repr_": signature(named_module.TransitiveGroupsOfDegree._repr_),
            "TransitiveGroupsOfDegree.cardinality": signature(named_module.TransitiveGroupsOfDegree.cardinality),
        }
    )
    out = {
        "schemaVersion": 1,
        "authority": {
            "release": "Sage 10.9",
            "python": platform.python_version(),
            "captureScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
            "sources": {
                "sage.groups.perm_gps.permgroup": source_receipt(generic_module),
                "sage.groups.perm_gps.permgroup_named": source_receipt(named_module),
            },
        },
        "signatures": signatures,
        "operationCoverage": {
            "op-0c4727f0be1a02d23aacae8b": ["signatures._magma_init_", "cases.generic.a4Magma"],
            "op-1aa3eb69fc32973890f7faf1": ["signatures.from_gap_list", "cases.generic.parsed"],
            "op-247616d13b4d0d44f4c11900": ["signatures.load_hap", "cases.generic.loadHapError"],
            "op-2c59cecd7b7eba4b3b0b56d7": ["signatures._order", "cases.generic.order"],
            "op-2ff4e36266e0de9d828cd886": ["signatures._coerce_map_from_", "cases.generic.coerceFromSelf"],
            "op-3516c44e42be70e26ecf41e1": ["signatures.direct_product_permgroups", "cases.generic.directProductOrder"],
            "op-38b5e215d496095175e6198b": ["signatures._has_natural_domain", "cases.generic.naturalDomain"],
            "op-3cf2cdb53892338d81dbf7d8": ["signatures.TransitiveGroupsOfDegree._repr_", "cases.transitiveGroups.repr"],
            "op-3e30c3cbfe44085237f178f0": ["signatures._element_constructor_", "cases.generic.elementConstructor"],
            "op-589e911303989c1f69a0b8dd": ["signatures._domain_gap", "cases.generic.domainGapType"],
            "op-7080d7bbb8a6aace3ee80cd2": ["signatures.PermutationGroup_action", "cases.generic.actionOrbits"],
            "op-7317917b6480d03a6aac0d2c": ["signatures.__iter__", "cases.generic.iteration"],
            "op-769e5e43d32dcb71e45834c8": ["signatures.hap_decorator", "cases.generic.hapDecorator"],
            "op-7742b420b7244d7d6970db2f": ["signatures.are_conjugate", "cases.generic.conjugacyPositive"],
            "op-8816bdc02e2dc37f30de059e": ["signatures.TransitiveGroupsOfDegree", "cases.transitiveGroups.bool"],
            "op-8d1aec94215c0d91d96a272c": ["signatures.TransitiveGroupsOfDegree", "cases.transitiveGroups.degree4Representatives"],
            "op-91a96f635ea0488c80511144": ["signatures.__richcmp__", "cases.generic.copyEqual"],
            "op-9385f41daa3dad3aaae19103": ["signatures._regular_subgroup_gap", "cases.generic.regularSubgroupGap"],
            "op-93a1f560009d7a6fb15fe1e4": ["cases.generic.repr", "cases.generic.order"],
            "op-a8c2aca86891e430cf633de3": ["signatures._repr_", "cases.generic.repr"],
            "op-ab3d26589938ba935c4eccc8": ["signatures.PermutationGroup_action.__init__", "cases.generic.actionOrbits"],
            "op-b1eac2f9a8287234e576d873": ["signatures.__copy__", "cases.generic.copyEqual"],
            "op-c7cf6972284c311801f8421e": ["signatures._latex_", "cases.generic.latex"],
            "op-cce1844f400210e24fd86abc": ["signatures._Hom_", "cases.generic.coerceFromSelf"],
            "op-d4ba0d16d9abfa58b21a24db": ["signatures.__hash__", "cases.generic.copyEqual"],
            "op-d649e37a25a52465bc84adf4": ["signatures.PermutationGroup_action.orbits", "cases.generic.actionOrbits"],
            "op-de1f0d33d781757138c34822": ["signatures._subgroup_constructor", "cases.generic.v4Order"],
            "op-e5df8112c5db8454241a81b0": ["signatures._iteration_monogen", "cases.generic.iteration"],
            "op-e9e152fc526d544ca3cbc3f9": ["signatures.TransitiveGroupsOfDegree.cardinality", "cases.transitiveGroups.countsDegree0Through12"],
        },
        "cases": {
            "transitiveGroups": {
                "repr": repr(named),
                "bool": bool(named),
                "countsDegree0Through12": counts,
                "degree4Representatives": [repr(group) for group in named],
                "degree4Orders": [int(group.order()) for group in named],
                "degree32Error": error(lambda: TransitiveGroups(32).cardinality()),
                "membershipPositive": TransitiveGroup(4, 3) in named,
                "membershipNegative": TransitiveGroup(5, 3) not in named,
            },
            "generic": {
                "repr": repr(c4),
                "latex": c4._latex_(),
                "order": int(c4.order()),
                "naturalDomain": bool(c4._has_natural_domain()),
                "iteration": [str(item) for item in elements],
                "copyEqual": copied == c4,
                "copyDistinct": copied is not c4,
                "copyHashEqual": hash(copied) == hash(c4),
                "parsed": [str(item) for item in parsed],
                "parsedParents": [item.parent() is c4 for item in parsed],
                "elementConstructor": str(c4("(1,2,3,4)")),
                "coerceFromSelf": bool(c4._coerce_map_from_(c4)),
                "conjugacyPositive": bool(s3.are_conjugate(s3((1, 2)), s3((2, 3)))),
                "conjugacyNegative": not bool(s3.are_conjugate(s3((1, 2)), s3((1, 2, 3)))),
                "v4Order": int(v4.order()),
                "a4Magma": a4._magma_init_(None),
                "directProductOrder": int(direct.order()),
                "directProductDegree": int(direct.degree()),
                "actionOrbits": [[int(x) for x in orbit] for orbit in action.orbits()],
                "domainGapType": type(c4._domain_gap()).__name__,
                "homsetType": type(c4.Hom(c4)).__name__,
                "subgroupConstructorOrder": int(c4._subgroup_constructor(c4._libgap_()).order()),
                "regularSubgroupGap": str(c4._regular_subgroup_gap()),
                "loadHapError": load_hap_error,
                "hapDecorator": hap_decorator_cases,
            },
        },
        "independentInvariants": {
            "knownTransitiveCounts": counts == [1, 1, 1, 2, 5, 5, 16, 7, 50, 34, 45, 8, 301],
            "degree4CountAndOrders": len(named) == 5 and [int(g.order()) for g in named] == [4, 4, 8, 12, 24],
            "cyclicClosure": len(elements) == 4 and all((item ** 4).is_one() for item in elements),
            "directProductOrderMultiplicative": direct.order() == c4.order() * s3.order(),
            "actionOrbitPartitionsDomain": sorted(x for orbit in action.orbits() for x in orbit) == list(range(7)),
            "parsedElementsRetainParent": all(item.parent() is c4 for item in parsed),
        },
    }
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()

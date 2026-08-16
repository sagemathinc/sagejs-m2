#!/usr/bin/env python3
"""Capture a deterministic Sage 10.9 oracle for coalgebra categories."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import platform
import resource
import time
from pathlib import Path
from typing import Any

import sage.all  # noqa: F401 -- initialize the pinned runtime before tracing
from sage.categories.coalgebras import Coalgebras
from sage.rings.rational_field import QQ


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SOURCE_SHA256 = "b4aac7a8d2ca148b82a2844416552a87570770743de782c40a07b608ce71248d"


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def trace_token() -> None:
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def class_fact(value: Any) -> dict[str, str]:
    return {
        "module": value.__module__,
        "qualname": value.__qualname__,
        "metaclass": type(value).__name__,
        "repr": repr(value),
    }


class DelegatingParent:
    def coproduct(self, value: Any) -> tuple[str, Any]:
        return ("parent-coproduct", value.label)

    def counit(self, value: Any) -> tuple[str, Any]:
        return ("parent-counit", value.label)


class DelegatingElement:
    def __init__(self, parent: DelegatingParent) -> None:
        self._parent = parent
        self.label = "x"

    def parent(self) -> DelegatingParent:
        return self._parent


class RealizedElement:
    def __init__(self, value: Any) -> None:
        self.value = value

    def coproduct(self) -> tuple[str, Any]:
        return ("realized-coproduct", self.value)

    def counit(self) -> tuple[str, Any]:
        return ("realized-counit", self.value)


class Realization:
    def __call__(self, value: Any) -> RealizedElement:
        return RealizedElement(value)


class WithRealizationsParent:
    def a_realization(self) -> Realization:
        return Realization()


def capture() -> dict[str, Any]:
    trace_token()
    started = time.perf_counter_ns()
    category = Coalgebras(QQ)
    class_names = [
        "Cocommutative",
        "DualObjects",
        "ElementMethods",
        "Filtered",
        "Graded",
        "ParentMethods",
        "Realizations",
        "SubcategoryMethods",
        "Super",
        "TensorProducts",
        "WithBasis",
        "WithRealizations",
    ]
    class_surface = {name: class_fact(getattr(Coalgebras, name)) for name in class_names}
    refinements = {
        "Cocommutative": category.Cocommutative(),
        "DualObjects": category.dual(),
        "Filtered": category.Filtered(),
        "Graded": category.Graded(),
        "Realizations": category.Realizations(),
        "Super": category.Super(),
        "TensorProducts": category.TensorProducts(),
        "WithBasis": category.WithBasis(),
        "WithRealizations": category.WithRealizations(),
    }
    refinement_surface = {
        name: {
            "repr": repr(value),
            "module": type(value).__module__,
            "qualname": type(value).__qualname__,
            "baseRing": repr(value.base_ring()),
            "cached": value is getattr(category, name)()
            if name != "DualObjects"
            else value is category.dual(),
        }
        for name, value in refinements.items()
    }
    parent = DelegatingParent()
    element = DelegatingElement(parent)
    realized_parent = WithRealizationsParent()
    delegation = {
        "elementCoproduct": list(Coalgebras.ElementMethods.coproduct(element)),
        "elementCounit": list(Coalgebras.ElementMethods.counit(element)),
        "realizationCoproduct": list(
            Coalgebras.WithRealizations.ParentMethods.coproduct(realized_parent, "x")
        ),
        "realizationCounit": list(
            Coalgebras.WithRealizations.ParentMethods.counit(realized_parent, "x")
        ),
    }
    super_categories = category.super_categories()
    cases = {
        "root": {
            **class_fact(Coalgebras),
            "categoryRepr": repr(category),
            "baseRing": repr(category.base_ring()),
            "uniqueConstruction": category is Coalgebras(QQ),
            "superCategories": [repr(value) for value in super_categories],
        },
        "selectedClassSurface": class_surface,
        "refinements": refinement_surface,
        "genericDelegation": delegation,
        "methodSurface": {
            "parentMethods": sorted(
                name for name in Coalgebras.ParentMethods.__dict__ if not name.startswith("__")
            ),
            "elementMethods": sorted(
                name for name in Coalgebras.ElementMethods.__dict__ if not name.startswith("__")
            ),
            "withRealizationsParentMethods": sorted(
                name
                for name in Coalgebras.WithRealizations.ParentMethods.__dict__
                if not name.startswith("__")
            ),
        },
        "independentInvariants": {
            "rootPreservesBaseRingIdentity": category.base_ring() is QQ,
            "rootConstructionIsCanonical": category is Coalgebras(QQ),
            "rootHasExactlyModulesSupercategory": len(super_categories) == 1
            and super_categories[0].base_ring() is QQ,
            "allRefinementsPreserveBaseRing": all(
                value.base_ring() is QQ for value in refinements.values()
            ),
            "allRefinementsAreCanonical": all(
                row["cached"] for row in refinement_surface.values()
            ),
            "tensorReferencesRoot": refinements["TensorProducts"].base_category()
            is category,
            "dualAddsAlgebras": any(
                "algebras over Rational Field" in repr(value)
                for value in refinements["DualObjects"].super_categories()
            ),
            "elementDelegatesToParent": Coalgebras.ElementMethods.coproduct(element)
            == ("parent-coproduct", "x"),
            "realizationDelegatesThroughChosenRealization": delegation[
                "realizationCounit"
            ]
            == ["realized-counit", "x"],
        },
    }
    if not all(cases["independentInvariants"].values()):
        raise AssertionError("independent invariant failed")
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-oracle",
        "clusterId": "clu-001160",
        "target": {"sageVersion": "10.9", "sageCommit": SAGE_COMMIT},
        "source": {
            "path": "src/sage/categories/coalgebras.py",
            "sha256": SOURCE_SHA256,
        },
        "host": {
            "machine": platform.machine(),
            "logicalCpus": os.cpu_count(),
            "python": platform.python_version(),
        },
        "cases": cases,
        "caseDigest": digest(cases),
        "telemetry": {
            "wallNanoseconds": time.perf_counter_ns() - started,
            "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("sage-10.9-oracle.json"))
    args = parser.parse_args()
    args.output.write_text(json.dumps(capture(), indent=2, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

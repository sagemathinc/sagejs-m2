#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 semantics for ``clu-002264``."""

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

import sage.all  # noqa: F401 -- initialize the complete pinned Sage runtime
from sage.categories.groups import Groups
from sage.env import SAGE_VERSION
from sage.groups.indexed_free_group import (
    IndexedFreeAbelianGroup,
    IndexedFreeGroup,
    IndexedGroup,
)
from sage.rings.integer_ring import ZZ


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"


def native_trace_token() -> None:
    """Switch an optional M2 ELF interposer from initialization to this case."""
    token = os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter = ctypes.CDLL(None).m2_trace_set_token
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(token.encode("ascii"))


def error(call: Any) -> dict[str, str]:
    try:
        call()
    except Exception as exc:
        return {"type": type(exc).__name__, "message": str(exc)}
    raise AssertionError("expected an exception")


def digest(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def capture() -> dict[str, Any]:
    native_trace_token()
    started = time.perf_counter_ns()
    finite = Groups().free(index_set=tuple("abc"), prefix="F")
    a, b, c = finite.gens()
    word = a * b**2 * c**-3 * a
    inverse = ~word
    left = a * b**2 * c**2
    right = c**-4 * b * a**-1

    abelian = Groups().Commutative().free(index_set=(2, -1, 7), prefix="A")
    u, v, w = (abelian.gen(index) for index in (2, -1, 7))
    vector = u * v**-3 * w**2 * u**4

    empty = Groups().free(index_set=(), prefix="E")
    infinite = Groups().free(index_set=ZZ, prefix="Z")
    direct = IndexedFreeGroup(tuple("abc"), "D")
    direct_again = IndexedFreeGroup(tuple("abc"), "D")
    direct_abelian = IndexedFreeAbelianGroup(tuple("abc"), "C")

    word_list = word.to_word_list()
    sign_balance: dict[str, int] = {}
    for index, sign in word_list:
        key = repr(index)
        sign_balance[key] = sign_balance.get(key, 0) + sign

    cases = {
        "classSurface": {
            "indexedGroupModule": IndexedGroup.__module__,
            "freeGroupModule": IndexedFreeGroup.__module__,
            "freeAbelianGroupModule": IndexedFreeAbelianGroup.__module__,
            "elementClass": type(a).__qualname__,
            "abelianElementClass": type(u).__qualname__,
            "directUniqueRepresentation": direct is direct_again,
            "directRepr": repr(direct),
            "directAbelianRepr": repr(direct_abelian),
        },
        "finiteParent": {
            "repr": repr(finite),
            "rank": repr(finite.rank()),
            "order": repr(finite.order()),
            "generatorsRepr": repr(finite.group_generators()),
            "gensAliasIsCached": finite.gens() is finite.group_generators(),
            "generatorReprs": [repr(value) for value in finite.gens()],
            "oneRepr": repr(finite.one()),
            "oneIsCached": finite.one() is finite.one(),
            "invalidGenerator": error(lambda: finite.gen("z")),
        },
        "freeWord": {
            "repr": repr(word),
            "length": word.length(),
            "len": len(word),
            "wordList": [[repr(index), sign] for index, sign in word_list],
            "signBalance": sign_balance,
            "inverseRepr": repr(inverse),
            "productWithInverse": repr(word * inverse),
            "boundaryReduction": repr(left * right),
            "noncommutative": a * b != b * a,
        },
        "abelianWord": {
            "repr": repr(vector),
            "length": vector.length(),
            "wordList": [
                [repr(index), sign] for index, sign in vector.to_word_list()
            ],
            "commutative": u * v == v * u,
            "inverseRepr": repr(~vector),
            "productWithInverse": repr(vector * ~vector),
            "powerMinusTwo": repr(vector**-2),
            "listConstructor": repr(abelian([(2, 3), (2, -5), (-1, 4)])),
            "dictConstructor": repr(abelian({2: 3, -1: -2})),
            "integerConstructor": repr(abelian(7)),
        },
        "boundaryParents": {
            "emptyRank": repr(empty.rank()),
            "emptyOrder": repr(empty.order()),
            "emptyGenerators": list(empty.gens()),
            "infiniteRank": repr(infinite.rank()),
            "infiniteOrder": repr(infinite.order()),
            "infiniteGeneratorsRepr": repr(infinite.group_generators()),
            "integerGenerator": repr(infinite.gen(-12)),
        },
        "independentInvariants": {
            "freeInverseLaw": word * inverse == finite.one(),
            "freeLengthMatchesExpandedWord": word.length() == len(word_list),
            "freeAssociativitySample": (a * b) * c == a * (b * c),
            "freeIdentitySample": finite.one() * word == word * finite.one() == word,
            "abelianInverseLaw": vector * ~vector == abelian.one(),
            "abelianCommutativitySample": u * v == v * u,
            "abelianPowerLaw": vector**3 * vector**-2 == vector,
            "emptyGroupIsTrivial": empty.one() == empty.one(),
        },
    }
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-oracle",
        "clusterId": "clu-002264",
        "sageVersion": SAGE_VERSION,
        "sageCommit": SAGE_COMMIT,
        "source": {
            "path": "src/sage/groups/indexed_free_group.py",
            "sha256": "95389a0dfd55542b99ae554f1b077d2dadb64266177170b870107e50f372321d",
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
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

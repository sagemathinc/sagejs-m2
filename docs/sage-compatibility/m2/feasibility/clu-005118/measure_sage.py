#!/usr/bin/env python3
"""Generate deterministic Sage 10.9 facts and capped PQ-tree benchmarks."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import platform
import resource
import statistics
import subprocess
import time
from pathlib import Path

from sage.graphs.pq_trees import P, PQ, Q, reorder_sets
from sage.sets.set import Set


SOURCE_SHA256 = "3f22f502e2f2947faed90631c7be065df755db7b5c7a8d9a1a24c88325c7c582"
SOURCE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"


def canonical_leaf(value):
    return sorted(value)


def canonical_tree(value):
    if isinstance(value, PQ):
        return ["P" if isinstance(value, P) else "Q", [canonical_tree(x) for x in value]]
    return canonical_leaf(value)


def canonical_ordering(value):
    return [canonical_leaf(x) for x in value]


def contiguous(ordering, value):
    indices = [i for i, leaf in enumerate(ordering) if value in leaf]
    return not indices or indices == list(range(indices[0], indices[-1] + 1))


def captured(function):
    try:
        return {"status": "passed", "value": function()}
    except Exception as error:
        return {"status": "exception", "type": type(error).__name__, "message": str(error)}


def deterministic_facts():
    nested = Q([[1, 2], [2, 3], P([[2, 4], [2, 8], [2, 9]])])
    nested_before = canonical_ordering(nested.ordering())
    nested.reverse()
    nested_after = canonical_ordering(nested.ordering())

    duplicate = P([[1, 2], [2, 1], [3]])
    identity_leaf = Set([4, 5])
    identity_tree = P([identity_leaf])

    simplify_p = P([[2, 4], [1, 2], [0, 8], [0, 5]])
    simplify_q = Q([[2, 4], [1, 2], [0, 8], [0, 5]])

    p_cardinality = P([[0, 3], [1, 2], [2, 3], [2, 4], [4, 0], [2, 8], [2, 9]])
    p_before = int(p_cardinality.cardinality())
    p_status = list(p_cardinality.set_contiguous(3))
    p_after = int(p_cardinality.cardinality())

    p_orderings = P([[1], [2], [3]])
    q_orderings = Q([[1], [2], [3]])

    p_constraints = P([[0, 1], [1, 2], [2, 3], [3, 0]])
    p_constraint_statuses = [list(p_constraints.set_contiguous(v)) for v in [0, 1, 2]]
    p_impossible = captured(lambda: p_constraints.set_contiguous(3))

    q_constraint = Q([[2, 3], Q([[3, 0], [3, 1]]), Q([[4, 0], [4, 5]])])
    q_status = list(q_constraint.set_contiguous(0))
    q_impossible = captured(lambda: Q([[0, 1], [1, 2], [2, 0]]).set_contiguous(0))

    reorder_input = [Set([0, 1, 2]), Set([1, 2, 3]), Set([2, 3, 4]), Set([3, 4, 5])]
    reorder_output = reorder_sets([reorder_input[i] for i in [2, 0, 3, 1]])
    impossible_reorder = captured(
        lambda: reorder_sets([Set([0, 1]), Set([1, 2]), Set([0, 2])])
    )

    return {
        "nested": {"before": nested_before, "afterReverse": nested_after},
        "construction": {
            "duplicateChildCount": duplicate.number_of_children(),
            "duplicateOrdering": canonical_ordering(duplicate.ordering()),
            "setIdentityPreserved": next(iter(identity_tree)) is identity_leaf,
        },
        "simplify": {
            "pRight": [canonical_tree(x) for x in simplify_p.simplify(0, right=True)],
            "qRight": [canonical_tree(x) for x in simplify_q.simplify(0, right=True)],
            "invalid": captured(lambda: simplify_p.simplify(0)),
        },
        "flatten": canonical_tree(Q([P([[2, 4], [2, 8], [2, 9]])]).flatten()),
        "p": {
            "cardinalityBefore": p_before,
            "status": p_status,
            "cardinalityAfter": p_after,
            "orderings": [canonical_ordering(x) for x in p_orderings.orderings()],
        },
        "q": {
            "cardinality": q_orderings.cardinality(),
            "orderings": [canonical_ordering(x) for x in q_orderings.orderings()],
            "status": q_status,
            "treeAfterConstraint": canonical_tree(q_constraint),
        },
        "constraints": {
            "pStatuses": p_constraint_statuses,
            "pImpossible": p_impossible,
            "qImpossible": q_impossible,
        },
        "reorder": {
            "output": canonical_ordering(reorder_output),
            "allValuesContiguous": all(contiguous(reorder_output, v) for v in set().union(*reorder_input)),
            "identitySetPreserved": {id(x) for x in reorder_output} == {id(x) for x in reorder_input},
            "impossible": impossible_reorder,
            "zero": reorder_sets([]),
            "oneIdentity": (lambda x: reorder_sets(x) is x)([{1}]),
            "twoIdentity": (lambda x: reorder_sets(x) is x)([{1}, {2}]),
        },
    }


def exhaustive_invariant():
    leaves = [Set(x) for size in range(1, 4) for x in itertools.combinations(range(3), size)]
    cases = 0
    satisfiable = 0
    rejected = 0
    for size in range(1, 5):
        for indices in itertools.combinations(range(len(leaves)), size):
            family = [Set(leaves[i]) for i in indices]
            brute = any(
                all(contiguous(ordering, value) for value in {0, 1, 2})
                for ordering in itertools.permutations(family)
            )
            result = captured(lambda family=family: reorder_sets(family))
            cases += 1
            if brute:
                satisfiable += 1
                if result["status"] != "passed" or not all(contiguous(result["value"], v) for v in {0, 1, 2}):
                    raise RuntimeError({"indices": indices, "brute": brute, "result": result})
            else:
                rejected += 1
                if result["status"] != "exception" or result["message"] != "Impossible":
                    raise RuntimeError({"indices": indices, "brute": brute, "result": result})
    return {"groundSetSize": 3, "maximumFamilySize": 4, "cases": cases, "satisfiable": satisfiable, "rejected": rejected, "allMatched": True}


def benchmark_case(size):
    family = [Set([i, i + 1, i + 2]) for i in range(size)]
    permutation = list(range(size))[::2] + list(range(size))[1::2]
    shuffled = [family[i] for i in permutation]
    result = reorder_sets(shuffled)
    return all(contiguous(result, value) for value in set().union(*family))


def benchmark():
    rows = []
    for size in [8, 16, 32, 64, 128, 256]:
        samples = []
        for _ in range(7):
            start = time.perf_counter_ns()
            valid = benchmark_case(size)
            samples.append(time.perf_counter_ns() - start)
            if not valid:
                raise RuntimeError(size)
        rows.append({"familySize": size, "repetitions": 7, "wallNanoseconds": samples, "medianWallNanoseconds": int(statistics.median(samples)), "minimumWallNanoseconds": min(samples), "maximumWallNanoseconds": max(samples)})
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("/home/user/repos/sage-10.9/src/sage/graphs/pq_trees.py"))
    parser.add_argument("--facts-output", type=Path, required=True)
    parser.add_argument("--measurement-output", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.read_bytes()
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("unexpected pinned source")
    started = time.time()
    facts = {"schemaVersion": 1, "artifactKind": "sagejs-m2-pq-tree-sage-10.9-oracle", "clusterId": "clu-005118", "source": {"commit": SOURCE_COMMIT, "path": str(args.source), "bytes": len(source), "lines": len(source.splitlines()), "sha256": SOURCE_SHA256}, "facts": deterministic_facts(), "exhaustiveInvariant": exhaustive_invariant()}
    benchmarks = benchmark()
    doctest = subprocess.run(["/home/user/opt/sage-10.9/bin/python", "-m", "sage.doctest", "--long", str(args.source)], text=True, capture_output=True, timeout=120)
    output_text = doctest.stdout + doctest.stderr
    if doctest.returncode != 0 or "[90 tests" not in output_text or "All tests passed!" not in output_text:
        raise RuntimeError(output_text)
    measurement = {"schemaVersion": 1, "artifactKind": "sagejs-m2-pq-tree-sage-10.9-measurement", "clusterId": "clu-005118", "host": {"hostname": platform.node(), "platform": platform.platform(), "python": platform.python_version(), "logicalCpuCount": os.cpu_count()}, "benchmark": benchmarks, "doctest": {"command": "python -m sage.doctest --long <pinned-pq-tree-source>", "exitCode": doctest.returncode, "tests": 90, "status": "passed", "outputSha256": hashlib.sha256(output_text.encode()).hexdigest()}, "resources": {"measurementWallSeconds": time.time() - started, "parentMaxRssKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "qualifier": "RUSAGE_SELF measures only this parent; the separately invoked doctest process is excluded"}}
    args.facts_output.write_text(json.dumps(facts, indent=2, sort_keys=True) + "\n")
    args.measurement_output.write_text(json.dumps(measurement, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"facts": str(args.facts_output), "measurement": str(args.measurement_output), "doctests": 90, "invariants": facts["exhaustiveInvariant"]}, sort_keys=True))


if __name__ == "__main__":
    main()

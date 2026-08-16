#!/usr/bin/env python3
"""Generate the frozen authority frame for M2 cluster ``clu-004815``."""
from __future__ import annotations
import argparse, gzip, hashlib, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
CORPUS = REPO / "docs/sage-compatibility/generated/sage-10.9"
M2 = REPO / "docs/sage-compatibility/m2"
CLUSTER = "clu-004815"
MODULE = "sage.doctest.forker"
SOURCE_SHA = "a6fcfedb58c01342b7094728c6a0514b2716947fc2be3427bd40b6b0b45e3829"

def rows(paths):
    for path in sorted(paths):
        with gzip.open(path, "rt") as stream:
            for line in stream:
                yield path, json.loads(line)

def one(items, label):
    items = list(items)
    if len(items) != 1:
        raise RuntimeError(f"expected one {label}, found {len(items)}")
    return items[0]

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def receipt(path, selected):
    encoded = b"".join(json.dumps(x, sort_keys=True, separators=(",", ":")).encode() + b"\n" for x in selected)
    return {"path": path.relative_to(REPO).as_posix(), "bytes": path.stat().st_size,
            "sha256": digest(path), "selectedRows": len(selected),
            "selectedRowsSha256": hashlib.sha256(encoded).hexdigest()}

def build():
    cluster_root = CORPUS / "clusters"
    reviewed = one((x for _, x in rows(cluster_root.glob("reviewed-clusters-*.jsonl.gz")) if x["id"] == CLUSTER), "cluster")
    op_ids, occ_ids = set(reviewed["operationIds"]), set(reviewed["occurrenceIds"])
    ops = {x["id"]: x for _, x in rows(cluster_root.glob("canonical-operations-*.jsonl.gz")) if x["id"] in op_ids}
    occs = {x["id"]: x for _, x in rows(cluster_root.glob("input-occurrences-*.jsonl.gz")) if x["id"] in occ_ids}
    union = {oid for op in ops.values() for oid in op["occurrenceIds"]}
    candidates = CORPUS / "public-symbol-candidates.jsonl"
    source = one((json.loads(line) for line in candidates.read_text().splitlines() if json.loads(line).get("module") == MODULE), "source")
    selection_path = M2 / "pilot-selection.json"
    selection = one((x for x in json.loads(selection_path.read_text())["clusters"] if x["clusterId"] == CLUSTER), "selection")
    gates = {"exactOperations": set(ops) == op_ids and len(ops) == selection["operationCount"] == 15,
             "exactOccurrences": set(occs) == occ_ids and len(occs) == selection["occurrenceCount"] == 15,
             "operationOccurrenceUnionExact": union == occ_ids,
             "singleModule": all(x["module"] == MODULE for x in ops.values()),
             "singlePinnedSource": source["sourceSha256"] == SOURCE_SHA and source["path"] == "src/sage/doctest/forker.py",
             "noHistoricalProviderClues": selection["historicalProviderClues"] == {}}
    if not all(gates.values()): raise RuntimeError(gates)
    return {"schemaVersion": 1, "artifactKind": "sagejs-m2-bounded-feasibility-scope", "clusterId": CLUSTER,
            "selection": selection, "reviewedCluster": reviewed, "sourceAuthority": source,
            "operations": [ops[k] for k in sorted(ops)], "occurrences": [occs[k] for k in sorted(occs)],
            "receipts": {"selection": receipt(selection_path, [selection]), "sourceCandidates": receipt(candidates, [source])},
            "gates": gates}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); args=ap.parse_args()
    out=HERE/"scope.json"; rendered=json.dumps(build(),indent=2,sort_keys=True)+"\n"
    if args.check:
        if not out.is_file() or out.read_text()!=rendered: raise SystemExit("stale scope")
    else: out.write_text(rendered)
if __name__ == "__main__": main()

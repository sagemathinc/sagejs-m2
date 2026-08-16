#!/usr/bin/env python3
"""Generate the frozen clu-000694 scope from canonical M1 operations."""
import argparse, gzip, json
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[4]
IDS=set("op-046f85aef53e1be041a04a6e op-1d1aafeeeeed1a6ab0553993 op-2d420409e1d8103b3db0a88c op-2efbcedcce93a7d6e1f69af0 op-3c6c9d2f1a7f5ae954e85e39 op-488d8821acaf86912a47b112 op-6bbc7a895b7f5d59bfc89310 op-81eb439e98c5dd775b6a5c2c op-99626ce2aff20ddac3b11e55 op-a2e58bf96bb8e3c004de239e op-a8166499a2b271fdd0ca4394 op-bbabd4d792a2f9a9685c8f96 op-d891604f8262cbbb643219ef op-dfcc64917ad19ef7a5f5da23 op-f730d53c9ff95241c2d07025".split())
def build():
 reviewed_path=ROOT/"docs/sage-compatibility/generated/sage-10.9/clusters/reviewed-clusters-000.jsonl.gz"
 with gzip.open(reviewed_path,"rt") as f: reviewed=next(json.loads(line) for line in f if '"clu-000694"' in line)
 selected=set(reviewed["operationIds"])
 rows=[]
 for path in sorted((ROOT/"docs/sage-compatibility/generated/sage-10.9/clusters").glob("canonical-operations-*.jsonl.gz")):
  with gzip.open(path,"rt") as f:
   rows.extend(r for line in f if (r:=json.loads(line))["id"] in selected)
 rows.sort(key=lambda r:r["id"]); occ={x for r in rows for x in r["occurrenceIds"]}
 return {"schemaVersion":1,"clusterId":"clu-000694","reviewAuthority":{"reviewedBy":reviewed["review"]["reviewedBy"],"revision":reviewed["review"]["revision"]},"counts":{"operations":len(rows),"occurrences":len(occ)},"sourceAuthority":{"release":"Sage 10.9","path":"src/sage/topology/moment_angle_complex.py","bytes":32796,"sha256":"9b947b34dd160e875fd683064e7869ca30f3eeecbb8d52e6c3b6ebb487de5108"},"operations":rows,"gates":{"reviewedIdsExact":{r["id"] for r in rows}==selected==IDS,"reviewedOccurrencesExact":occ==set(reviewed["occurrenceIds"]),"allDoctestBlocks":all(r["kind"]=="doctest-block" for r in rows),"singleModule":{r["module"] for r in rows}=={"sage.topology.moment_angle_complex"},"exactCounts":len(rows)==15 and len(occ)==100}}
def main():
 p=argparse.ArgumentParser(); p.add_argument("--check",action="store_true"); a=p.parse_args(); text=json.dumps(build(),indent=2,sort_keys=True)+"\n"; target=HERE/"scope.json"
 if a.check and (not target.exists() or target.read_text()!=text): raise SystemExit("scope.json is stale")
 if not a.check: target.write_text(text)
if __name__=="__main__": main()

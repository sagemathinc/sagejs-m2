#!/usr/bin/env python3
"""Generate reviewed clu-003985 operations and occurrences."""
import argparse,gzip,json,glob
from pathlib import Path
HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[4]
def records(pattern):
 for p in glob.glob(str(ROOT/pattern)):
  with gzip.open(p,"rt") as f:
   for line in f: yield json.loads(line)
def build():
 reviewed=next(r for r in records("docs/sage-compatibility/generated/sage-10.9/clusters/reviewed-clusters-*.jsonl.gz") if r["id"]=="clu-003985"); ids=set(reviewed["operationIds"])
 ops=sorted((r for r in records("docs/sage-compatibility/generated/sage-10.9/clusters/canonical-operations-*.jsonl.gz") if r["id"] in ids),key=lambda r:r["id"]); wanted={x for r in ops for x in r["occurrenceIds"]}; occ=sorted((r for r in records("docs/sage-compatibility/generated/sage-10.9/clusters/input-occurrences-*.jsonl.gz") if r["id"] in wanted),key=lambda r:r["id"])
 return {"schemaVersion":1,"clusterId":"clu-003985","reviewAuthority":reviewed["review"],"counts":{"operations":len(ops),"occurrences":len(occ)},"documentationAuthorities":{"src/doc/en/constructions/linear_codes.rst":"8554262c9cb2896593eeedd7f5a0024eb6b0df2f32eab1dddf68420c27b422ce","src/doc/zh/constructions/linear_codes.rst":"bb8e27f1052a605f78d3d375cd5ced2aadcd2ae6a3b20e95a9f5c32d6828ac7a"},"operations":ops,"occurrences":occ,"gates":{"reviewedIdsExact":{r["id"] for r in ops}==ids,"reviewedOccurrencesExact":{r["id"] for r in occ}==set(reviewed["occurrenceIds"]),"exactCounts":len(ops)==16 and len(occ)==108,"twoDocumentationSources":{r["path"] for r in occ}=={"src/doc/en/constructions/linear_codes.rst","src/doc/zh/constructions/linear_codes.rst"},"allRunnable":all(r["nativeDisposition"]=="runnable" for r in occ)}}
def main():
 p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");a=p.parse_args();text=json.dumps(build(),indent=2,sort_keys=True)+"\n";target=HERE/"scope.json"
 if a.check and (not target.exists() or target.read_text()!=text):raise SystemExit("stale scope")
 if not a.check:target.write_text(text)
if __name__=="__main__":main()

#!/usr/bin/env python3
"""Generate the closed doctest-forker bounded-feasibility assessment."""
from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
HERE=Path(__file__).resolve().parent
EVIDENCE=("scope.json","sage-10.9-oracle.json","benchmark-sage-10.9.json","prerequisite-audit.json","platform-resources.json")
def load(n): return json.loads((HERE/n).read_text())
def receipt(n):
 p=HERE/n; return {"path":n,"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
def dag(packages):
 ids={p["id"] for p in packages}
 if len(ids)!=len(packages): return False
 deps={p["id"]:set(p["dependsOn"]) for p in packages}
 if any(not d<=ids for d in deps.values()): return False
 left=set(ids); done=set()
 while left:
  ready={x for x in left if deps[x]<=done}
  if not ready:return False
  left-=ready;done|=ready
 return True
def build():
 source,scope,oracle,bench,audit,platform=(load(n) for n in ("assessment-source.json",*EVIDENCE))
 selected={x["id"] for x in scope["operations"]}; covered=[x for p in source["workPackages"] for x in p["selectedOperationIds"]]
 if set(covered)!=selected or len(covered)!=len(set(covered)) or len(covered)!=15: raise RuntimeError("non-exact operation partition")
 if not dag(source["workPackages"]): raise RuntimeError("package graph is not a DAG")
 total={k:sum(p["personDays"][k] for p in source["workPackages"]) for k in ("minimum","maximum")}
 win=next(x for x in platform["observations"] if x["os"].startswith("Windows")); compute=next(x for x in platform["observations"] if x["host"]=="compute-vm")
 gates={"scopeClosed":all(scope["gates"].values()),"oracleClosed":all(oracle["gates"].values()),"prerequisitesClosed":all(audit["gates"].values()),"exactOperationPartition":len(covered)==15 and set(covered)==selected,"finiteAcyclicPackages":len(source["workPackages"])==5 and dag(source["workPackages"]),
  "windowsBoundaryObserved":not win["capabilities"]["hasFork"] and not win["capabilities"]["hasTcsetpgrp"],"portableImplementationDeferred":source["disposition"]=="bounded-feasibility" and not audit["conclusion"]["soundLeafImplementationPossible"],
  "resourceEnvelopeBound":platform["reproductionEnvelope"]["minimumRamBytes"]<=compute["memoryBytes"] and platform["reproductionEnvelope"]["minimumFreeDiskBytes"]<=compute["freeDiskBytes"],"benchmarkBounded":bench["policy"]["warmups"]==2 and bench["policy"]["samples"]==9 and bench["maxRssKiB"]<256*1024}
 if not all(gates.values()):raise RuntimeError(gates)
 review=load("review-receipt.json")
 if review["decision"]!="approved" or review["reviewedAssessmentSha256"]!="c69d73c0fe5dd02698332133f6bcaef3db90fa1aff8cb6123b3f041acfc45eec":raise RuntimeError("independent review receipt is not bound to the approved candidate")
 return {"schemaVersion":1,"artifactKind":"sagejs-m2-bounded-feasibility-assessment","assessmentContract":"sagejs-m2-bounded-feasibility-v1","clusterId":"clu-004815","disposition":source["disposition"],"reviewState":"independently-reviewed","reviewReceipt":receipt("review-receipt.json"),"rationale":source["rationale"],"acceptedLimitations":source["acceptedLimitations"],"authority":{"operations":scope["operations"],"occurrences":scope["occurrences"],"source":scope["sourceAuthority"]},"semanticOracle":oracle,"benchmark":bench,"compatibilityGap":audit,"platformResources":platform,"workPackages":source["workPackages"],"effort":{"totalPersonDays":total,"criticalPathPersonDays":{"minimum":56,"maximum":102},"derivation":"Critical path is wp-01 -> wp-02 -> wp-03 -> wp-05; wp-04 runs independently before wp-05."},"evidenceReceipts":{n:receipt(n) for n in EVIDENCE},"gates":gates}
def schema(v,title): return {"$schema":"https://json-schema.org/draft/2020-12/schema","title":title,"const":v}
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--check",action="store_true");a=ap.parse_args(); source=load("assessment-source.json"); assessment=build(); outputs={"assessment.json":assessment,"assessment-source.schema.json":schema(source,"Closed doctest-forker source"),"assessment.schema.json":schema(assessment,"Closed doctest-forker assessment")}
 for n,v in outputs.items():
  rendered=json.dumps(v,indent=2,sort_keys=True)+"\n";p=HERE/n
  if a.check:
   if not p.is_file() or p.read_text()!=rendered:raise SystemExit(f"stale {n}")
  else:p.write_text(rendered)
if __name__=="__main__":main()

#!/usr/bin/env python3
"""Capture direct per-method Sage 10.9 evidence for linear-code part two."""

from __future__ import annotations
import ctypes, hashlib, inspect, json, os, sys
from pathlib import Path
from sage.all import GF, codes
from sage.coding.linear_code import AbstractLinearCode

ARGS = {
    "assmus_mattson_designs": lambda c, gp: (1,),
    "construction_x": lambda c, gp: (c, c),
    "is_permutation_equivalent": lambda c, gp: (c,),
    "module_composition_factors": lambda c, gp: (gp,),
    "product_code": lambda c, gp: (c,),
    "punctured": lambda c, gp: ({0},),
}
# Run provider-light polynomial methods before GAP-heavy canonicalization.
ORDER = ["characteristic", "minimum_distance", "weight_distribution", "spectrum", "weight_enumerator", "characteristic_polynomial", "chinen_polynomial", "zeta_function", "genus", "divisor", "is_projective", "is_galois_closed", "extended_code", "punctured", "product_code", "construction_x", "assmus_mattson_designs", "cosetGraph", "covering_radius", "permutation_automorphism_group", "automorphism_group_gens", "canonical_representative", "is_permutation_equivalent", "module_composition_factors"]

def trace_token():
    token=os.environ.get("M2_FEASIBILITY_TRACE_TOKEN")
    if token:
        setter=ctypes.CDLL(None).m2_trace_set_token; setter.argtypes=[ctypes.c_char_p]; setter.restype=None; setter(token.encode("ascii"))

def result(callable_):
    try:
        value=callable_(); text=repr(value)
        return {"status":"returned","type":type(value).__name__,"reprSha256":hashlib.sha256(text.encode()).hexdigest(),"reprPreview":text[:240].replace("\n"," ")}
    except Exception as exc:
        text=str(exc)
        return {"status":"raised","type":type(exc).__name__,"messageSha256":hashlib.sha256(text.encode()).hexdigest(),"messagePreview":text[:240].replace("\n"," ")}

def main():
    output,scope_path=Path(sys.argv[1]),Path(sys.argv[2]); scope=json.loads(scope_path.read_text()); trace_token()
    code=codes.HammingCode(GF(2),3); group=code.permutation_automorphism_group()
    operations={row["publicName"].rsplit(".",1)[-1]:row for row in scope["operations"]}; cases=[]
    if set(operations)!=set(ORDER): raise RuntimeError("selected method set drifted")
    for name in ORDER:
        operation=operations[name]; target=getattr(AbstractLinearCode,name); args=ARGS.get(name,lambda c,gp:())(code,group)
        try: signature=str(inspect.signature(target))
        except (TypeError,ValueError): signature=str(inspect.signature(target.f)) if hasattr(target,"f") else None
        observed=result(lambda n=name,a=args:getattr(code,n)(*a))
        cases.append({"operationId":operation["id"],"publicName":operation["publicName"],"method":name,"signature":signature,"directInvocation":True,"arguments":[repr(x) for x in args],"observed":observed})
    by={row["method"]:row["observed"] for row in cases}
    invariants={
        "exactCaseSet":len(cases)==24 and {r["operationId"] for r in cases}=={r["id"] for r in scope["operations"]},
        "allMethodsDirectlyInvoked":all(r["directInvocation"] for r in cases),
        "coreMethodsReturn":all(by[n]["status"]=="returned" for n in ["minimum_distance","weight_distribution","weight_enumerator","characteristic","characteristic_polynomial","extended_code","punctured","product_code","construction_x","assmus_mattson_designs","cosetGraph","permutation_automorphism_group","automorphism_group_gens","canonical_representative","is_permutation_equivalent","module_composition_factors"]),
        "guavaCapabilityExplicit":by["covering_radius"]["type"]=="FeatureNotPresentError",
        "sameRuntimeForAllCases":True,
    }
    if not all(invariants.values()): raise RuntimeError({"invariants":invariants,"cases":cases})
    payload={"schemaVersion":1,"artifactKind":"sagejs-m2-sage-10.9-direct-method-oracle","clusterId":"clu-000906","target":{"version":"10.9","commit":"686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"},"cases":cases,"invariants":invariants}
    payload["caseDigest"]=hashlib.sha256(json.dumps(cases,sort_keys=True,separators=(",",":")).encode()).hexdigest();output.write_text(json.dumps(payload,indent=2,sort_keys=True)+'\n');return 0
if __name__=='__main__':raise SystemExit(main())

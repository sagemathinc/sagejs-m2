#!/usr/bin/env python3
"""Capture bounded timings and phase-separated child processes."""
import hashlib,json,statistics,subprocess,sys,time
children=[]; original=subprocess.Popen
class P(original):
 def __init__(self,args,*a,**kw):children.append([str(x) for x in (args if isinstance(args,(list,tuple)) else [args])]);super().__init__(args,*a,**kw)
subprocess.Popen=P
from sage.all import *
initialization=list(children);children.clear();rows=[]
def measure(name,call):
 samples=[]
 for _ in range(7):t=time.perf_counter_ns();value=call();samples.append(time.perf_counter_ns()-t)
 rows.append({"name":name,"coldNanoseconds":samples[0],"warmSamplesNanoseconds":samples[1:],"warmMedianNanoseconds":int(statistics.median(samples[1:])),"maximumNanoseconds":max(samples),"witness":str(value)})
measure("Hamming-GF3",lambda:(codes.HammingCode(GF(3),3).length(),codes.HammingCode(GF(3),3).dimension()))
measure("Golay-GF3",lambda:(codes.GolayCode(GF(3)).length(),codes.GolayCode(GF(3)).dimension()))
measure("Hamming-weight-distribution",lambda:sum(codes.HammingCode(GF(2),4).weight_distribution()))
measure("LFSR",lambda:str(lfsr_connection_polynomial(lfsr_sequence([GF(2)(1),GF(2)(0),GF(2)(0),GF(2)(1)],[GF(2)(1),GF(2)(1),GF(2)(0),GF(2)(1)],20))))
print(json.dumps({"schemaVersion":1,"release":"Sage 10.9","scriptSha256":hashlib.sha256(open(__file__,"rb").read()).hexdigest(),"policy":{"repetitions":7,"scope":"bounded representative semantic blocks","boundary":"first call is reported as cold; following six calls form the warm median and may use Sage caches"},"rows":rows,"initializationChildren":initialization,"selectedWorkloadChildren":children,"inProcessProviderCallsMeasured":False,"interpretation":"Child processes are phase-separated; in-process provider calls remain unresolved."},indent=2,sort_keys=True))

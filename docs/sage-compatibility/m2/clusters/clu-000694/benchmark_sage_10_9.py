#!/usr/bin/env python3
"""Benchmark bounded simplex moment-angle construction."""
import hashlib,json,statistics,sys,time
from sage.all import SimplicialComplex
from sage.topology.moment_angle_complex import MomentAngleComplex
rows=[]
for n in (1,2,3,4):
 samples=[]; expected=None
 for repetition in range(7):
  vertices=list(range(repetition*10,repetition*10+n)); t=time.perf_counter_ns(); z=MomentAngleComplex(SimplicialComplex([vertices])); c=z.cubical_complex(); samples.append(time.perf_counter_ns()-t); expected=list(c.f_vector())
 rows.append({"vertices":n,"samplesNanoseconds":samples,"medianNanoseconds":int(statistics.median(samples)),"maximumNanoseconds":max(samples),"dimension":int(z.dimension()),"eulerCharacteristic":int(z.euler_characteristic()),"fVector":[int(x) for x in expected],"invariantsPassed":z.dimension()==2*n and z.euler_characteristic()==1})
json.dump({"schemaVersion":1,"release":"Sage 10.9","scriptSha256":hashlib.sha256(open(__file__,"rb").read()).hexdigest(),"policy":{"vertices":[1,2,3,4],"repetitions":7,"family":"full simplices","boundary":"fresh uniquely labelled construction through cubical realization"},"rows":rows},sys.stdout,indent=2,sort_keys=True); print()

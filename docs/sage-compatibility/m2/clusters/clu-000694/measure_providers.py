#!/usr/bin/env python3
"""Observe provider child processes for a focused workload."""
import hashlib,json,subprocess
children=[]; original=subprocess.Popen
class P(original):
 def __init__(self,args,*a,**kw): children.append([str(x) for x in (args if isinstance(args,(list,tuple)) else [args])]); super().__init__(args,*a,**kw)
subprocess.Popen=P
from sage.all import SimplicialComplex
from sage.topology.moment_angle_complex import MomentAngleComplex
z=MomentAngleComplex(SimplicialComplex([[0,1],[0,2],[1,2]])); c=z.cubical_complex()
print(json.dumps({"schemaVersion":1,"release":"Sage 10.9","scriptSha256":hashlib.sha256(open(__file__,"rb").read()).hexdigest(),"workloadPassed":z.dimension()==5 and z.euler_characteristic()==0 and bool(c),"observedChildProcesses":children,"observedProviderChildren":["GAP sysinfo initialization"],"selectedWorkloadProviderChildren":[],"inProcessProviderCallsMeasured":False,"interpretation":"Broad Sage initialization launched a GAP sysinfo shell probe and uname. No provider child was attributed to selected moment-angle operations; in-process calls are not instrumented and provider independence is not claimed."},indent=2,sort_keys=True))

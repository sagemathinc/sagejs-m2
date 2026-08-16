#!/usr/bin/env python3
"""Capture Sage 10.9 moment-angle witnesses."""
import hashlib, inspect, json, sys
from sage.all import SimplicialComplex
import sage.topology.moment_angle_complex as module
from sage.topology.moment_angle_complex import MomentAngleComplex, _cubical_complex_union
source=inspect.getsourcefile(module); data=open(source,"rb").read()
z=MomentAngleComplex([[0,1],[0,2],[1,2]]); w=MomentAngleComplex([[3],[4]])
c=z.cubical_complex(); union=_cubical_complex_union(c,c)
out={"schemaVersion":1,"authority":{"release":"Sage 10.9","sourceSha256":hashlib.sha256(data).hexdigest(),"captureSha256":hashlib.sha256(open(__file__,"rb").read()).hexdigest()},"signatures":{n:str(inspect.signature(getattr(MomentAngleComplex,n))) for n in ("cubical_complex","product","dimension","euler_characteristic")},"lazyMomentAngleComplexType":type(MomentAngleComplex._moment_angle_complex).__name__,"cases":{"boundaryTriangle":{"repr":str(z),"bool":bool(z),"dimension":int(z.dimension()),"eulerCharacteristic":int(z.euler_characteristic()),"cubicalFVector":[int(x) for x in c.f_vector()],"cubicalCells":int(sum(c.f_vector()[1:]))},"product":{"repr":str(z.product(w)),"vertices":int(len(z.product(w).simplicial_complex().vertices()))},"idempotentUnion":union==c,"canonicalInput":MomentAngleComplex(SimplicialComplex([[0,1],[0,2],[1,2]])) is z},"independentInvariants":{"dimensionFormula":z.dimension()==3+2,"eulerBoundary":z.euler_characteristic()==0,"fVectorEuler":sum((-1)**i*n for i,n in enumerate(c.f_vector()[1:]))==0,"unionIdempotent":union==c}}
json.dump(out,sys.stdout,indent=2,sort_keys=True); print()

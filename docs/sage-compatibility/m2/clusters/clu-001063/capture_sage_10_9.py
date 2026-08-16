#!/usr/bin/env python3
import hashlib,inspect,json,platform,sys
from pathlib import Path
from sage.all import GF,PolynomialRing,QQ
R=PolynomialRing(QQ,'x,y',order='degrevlex');x,y=R.gens();I=R.ideal([x*y-1,y*y-x])
try:I.groebner_basis(); failure=None
except Exception as exc:failure={'type':type(exc).__name__,'message':str(exc)}
cases={'ringProtocol':{'generators':list(map(str,R.gens())),'ngens':int(R.ngens()),'termOrder':str(R.term_order()),'monomialWitness':str(2*x*y**2)},'idealProtocol':{'generators':list(map(str,I.gens())),'ring':str(I.ring())},'providerFailure':failure,'callables':{'groebner_basis':callable(I.groebner_basis),'change_ring':callable(I.change_ring),'monomial':callable(R.monomial)}}
inv={'ringProtocol':cases['ringProtocol']['ngens']==2 and cases['ringProtocol']['monomialWitness']=='2*x*y^2','idealProtocol':cases['idealProtocol']['generators']==['x*y - 1','-x + y^2'] and cases['idealProtocol']['ring']==str(R),'providerFailure':failure is not None and ('Singular' in failure['message'] or 'singular' in failure['message']),'callables':all(cases['callables'].values())}
p=Path.cwd()/'docs/sage-compatibility/m2/clusters/clu-001063/capture_sage_10_9.py';print(json.dumps({'schemaVersion':1,'sageVersion':'10.9.post1','runtime':{'executable':sys.executable,'executableSha256':hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(),'platform':platform.platform()},'scriptSha256':hashlib.sha256(p.read_bytes()).hexdigest(),'coverage':'representative-not-complete','cases':cases,'independentInvariants':inv},indent=2,sort_keys=True))

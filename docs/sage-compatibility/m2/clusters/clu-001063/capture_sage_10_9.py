#!/usr/bin/env python3
import hashlib,inspect,json,platform,sys
from pathlib import Path
from sage.all import GF,PolynomialRing,QQ
R=PolynomialRing(QQ,'x,y',order='degrevlex');x,y=R.gens();I=R.ideal([x*y-1,y*y-x]);G=I.groebner_basis();reduced=I.reduce(x*y-1)
F=PolynomialRing(GF(5),'a,b');a,b=F.gens();J=F.ideal([a*a+b,a*b-1]);H=J.groebner_basis()
cases={'rationalIdeal':{'generators':list(map(str,I.gens())),'basis':list(map(str,G)),'reducedGenerator':str(reduced),'dimension':int(I.dimension())},'finiteFieldIdeal':{'basis':list(map(str,H)),'reducedGenerators':[str(J.reduce(f)) for f in J.gens()]},'signatures':{'groebner_basis':str(inspect.signature(I.groebner_basis)),'change_ring':str(inspect.signature(I.change_ring))}}
inv={'rationalIdeal':reduced==0 and all(I.reduce(g)==0 for g in G),'finiteFieldIdeal':all(J.reduce(f)==0 for f in J.gens()) and all(J.reduce(g)==0 for g in H),'signatures':all(cases['signatures'].values())}
p=Path.cwd()/'docs/sage-compatibility/m2/clusters/clu-001063/capture_sage_10_9.py';print(json.dumps({'schemaVersion':1,'sageVersion':'10.9.post1','runtime':{'executable':sys.executable,'executableSha256':hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest(),'platform':platform.platform()},'scriptSha256':hashlib.sha256(p.read_bytes()).hexdigest(),'coverage':'representative-not-complete','cases':cases,'independentInvariants':inv},indent=2,sort_keys=True))

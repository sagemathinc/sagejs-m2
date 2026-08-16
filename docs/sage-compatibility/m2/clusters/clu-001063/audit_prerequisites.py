#!/usr/bin/env python3
import json
from pathlib import Path
R=Path(__file__).resolve().parents[5]
paths={'ring':'src/lib/sage/rings/polynomial/multi_polynomial_ring_base.py','ideal':'src/lib/sage/rings/polynomial/multi_polynomial_ideal.py'}
required={'ring':['MPolynomialRing_base','term_order','monomial','interpolation','macaulay_resultant'],'ideal':['MPolynomialIdeal','groebner_basis','groebner_cover','reduce','homogenize']}
present={}
for k,p in paths.items():
 q=R/p;t=q.read_text(errors='ignore') if q.exists() else '';present[k]={'path':p,'exists':q.is_file(),'symbols':{s:s in t for s in required[k]}}
owned='src/lib/sage/rings/polynomial' in (R/'.agents/lanes.json').read_text();ready=owned and all(x['exists'] and all(x['symbols'].values()) for x in present.values())
print(json.dumps({'schemaVersion':1,'canonicalPresence':present,'pathOwned':owned,'decision':{'leafImplementationSound':ready,'reason':'ready' if ready else 'Canonical multivariate ring and ideal protocol modules/APIs plus explicit ownership are absent.'}},indent=2,sort_keys=True))

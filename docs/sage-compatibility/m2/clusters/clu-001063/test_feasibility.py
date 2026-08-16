#!/usr/bin/env python3
import hashlib,json,subprocess,sys,unittest
from pathlib import Path
H=Path(__file__).resolve().parent
def j(n):return json.loads((H/n).read_text())
class T(unittest.TestCase):
 def test_scope(self):subprocess.run([sys.executable,H/'generate_scope.py','--check'],check=True);self.assertTrue(all(j('scope.json')['gates'].values()))
 def test_oracle(self):
  x=j('sage-10.9-oracle.json');self.assertEqual(x['scriptSha256'],hashlib.sha256((H/'capture_sage_10_9.py').read_bytes()).hexdigest());self.assertTrue(all(x['independentInvariants'].values()));self.assertIsNotNone(x['cases']['providerFailure'])
 def test_audit(self):self.assertEqual(json.loads(subprocess.check_output([sys.executable,H/'audit_prerequisites.py'])),j('prerequisite-audit.json'));self.assertFalse(j('prerequisite-audit.json')['decision']['leafImplementationSound'])
 def test_partition(self):
  ids={x['id'] for x in j('scope.json')['operations']};a=[i for p in j('assessment.json')['packages'] for i in p['operationIds']];self.assertEqual(len(a),len(set(a)));self.assertEqual(set(a),ids)
 def test_closed_package_contracts(self):
  x=j('package-contracts.json');allowed=set(x['allowedPackageFields']);names={p['name'] for p in x['packages']};assigned=[]
  for p in x['packages']:
   self.assertEqual(set(p),allowed);self.assertTrue(set(p['dependsOn'])<=names);self.assertEqual(set(p['platformPlan']),set(x['requiredPlatforms']));assigned+=p['operationIds']
   for key,fields in x['allowedNestedFields'].items():self.assertEqual(set(p[key]),set(fields))
   self.assertTrue(p['providerPolicy']['requiredProviderFree']);self.assertTrue(all(v in {'receipt','fallback receipt','fallback+provider receipts'} for v in p['platformPlan'].values()))
   self.assertEqual(set(p['benchmarkLadder']),set(x['benchmarkFieldsByPackage'][p['name']]));self.assertIn(p['effortBounds']['uncertainty'],{'low','medium','high'})
   for group in ('resourceBounds','effortBounds'):
    for bound in p[group].values():
     if isinstance(bound,dict) and 'low' in bound:self.assertEqual(set(bound),{'low','high'});self.assertLessEqual(bound['low'],bound['high'])
  self.assertEqual(len(assigned),len(set(assigned)));self.assertEqual(set(assigned),{o['id'] for o in j('scope.json')['operations']})
  old={p['name']:(p['dependsOn'],p['operationIds']) for p in j('assessment.json')['packages']};new={p['name']:(p['dependsOn'],p['operationIds']) for p in x['packages']};self.assertEqual(old,new)
if __name__=='__main__':unittest.main()

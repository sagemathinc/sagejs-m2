#!/usr/bin/env python3
"""Fail-closed tests for clu-000694."""
import hashlib,json,subprocess,sys,unittest
from jsonschema import Draft202012Validator
from pathlib import Path
HERE=Path(__file__).resolve().parent
def load(n): return json.loads((HERE/n).read_text())
def digest(n): return hashlib.sha256((HERE/n).read_bytes()).hexdigest()
class TestFeasibility(unittest.TestCase):
 def test_scope(self):
  subprocess.run([sys.executable,HERE/"generate_scope.py","--check"],check=True); s=load("scope.json"); self.assertEqual(s["counts"],{"operations":15,"occurrences":100}); self.assertTrue(all(s["gates"].values()))
 def test_oracle(self):
  o=load("sage-10.9-oracle.json"); self.assertEqual(o["authority"]["captureSha256"],digest("capture_sage_10_9.py")); self.assertTrue(all(o["independentInvariants"].values())); self.assertEqual(o["cases"]["boundaryTriangle"]["cubicalCells"],728)
 def test_benchmark_and_provider(self):
  b=load("benchmark-sage-10.9.json"); self.assertEqual(b["scriptSha256"],digest("benchmark_sage_10_9.py")); self.assertTrue(all(r["invariantsPassed"] for r in b["rows"])); p=load("provider-measurement.json"); self.assertEqual(p["scriptSha256"],digest("measure_providers.py")); self.assertEqual(p["selectedWorkloadChildren"],[]); self.assertTrue(p["initializationChildren"]); self.assertFalse(p["inProcessProviderCallsMeasured"])
 def test_derived_gap_and_partition(self):
  observed=json.loads(subprocess.run([sys.executable,HERE/"audit_prerequisites.py"],check=True,capture_output=True,text=True).stdout); self.assertEqual(observed,load("prerequisite-audit.json")); self.assertFalse(observed["decision"]["leafImplementationSound"]); a=load("assessment.json"); schema=load("assessment.schema.json"); Draft202012Validator.check_schema(schema); Draft202012Validator(schema).validate(a); ids=[x for p in a["workPackages"] for x in p["operationIds"]]; scope={r["id"] for r in load("scope.json")["operations"]}; self.assertEqual(set(ids),scope); self.assertEqual(len(ids),len(set(ids)),15); self.assertTrue(all(a["gates"].values()))
 def test_independent_review(self):
  r=load("review-receipt.json"); self.assertEqual(r["decision"],"accepted"); self.assertEqual(r["reviewedEvidenceCommit"],"6f949841d4dc4f918ae035c41cdbc198b862c9f2"); self.assertEqual(r["blockingFindings"],[])
if __name__=="__main__": unittest.main()

#!/usr/bin/env python3
import hashlib,json,subprocess,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
def load(n):return json.loads((HERE/n).read_text())
def digest(n):return hashlib.sha256((HERE/n).read_bytes()).hexdigest()
class T(unittest.TestCase):
 def test_scope(self):subprocess.run([sys.executable,HERE/"generate_scope.py","--check"],check=True);s=load("scope.json");self.assertEqual(s["counts"],{"operations":16,"occurrences":108});self.assertTrue(all(s["gates"].values()))
 def test_oracle(self):o=load("sage-10.9-oracle.json");self.assertEqual(o["scriptSha256"],digest("capture_sage_10_9.py"));self.assertEqual(set(o["independentInvariants"]),set(o["cases"]));self.assertTrue(all(o["independentInvariants"].values()))
 def test_measurement(self):m=load("measurement-sage-10.9.json");self.assertEqual(m["scriptSha256"],digest("measure_sage_10_9.py"));self.assertEqual(len(m["rows"]),4);self.assertFalse(m["inProcessProviderCallsMeasured"])
 def test_gap_partition(self):a=json.loads(subprocess.run([sys.executable,HERE/"audit_prerequisites.py"],check=True,capture_output=True,text=True).stdout);self.assertEqual(a,load("prerequisite-audit.json"));self.assertFalse(a["decision"]["leafImplementationSound"]);x=load("assessment.json");ids=[i for p in x["workPackages"] for i in p["operationIds"]];self.assertEqual(set(ids),{r["id"] for r in load("scope.json")["operations"]});self.assertEqual(len(ids),len(set(ids)),16);self.assertTrue(all(x["gates"].values()))
 def test_review(self):r=load("review-receipt.json");self.assertEqual(r["decision"],"accepted");self.assertEqual(r["reviewedEvidenceCommit"],"a09bc039d7d212482af1e1343274b77ef717d91f");self.assertEqual(r["blockingFindings"],[])
if __name__=="__main__":unittest.main()

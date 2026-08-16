"""Regression gates for ``clu-004815`` bounded feasibility."""
from __future__ import annotations
import hashlib, importlib.util, json, unittest
from pathlib import Path
import jsonschema
HERE=Path(__file__).resolve().parent
SPEC=importlib.util.spec_from_file_location("assessment_generator",HERE/"generate_assessment.py"); GEN=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(GEN)
def load(n):return json.loads((HERE/n).read_text())
class TestFeasibility(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.scope=load("scope.json");cls.oracle=load("sage-10.9-oracle.json");cls.bench=load("benchmark-sage-10.9.json");cls.audit=load("prerequisite-audit.json");cls.platform=load("platform-resources.json");cls.assessment=load("assessment.json")
 def test_closed_schemas(self):
  jsonschema.validate(load("assessment-source.json"),load("assessment-source.schema.json"));jsonschema.validate(self.assessment,load("assessment.schema.json"))
 def test_exact_authority(self):
  self.assertEqual((len(self.scope["operations"]),len(self.scope["occurrences"])),(15,15));self.assertTrue(all(self.scope["gates"].values()));self.assertEqual(self.scope["sourceAuthority"]["sourceSha256"],"a6fcfedb58c01342b7094728c6a0514b2716947fc2be3427bd40b6b0b45e3829")
 def test_oracle(self):
  self.assertEqual(self.oracle["runtime"]["sageVersion"],"10.9");self.assertTrue(all(self.oracle["gates"].values()));self.assertTrue(self.oracle["cases"]["spoof"]["incremental"]);self.assertEqual(self.oracle["cases"]["testResults"]["tuple"],[2,5]);self.assertTrue(all(self.oracle["platformBoundary"]["sourceTokens"].values()))
 def test_platform_and_resources(self):
  win=next(x for x in self.platform["observations"] if x["os"].startswith("Windows"));self.assertFalse(win["capabilities"]["hasFork"]);self.assertFalse(win["capabilities"]["hasTcsetpgrp"]);self.assertLess(self.bench["maxRssKiB"],256*1024);self.assertEqual(len(self.bench["samplesNanoseconds"]),9)
 def test_partition_and_dag(self):
  selected={x["id"] for x in self.scope["operations"]};covered=[x for p in self.assessment["workPackages"] for x in p["selectedOperationIds"]];self.assertEqual(set(covered),selected);self.assertEqual(len(covered),len(set(covered)));self.assertTrue(GEN.dag(self.assessment["workPackages"]));cyclic=json.loads(json.dumps(self.assessment["workPackages"]));cyclic[0]["dependsOn"]=[cyclic[-1]["id"]];self.assertFalse(GEN.dag(cyclic))
 def test_prerequisite_and_disposition(self):self.assertTrue(all(self.audit["gates"].values()));self.assertFalse(self.audit["conclusion"]["soundLeafImplementationPossible"]);self.assertEqual(self.assessment["disposition"],"bounded-feasibility");self.assertEqual(self.assessment["reviewState"],"independently-reviewed");self.assertEqual(load("review-receipt.json")["decision"],"approved");self.assertTrue(all(self.assessment["gates"].values()))
 def test_receipts(self):
  for n,r in self.assessment["evidenceReceipts"].items():
   p=HERE/n;self.assertEqual(p.stat().st_size,r["bytes"]);self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),r["sha256"])
if __name__=="__main__":unittest.main()

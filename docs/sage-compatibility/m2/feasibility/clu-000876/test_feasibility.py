#!/usr/bin/env python3
import importlib.util, json, subprocess, unittest
from pathlib import Path
from jsonschema import Draft202012Validator
HERE=Path(__file__).resolve().parent; REPO=HERE.parents[4]
def load(n): return json.loads((HERE/n).read_text())
def generator():
 spec=importlib.util.spec_from_file_location("arrow_assessment",HERE/"generate_assessment.py"); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module
class TestArrowClosure(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.a=load("assessment.json"); cls.s=load("assessment.schema.json"); cls.r=load("../../generated/implementations/clu-000876/receipt.json")
 def test_current_and_schema(self):
  subprocess.run(["python3",str(HERE/"generate_assessment.py"),"--check"],cwd=REPO,check=True); Draft202012Validator.check_schema(self.s); Draft202012Validator(self.s).validate(self.a)
 def test_fail_closed(self):
  self.assertFalse(self.r["compatibilityAccepted"]); self.assertFalse(self.r["gates"]["rendererParityEstablished"]); self.assertEqual(len(self.r["rendererBoundary"]["openGaps"]),3); self.assertTrue(all(x["acceptanceImpact"]=="blocks-final-acceptance" for x in self.r["rendererBoundary"]["openGaps"]))
 def test_scope_packages_and_estimate(self):
  self.assertEqual(self.a["scope"],{"operationCount":15,"occurrenceCount":65}); ids={p["id"] for p in self.a["packages"]}; self.assertTrue(all(set(p["dependsOn"])<=ids for p in self.a["packages"])); self.assertEqual(self.a["estimate"],{"criticalPathPersonDays":{"maximum":19,"minimum":11},"totalPersonDays":{"maximum":23,"minimum":13}})
 def test_mutations_fail_closed(self):
  import copy
  g=generator(); source=load("assessment.source.json"); mutations=[]
  row=copy.deepcopy(source); row["scope"]["operationCount"]=14; mutations.append(row)
  row=copy.deepcopy(source); row["packages"][0]["dependsOn"]=[row["packages"][0]["id"]]; mutations.append(row)
  row=copy.deepcopy(source); row["packages"][0]["personDays"]["minimum"]=99; mutations.append(row)
  row=copy.deepcopy(source); row["estimate"]["totalPersonDays"]["maximum"]+=1; mutations.append(row)
  row=copy.deepcopy(source); row["closurePlatforms"].pop(); mutations.append(row)
  for row in mutations:
   with self.assertRaises(ValueError): g.validate_source(row,self.r)
 def test_review_gate(self): self.assertTrue(self.a["gates"]["independentReviewAccepted"])
if __name__=="__main__": unittest.main()

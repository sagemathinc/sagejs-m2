#!/usr/bin/env python3
import hashlib, json, subprocess, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
def load(name): return json.loads((HERE / name).read_text())

class Feasibility(unittest.TestCase):
    def test_scope_regenerates(self):
        subprocess.run([sys.executable, HERE / "generate_scope.py", "--check"], check=True)
        scope = load("scope.json"); self.assertEqual(scope["counts"], {"operations": 19, "occurrences": 187}); self.assertTrue(all(scope["gates"].values()))
    def test_oracle_is_hash_bound_and_honestly_bounded(self):
        oracle = load("sage-10.9-oracle.json"); script = HERE / "capture_sage_10_9.py"
        self.assertEqual(oracle["scriptSha256"], hashlib.sha256(script.read_bytes()).hexdigest())
        self.assertEqual(set(oracle["cases"]), set(oracle["independentInvariants"])); self.assertTrue(all(oracle["independentInvariants"].values()))
        self.assertEqual(oracle["coverage"]["kind"], "representative-not-complete")
        self.assertEqual(len(oracle["runtimeAuthority"]["installedModules"]), 14); self.assertFalse(oracle["runtimeAuthority"]["allInstalledBytesMatchFrozenSource"])
    def test_measurement_is_hash_bound(self):
        measured = load("measurement-sage-10.9.json"); script = HERE / "measure_sage_10_9.py"
        self.assertEqual(measured["scriptSha256"], hashlib.sha256(script.read_bytes()).hexdigest()); self.assertEqual(measured["selectedWorkloadChildren"], [])
        self.assertEqual(len(measured["rows"]), 5); self.assertIn("peakRssKiB", measured["hostReceipt"])
        for row in measured["rows"]: self.assertEqual(len(row["warmSamplesMs"]), 6)
    def test_audit_and_partition(self):
        current = json.loads(subprocess.check_output([sys.executable, HERE / "audit_prerequisites.py"])); self.assertEqual(current, load("prerequisite-audit.json")); self.assertFalse(current["decision"]["leafImplementationSound"])
        self.assertEqual(len(current["selectedModulePresence"]), 14)
        scope_ids = {x["id"] for x in load("scope.json")["operations"]}; groups = [x for p in load("assessment.json")["workPackages"] for x in p["operationIds"]]
        self.assertEqual(len(groups), len(set(groups))); self.assertEqual(set(groups), scope_ids)
        for package in load("assessment.json")["workPackages"]:
            for key in ("deliverables", "dependencies", "providerPolicy", "exitCriteria", "resourceEnvelope", "platformPlan"): self.assertTrue(package[key])

if __name__ == "__main__": unittest.main()

#!/usr/bin/env python3
"""Fail-closed checks for the ``clu-002494`` evidence package."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError


HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[4]


def load(name: str):
    return json.loads((HERE / name).read_text())


def oracle_digest(oracle) -> str:
    return hashlib.sha256(
        json.dumps(
            [[row["resultSha256"] for row in run["cases"]] for run in oracle["runs"]],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def load_generator():
    spec = importlib.util.spec_from_file_location(
        "clu_002494_generate_assessment", HERE / "generate_assessment.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class PermutationGroupMapsActionsFeasibilityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = load("scope.json")
        cls.authority = load("source-authority.json")
        cls.prerequisites = load("prerequisite-audit.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.providers = load("provider-measurement.json")
        cls.sagejs = load("sagejs-baseline.json")
        cls.review = load("review-receipt.json")
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")

    def test_generators_are_current(self) -> None:
        for script in ("generate_scope.py", "audit_prerequisites.py", "generate_assessment.py"):
            subprocess.run(["python3", str(HERE / script), "--check"], cwd=REPOSITORY, check=True)

    def test_exact_frozen_scope(self) -> None:
        self.assertEqual(len(self.scope["operationBindings"]), 15)
        self.assertEqual(sum(len(row["occurrences"]) for row in self.scope["operationBindings"]), 78)
        self.assertEqual(len({item["id"] for row in self.scope["operationBindings"] for item in row["occurrences"]}), 78)
        self.assertEqual(self.scope["clueSummary"]["total"], 107)
        self.assertEqual(self.scope["clueSummary"]["byProvider"], {"gap": 107})
        self.assertEqual(len({row["clueId"] for row in self.scope["staticHistoricalClues"]}), 107)
        self.assertTrue(all(self.scope["gates"].values()))

    def test_pilot_is_exact_but_partial(self) -> None:
        finding = self.scope["workflowScopeFinding"]
        self.assertTrue(finding["selectedSurfaceExercised"])
        self.assertEqual(finding["selectedOperationCount"], 1)
        self.assertEqual(finding["totalOperationCount"], 15)
        self.assertEqual(self.scope["pilotTrace"]["status"], "passed")

    def test_pinned_source_authority(self) -> None:
        self.assertEqual(self.authority["target"]["commit"], "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50")
        self.assertEqual(len(self.authority["files"]), 6)
        self.assertEqual(len(self.authority["definitions"]), 15)
        self.assertEqual(len(self.authority["directProviderDefinitions"]), 4)
        self.assertEqual(
            {row["operationId"] for row in self.authority["definitions"]},
            {row["operation"]["id"] for row in self.scope["operationBindings"]},
        )
        self.assertTrue(all(self.authority["gates"].values()))

    def test_oracle_direct_stable_and_substantive(self) -> None:
        expected = {row["operation"]["id"] for row in self.scope["operationBindings"]}
        self.assertEqual(len(self.oracle["runs"]), 3)
        for run in self.oracle["runs"]:
            self.assertEqual({row["operationId"] for row in run["cases"]}, expected)
            self.assertTrue(all(row["directInvocation"] for row in run["cases"]))
        self.assertTrue(all(self.oracle["stableResults"].values()))
        by_name = {row["doctestName"]: row["result"] for row in self.oracle["runs"][0]["cases"]}
        self.assertEqual(by_name["sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.?"]["stdout"], "12\n")
        self.assertEqual(by_name["sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.test_intersect_parabolic_with_alternating"]["stdout"], "144\n")
        self.assertEqual(by_name["sage.groups.perm_gps.partn_ref.automorphism_group_canonical_label.coset_rep"], [5, 0, 1, 2, 3, 4])
        self.assertEqual(by_name["sage.groups.perm_gps.partn_ref.refinement_binary.LinearBinaryCodeStruct.automorphism_group"]["order"], 24)
        self.assertEqual(by_name["sage.groups.perm_gps.partn_ref.refinement_binary.NonlinearBinaryCodeStruct.automorphism_group"]["order"], 48)
        self.assertEqual(by_name["sage.groups.perm_gps.partn_ref.refinement_matrices.MatrixStruct.automorphism_group"]["order"], 2)
        self.assertEqual(by_name["sage.groups.perm_gps.permgroup.PermutationGroup_generic.group_id"], [12, 4])
        self.assertEqual(by_name["sage.groups.perm_gps.permgroup.PermutationGroup_generic.group_primitive_id"], {"degree": 5, "id": 2})
        self.assertEqual(by_name["sage.groups.perm_gps.permgroup.PermutationGroup_generic.isomorphism_type_info_simple_group"]["shortname"], "C5")
        self.assertTrue(by_name["sage.groups.perm_gps.permgroup.PermutationGroup_subgroup.ambient_group"]["identityPreserved"])
        self.assertTrue(all(by_name["sage.groups.perm_gps.permgroup_element.PermutationGroupElement._set_permutation_group_element"]["equalities"]))
        self.assertEqual(by_name["sage.groups.perm_gps.permgroup_named.SymmetricGroup._from_cactus_group_element"], "(2,3)")
        self.assertEqual(by_name["sage.groups.perm_gps.permgroup_named.PrimitiveGroup.group_primitive_id"]["id"], 2)
        self.assertEqual(by_name["sage.groups.perm_gps.permgroup_named.SmallPermutationGroup.gap_small_group"]["gapOrder"], 168)

    def test_provider_trace_is_qualified(self) -> None:
        self.assertEqual(self.providers["traceToken"], "perm-002494")
        self.assertLessEqual(len(self.providers["traceToken"].encode("ascii")), 15)
        self.assertIn(self.providers["traceToken"], self.providers["observedTraceTokens"])
        self.assertEqual(self.providers["selectedProviderCalls"], {"gap": 6523})
        self.assertEqual(self.providers["initializationProviderCalls"], {"pari": 11, "singular": 4})
        self.assertEqual(self.providers["oracleResultDigest"], oracle_digest(self.oracle))

    def test_sagejs_gap_and_prerequisites(self) -> None:
        self.assertEqual(self.prerequisites["summary"], {"partial": 1, "missing": 9, "completeSelectedSurfaceImplementableInClaim": False})
        self.assertTrue(all(self.prerequisites["gates"].values()))
        self.assertEqual(len(self.sagejs["runs"]), 5)
        self.assertEqual(len({row["resultSha256"] for row in self.sagejs["runs"]}), 1)
        result = self.sagejs["runs"][0]["result"]
        self.assertEqual(sum(row["status"] == "missing" for row in result["moduleImports"].values()), 6)
        self.assertEqual(sum(row["status"] == "missing" for row in result["selectedOwners"].values()), 15)
        self.assertEqual(result["globalConstructors"]["PermutationGroup"]["status"], "present")

    def test_packages_partition_and_close_dag(self) -> None:
        packages = self.assessment["packages"]
        assigned = [item for row in packages for item in row["operationIds"]]
        expected = {row["operation"]["id"] for row in self.scope["operationBindings"]}
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertEqual(set(assigned), expected)
        ids = {row["id"] for row in packages}
        for row in packages:
            self.assertLessEqual(set(row["dependsOn"]), ids)
            self.assertEqual(row["platformPolicy"]["nativeWindowsX64"], "required")
            self.assertEqual(row["externalRuntimeDependencies"], [])
            self.assertEqual(row["externalProviderFallbacks"], [])
            self.assertEqual(row["externalDistributionDependencies"], [])

    def test_resources_estimates_and_receipts(self) -> None:
        self.assertEqual(self.assessment["estimate"], {"totalPersonDays": {"minimum": 130, "maximum": 229}, "criticalPathPersonDays": {"minimum": 78, "maximum": 138}})
        self.assertEqual(self.assessment["resourcePlan"]["caseTimeoutSeconds"], 120)
        self.assertEqual(self.assessment["resourcePlan"]["memoryLimitMiB"], 2048)
        for row in self.assessment["evidenceReceipts"].values():
            data = (HERE / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"])

    def test_closed_schema_rejects_drift(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        mutated = json.loads(json.dumps(self.assessment))
        mutated["estimate"]["totalPersonDays"]["maximum"] += 1
        with self.assertRaises(ValidationError):
            Draft202012Validator(self.schema).validate(mutated)

    def test_review_and_all_other_gates(self) -> None:
        generator = load_generator()
        self.assertEqual(
            self.assessment["gates"]["independentReviewAccepted"],
            generator.review_is_current(self.review),
        )
        self.assertTrue(all(value for key, value in self.assessment["gates"].items() if key != "independentReviewAccepted"))

    def test_forged_reviews_fail_closed(self) -> None:
        generator = load_generator()
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD^{commit}"], cwd=REPOSITORY, text=True
        ).strip()
        hashes = {}
        for path in generator.REVIEWED_FILES:
            data = subprocess.check_output(
                ["git", "show", f"{commit}:{path}"], cwd=REPOSITORY
            )
            hashes[path] = hashlib.sha256(data).hexdigest()
        valid = {
            "schemaVersion": 1,
            "artifactKind": "sagejs-m2-independent-review-receipt",
            "clusterId": "clu-002494",
            "disposition": "bounded-feasibility",
            "currentDecision": "accepted",
            "reviewer": generator.EXPECTED_REVIEWER,
            "reviewerRole": generator.EXPECTED_REVIEWER_ROLE,
            "reviewedCommit": commit,
            "verdict": "APPROVE",
            "reviewedFileSha256": hashes,
            "findings": [],
            "acceptedLimitations": list(generator.EXPECTED_LIMITATIONS),
        }
        self.assertTrue(generator.review_is_current(valid))

        def rejects(mutator) -> None:
            mutated = json.loads(json.dumps(valid))
            mutator(mutated)
            self.assertFalse(generator.review_is_current(mutated))

        rejects(lambda row: row.__setitem__("reviewer", "self"))
        rejects(lambda row: row.__setitem__("reviewerRole", "implementation-owner"))
        rejects(lambda row: row.__setitem__("verdict", "APPROVE-ish"))
        rejects(lambda row: row.__setitem__("reviewedCommit", "0" * 40))
        rejects(lambda row: row.__setitem__("reviewedCommit", commit[:12]))
        rejects(lambda row: row["acceptedLimitations"].pop())
        rejects(lambda row: row["acceptedLimitations"].reverse())
        rejects(lambda row: row.__setitem__("findings", [{"status": "open"}]))
        rejects(lambda row: row["reviewedFileSha256"].pop(next(iter(row["reviewedFileSha256"]))))
        rejects(lambda row: row["reviewedFileSha256"].__setitem__(next(iter(row["reviewedFileSha256"])), "0" * 64))


if __name__ == "__main__":
    unittest.main()

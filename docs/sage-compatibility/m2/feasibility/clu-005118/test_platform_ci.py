#!/usr/bin/env python3
"""Adversarial mutation tests for the PQ-tree platform CI receipt."""

from __future__ import annotations

import copy
import json
import unittest

import check_platform_ci as checker


class PqTreePlatformCiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.receipt = json.loads(checker.RECEIPT.read_text(encoding="utf-8"))

    def rejects(self, mutate) -> None:
        value = copy.deepcopy(self.receipt)
        mutate(value)
        with self.assertRaises(Exception):
            checker.validate(value)

    def test_current_receipt(self) -> None:
        checker.validate(self.receipt)

    def test_schema_is_recursively_closed(self) -> None:
        schema = json.loads(checker.SCHEMA.read_text(encoding="utf-8"))

        def visit(node) -> None:
            if not isinstance(node, dict):
                return
            if node.get("type") == "object":
                self.assertIs(node.get("additionalProperties"), False)
                self.assertEqual(set(node["required"]), set(node["properties"]))
            if node.get("type") == "array":
                self.assertIn("minItems", node)
                self.assertIn("maxItems", node)
                self.assertIn("items", node)
            for child in node.values():
                if isinstance(child, dict):
                    visit(child)
                elif isinstance(child, list):
                    for item in child:
                        visit(item)

        visit(schema)

    def test_run_identity_and_timestamps_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["run"].__setitem__("id", 31962587443))
        self.rejects(lambda x: x["run"].__setitem__("number", 2))
        self.rejects(lambda x: x["run"].__setitem__("event", "workflow_dispatch"))
        self.rejects(lambda x: x["run"].__setitem__("headBranch", "main"))
        self.rejects(lambda x: x["run"].__setitem__("headSha", "0" * 40))
        self.rejects(lambda x: x["run"].__setitem__("name", "forged"))
        self.rejects(lambda x: x["run"].__setitem__("status", "in_progress"))
        self.rejects(lambda x: x["run"].__setitem__("conclusion", "failure"))
        self.rejects(lambda x: x["run"].__setitem__("url", "https://example.com"))
        self.rejects(lambda x: x["run"].__setitem__("createdAt", "not-a-date"))
        self.rejects(
            lambda x: x["run"].__setitem__("createdAt", "2026-08-16T18:25:54Z")
        )
        self.rejects(
            lambda x: x["run"].__setitem__("startedAt", "2026-08-16T18:25:54Z")
        )
        self.rejects(
            lambda x: x["run"].__setitem__("updatedAt", "2026-08-16T18:32:06Z")
        )

    def test_semantic_review_and_integration_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["semanticReview"].__setitem__("decision", "BLOCK"))
        self.rejects(
            lambda x: x["semanticReview"].__setitem__("reviewer", "/root/forged")
        )
        self.rejects(
            lambda x: x["semanticReview"].__setitem__("reviewedTip", "0" * 40)
        )
        self.rejects(
            lambda x: x["semanticReview"].__setitem__("verdict", "APPROVE")
        )
        self.rejects(
            lambda x: x["integration"].__setitem__(
                "integratedSemanticCommit", "0" * 40
            )
        )
        self.rejects(
            lambda x: x["integration"].__setitem__(
                "integratedEvidenceCommit", "0" * 40
            )
        )
        self.rejects(
            lambda x: x["integration"].__setitem__("integrationBaseCommit", "0" * 40)
        )

    def test_platform_job_identity_is_fail_closed(self) -> None:
        self.rejects(lambda x: x["jobs"].pop())
        self.rejects(lambda x: x["jobs"].__setitem__(3, x["jobs"][0]))
        self.rejects(lambda x: x["jobs"][0].__setitem__("platform", "linux-x64"))
        self.rejects(
            lambda x: x["jobs"][0].__setitem__("runnerLabel", "macos-14")
        )
        self.rejects(lambda x: x["jobs"][0].__setitem__("labels", ["self-hosted"]))
        self.rejects(lambda x: x["jobs"][0].__setitem__("id", 95207626364))
        self.rejects(lambda x: x["jobs"][0].__setitem__("name", "forged"))
        self.rejects(lambda x: x["jobs"][0].__setitem__("status", "pending"))
        self.rejects(lambda x: x["jobs"][0].__setitem__("conclusion", "failure"))
        self.rejects(lambda x: x["jobs"][0].__setitem__("url", x["jobs"][1]["url"]))
        self.rejects(
            lambda x: x["jobs"][0].__setitem__(
                "startedAt", "2026-08-16T18:25:59Z"
            )
        )
        self.rejects(
            lambda x: x["jobs"][0].__setitem__(
                "completedAt", "2026-08-16T18:30:19Z"
            )
        )

    def test_required_steps_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["requiredSteps"].pop())
        self.rejects(lambda x: x["requiredSteps"][0].__setitem__("number", 9))
        self.rejects(
            lambda x: x["requiredSteps"][0].__setitem__("name", "Build old source")
        )
        self.rejects(lambda x: x["jobs"][0]["requiredSteps"].pop())
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__("number", 9)
        )
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "name", "forged"
            )
        )
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "status", "in_progress"
            )
        )
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "conclusion", "failure"
            )
        )
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "startedAt", "2026-08-16T18:26:34Z"
            )
        )
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "completedAt", "2026-08-16T18:29:47Z"
            )
        )

    def test_tested_file_receipts_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["testedFileReceipts"].pop())
        self.rejects(
            lambda x: x["testedFileReceipts"].__setitem__(
                13, x["testedFileReceipts"][0]
            )
        )
        self.rejects(
            lambda x: x["testedFileReceipts"][0].__setitem__(
                "path", "src/lib/sage/graphs/pq_trees.py"
            )
        )
        self.rejects(
            lambda x: x["testedFileReceipts"][0].__setitem__("bytes", 2300)
        )
        self.rejects(
            lambda x: x["testedFileReceipts"][0].__setitem__("sha256", "0" * 64)
        )
        self.rejects(
            lambda x: x["testedFileReceipts"][0].__setitem__("gitBlob", "0" * 40)
        )
        self.rejects(lambda x: x.__setitem__("workflowPath", ".github/forged.yml"))
        self.rejects(lambda x: x.__setitem__("clusterId", "clu-000000"))
        self.rejects(lambda x: x.__setitem__("provider", "local"))
        self.rejects(lambda x: x.__setitem__("repository", "fork/sagejs"))
        self.rejects(lambda x: x.__setitem__("unexpected", True))


if __name__ == "__main__":
    unittest.main()

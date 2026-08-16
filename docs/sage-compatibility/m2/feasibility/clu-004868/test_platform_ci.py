#!/usr/bin/env python3
"""Adversarial mutation tests for the Puiseux platform CI receipt."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

import jsonschema

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_platform_ci as checker


class PuiseuxPlatformCiTests(unittest.TestCase):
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

    def test_schema_is_recursively_closed_and_format_checked(self) -> None:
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
        broken = copy.deepcopy(schema)
        timestamp = broken["properties"]["run"]["properties"]["createdAt"]
        timestamp.pop("const")
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.Draft202012Validator(
                broken, format_checker=jsonschema.FormatChecker()
            ).validate({**self.receipt, "run": {**self.receipt["run"], "createdAt": "bad"}})

    def test_run_identity_and_timestamps_are_fail_closed(self) -> None:
        for key, value in {
            "id": 31968592434,
            "number": 3,
            "event": "workflow_dispatch",
            "headBranch": "main",
            "headSha": "0" * 40,
            "name": "forged",
            "status": "in_progress",
            "conclusion": "failure",
            "url": "https://example.com",
            "createdAt": "2026-08-16T19:46:48Z",
            "startedAt": "2026-08-16T19:46:48Z",
            "updatedAt": "2026-08-16T19:55:51Z",
        }.items():
            self.rejects(lambda x, k=key, v=value: x["run"].__setitem__(k, v))

    def test_review_integration_and_acceptance_gate_are_fail_closed(self) -> None:
        for key in self.receipt["semanticReview"]:
            self.rejects(
                lambda x, k=key: x["semanticReview"].__setitem__(k, "forged")
            )
        for key in self.receipt["integration"]:
            self.rejects(
                lambda x, k=key: x["integration"].__setitem__(k, "0" * 40)
            )
        self.rejects(
            lambda x: x["platformAcceptance"].__setitem__(
                "decision", "pending-independent-review"
            )
        )
        self.rejects(
            lambda x: x["platformAcceptance"].__setitem__("reviewer", "self")
        )
        self.rejects(
            lambda x: x["platformAcceptance"].__setitem__(
                "reviewedCandidate", "0" * 40
            )
        )
        self.rejects(
            lambda x: x["platformAcceptance"].__setitem__("verdict", "APPROVE")
        )

    def test_platform_job_identity_is_fail_closed(self) -> None:
        self.rejects(lambda x: x["jobs"].pop())
        self.rejects(lambda x: x["jobs"].__setitem__(3, x["jobs"][0]))
        mutations = {
            "platform": "linux-x64",
            "runnerLabel": "macos-14",
            "labels": ["self-hosted"],
            "id": 95217418383,
            "name": "forged",
            "status": "pending",
            "conclusion": "failure",
            "url": "https://example.com",
            "startedAt": "2026-08-16T19:46:52Z",
            "completedAt": "2026-08-16T19:52:09Z",
        }
        for key, value in mutations.items():
            self.rejects(lambda x, k=key, v=value: x["jobs"][0].__setitem__(k, v))

    def test_required_step_metadata_is_fail_closed(self) -> None:
        self.rejects(lambda x: x["requiredSteps"].pop())
        self.rejects(lambda x: x["requiredSteps"][0].__setitem__("number", 12))
        self.rejects(lambda x: x["requiredSteps"][0].__setitem__("name", "forged"))
        self.rejects(lambda x: x["jobs"][0]["requiredSteps"].pop())
        for key, value in {
            "number": 12,
            "name": "forged",
            "status": "in_progress",
            "conclusion": "failure",
            "startedAt": "2026-08-16T19:47:57Z",
            "completedAt": "2026-08-16T19:51:30Z",
        }.items():
            self.rejects(
                lambda x, k=key, v=value: x["jobs"][0]["requiredSteps"][
                    0
                ].__setitem__(k, v)
            )

    def test_tested_file_receipts_and_root_identity_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["testedFileReceipts"].pop())
        self.rejects(
            lambda x: x["testedFileReceipts"].__setitem__(
                len(x["testedFileReceipts"]) - 1, x["testedFileReceipts"][0]
            )
        )
        for key, value in {
            "path": "src/lib/sage/rings/puiseux_series_ring.py",
            "bytes": 0,
            "sha256": "0" * 64,
            "gitBlob": "0" * 40,
        }.items():
            self.rejects(
                lambda x, k=key, v=value: x["testedFileReceipts"][0].__setitem__(
                    k, v
                )
            )
        for key, value in {
            "artifactKind": "forged",
            "clusterId": "clu-000000",
            "provider": "local",
            "repository": "fork/sagejs",
            "workflowPath": ".github/forged.yml",
        }.items():
            self.rejects(lambda x, k=key, v=value: x.__setitem__(k, v))
        self.rejects(lambda x: x.__setitem__("unexpected", True))


if __name__ == "__main__":
    unittest.main()

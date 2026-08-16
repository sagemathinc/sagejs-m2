#!/usr/bin/env python3
"""Adversarial tests for the Conway platform CI receipt."""

from __future__ import annotations

import copy
import json
import unittest

import check_platform_ci as checker


class ConwayPlatformCiTests(unittest.TestCase):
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

    def test_platform_identity_is_fail_closed(self) -> None:
        self.rejects(lambda x: x["jobs"].pop())
        self.rejects(lambda x: x["jobs"].__setitem__(3, x["jobs"][0]))
        self.rejects(lambda x: x["jobs"][0].__setitem__("runner", "macos-14"))
        self.rejects(lambda x: x["jobs"][0].__setitem__("id", 95202738118))
        self.rejects(lambda x: x["jobs"][0].__setitem__("name", "forged"))
        self.rejects(
            lambda x: x["jobs"][0].__setitem__("startedAt", "2026-08-16T17:46:12Z")
        )
        self.rejects(
            lambda x: x["jobs"][0].__setitem__("completedAt", "2026-08-16T17:50:36Z")
        )
        self.rejects(lambda x: x["jobs"][0].__setitem__("status", "pending"))
        self.rejects(lambda x: x["jobs"][0].__setitem__("url", x["jobs"][1]["url"]))

    def test_steps_and_files_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["requiredSteps"].pop())
        self.rejects(lambda x: x["requiredSteps"][0].__setitem__("number", 9))
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "conclusion", "failure"
            )
        )
        self.rejects(
            lambda x: x["jobs"][0]["requiredSteps"][0].__setitem__(
                "startedAt", "2026-08-16T17:46:44Z"
            )
        )
        self.rejects(lambda x: x["runHeadReceipts"].pop())
        self.rejects(
            lambda x: x["runHeadReceipts"][0].__setitem__(
                "path", "src/lib/sage/databases/conway.py"
            )
        )
        self.rejects(lambda x: x["runHeadReceipts"][0].__setitem__("sha256", "0" * 64))

    def test_run_and_timestamps_are_fail_closed(self) -> None:
        self.rejects(lambda x: x["run"].__setitem__("headSha", "0" * 40))
        self.rejects(lambda x: x["run"].__setitem__("conclusion", "failure"))
        self.rejects(lambda x: x["run"].__setitem__("createdAt", "not-a-date"))
        self.rejects(
            lambda x: x["run"].__setitem__("createdAt", "2026-08-16T17:46:08Z")
        )
        self.rejects(
            lambda x: x["run"].__setitem__("startedAt", "2026-08-16T17:46:08Z")
        )
        self.rejects(
            lambda x: x["run"].__setitem__("updatedAt", "2026-08-16T17:52:59Z")
        )


if __name__ == "__main__":
    unittest.main()

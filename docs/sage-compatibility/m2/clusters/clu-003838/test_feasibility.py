#!/usr/bin/env python3
"""Deterministic gates for the clu-003838 feasibility assessment."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]


def load(name: str) -> Any:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


class FeasibilityAssessmentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.assessment = load("assessment.json")
        cls.schema = load("assessment.schema.json")
        cls.oracle = load("sage-10.9-oracle.json")
        cls.review = load("review-receipt.json")

    def test_generated_assessment_and_schema_are_current(self) -> None:
        subprocess.run(
            [sys.executable, str(HERE / "generate_assessment.py"), "--check"],
            cwd=REPO,
            check=True,
        )
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.assessment)
        self.assertEqual(set(self.schema["required"]), set(self.assessment))

    def test_disposition_is_candidate_pending_review(self) -> None:
        self.assertEqual(
            self.assessment["artifactKind"],
            "sagejs-m2-bounded-feasibility-assessment",
        )
        self.assertEqual(self.assessment["dispositionCandidate"], "bounded-feasibility")
        self.assertEqual(
            self.assessment["reviewState"],
            "lane-remediated-awaiting-independent-re-review",
        )
        self.assertEqual(
            self.review["currentDecision"], "pending-independent-re-review"
        )
        self.assertFalse(self.assessment["gates"]["reviewedDispositionCandidate"])
        self.assertTrue(
            all(
                value
                for name, value in self.assessment["gates"].items()
                if name != "reviewedDispositionCandidate"
            )
        )

    def test_generator_derives_review_gate_and_closed_dag(self) -> None:
        generator_path = HERE / "generate_assessment.py"
        spec = importlib.util.spec_from_file_location("clu_003838", generator_path)
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        forecast = module.package_forecast(self.assessment["workPackages"])
        self.assertEqual(forecast, self.assessment["effort"]["implementationForecast"])
        self.assertEqual(forecast["packageCount"], 5)
        self.assertTrue(forecast["dependencyIdsClosed"])
        self.assertTrue(forecast["acyclic"])

    def test_keyboard_interrupt_restores_warning_filters(self) -> None:
        cases = self.oracle["cases"]
        self.assertEqual(
            cases["baseExceptionPropagates"],
            {"message": "stop", "status": "raised", "type": "KeyboardInterrupt"},
        )
        restoration = cases["warningFiltersAfterBaseException"]
        self.assertTrue(restoration["restored"])
        self.assertEqual(restoration["beforeLength"], restoration["afterLength"])
        self.assertEqual(restoration["sentinelAction"], "error")

    def test_provider_and_source_receipts_are_qualified(self) -> None:
        providers = self.assessment["measurementReceipt"]["providers"]
        self.assertEqual(
            providers["selectedWorkflowCalls"],
            {"gap": 0, "pari": 0, "singular": 0},
        )
        self.assertEqual(
            providers["initializationOnlyCalls"],
            {"gap": 0, "pari": 11, "singular": 4},
        )
        self.assertEqual(providers["uncoveredProviders"], ["maxima"])
        self.assertTrue(self.assessment["sourceModeReceipt"]["byteIdentical"])
        receipts = self.assessment["implementationReceipts"]
        self.assertEqual(receipts["benchmark"]["status"], "not-run-no-implementation")
        self.assertEqual(receipts["fallback"]["status"], "not-run-no-implementation")
        self.assertEqual(
            set(receipts["platforms"]),
            {"linux-x64", "linux-arm64", "windows-x64", "macos-arm64"},
        )

    def test_every_static_clue_has_an_allowed_explicit_disposition(self) -> None:
        allowed = {
            "observed",
            "unobserved",
            "unreachable",
            "data-only",
            "optional",
            "unresolved",
        }
        expected = set(self.assessment["scopeReceipt"]["historicalProviderClueIds"])
        rows = self.assessment["staticClueResolutions"]
        self.assertEqual(len(rows), 17)
        self.assertEqual({row["clueId"] for row in rows}, expected)
        self.assertTrue(all(row["disposition"] in allowed for row in rows))
        self.assertTrue(all(row["disposition"] == "unreachable" for row in rows))
        for row in rows:
            self.assertEqual(row["path"], "src/sage/structure/sage_object.pyx")
            self.assertGreater(row["line"], 633)
            self.assertIn(
                row["kind"], {"import", "module-reference", "call", "attribute-access"}
            )
            self.assertTrue(row["owner"].startswith("SageObject."))
            self.assertIn("does not call its body", row["reason"])
            self.assertTrue(row["traceQualifier"])


if __name__ == "__main__":
    unittest.main()

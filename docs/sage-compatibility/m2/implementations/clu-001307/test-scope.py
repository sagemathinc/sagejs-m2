#!/usr/bin/env python3
"""Integrity checks for the exact ``clu-001307`` authority scope."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
GENERATOR = HERE / "generate-scope.py"
SCHEMA = HERE / "scope.schema.json"
SCOPE = HERE / "scope.json"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_generator() -> Any:
    spec = importlib.util.spec_from_file_location("plot_misc_scope", GENERATOR)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load scope generator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scope = json.loads(SCOPE.read_text(encoding="utf-8"))
        cls.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def test_schema_and_deterministic_regeneration(self) -> None:
        Draft202012Validator.check_schema(self.schema)
        Draft202012Validator(self.schema).validate(self.scope)
        self.assertEqual(load_generator().build_scope(), self.scope)
        subprocess.run(
            ["python3", str(GENERATOR), "--check"],
            cwd=ROOT,
            check=True,
        )

    def test_exact_operation_and_occurrence_frame(self) -> None:
        expected_operations = {
            "op-41c1352dbe32965335d7f0c9",
            "op-5f85feabb78c823f63816ed2",
            "op-c10459efe90df3aaecaf5f50",
            "op-de9dbbf6791c4b253017f93f",
        }
        expected_occurrences = {
            "occ-symbol-f5ba3f98719f7100c6a26c2a",
            "occ-symbol-8d7d626076f8608c82f8979c",
            "occ-symbol-e92a578eeb0b288a9c965bcb",
            "occ-symbol-c8349394c8e8125b2e681d1a",
        }
        self.assertEqual(set(self.scope["operationIds"]), expected_operations)
        self.assertEqual(set(self.scope["occurrenceIds"]), expected_occurrences)
        self.assertEqual(
            {row["operationId"] for row in self.scope["operations"]},
            expected_operations,
        )
        self.assertEqual(
            {
                occurrence
                for row in self.scope["operations"]
                for occurrence in row["occurrenceIds"]
            },
            expected_occurrences,
        )

    def test_all_authority_receipts_match(self) -> None:
        inputs = self.scope["authorityInputs"]
        plain = [
            inputs[name]
            for name in [
                "pilotSelection",
                "clusterManifest",
                "workflowFrame",
                "traceFrame",
                "assessmentFrame",
            ]
        ]
        for receipt in plain:
            with self.subTest(path=receipt["path"]):
                data = (ROOT / receipt["path"]).read_bytes()
                self.assertEqual(len(data), receipt["bytes"])
                self.assertEqual(sha256(data), receipt["sha256"])
        for receipt in inputs["canonicalOperationShards"]:
            with self.subTest(path=receipt["path"]):
                compressed = (ROOT / receipt["path"]).read_bytes()
                decoded = gzip.decompress(compressed)
                self.assertEqual(len(compressed), receipt["bytes"])
                self.assertEqual(sha256(compressed), receipt["sha256"])
                self.assertEqual(len(decoded), receipt["uncompressedBytes"])
                self.assertEqual(
                    sha256(decoded),
                    receipt["uncompressedSha256"],
                )
                self.assertEqual(len(decoded.splitlines()), receipt["rows"])


if __name__ == "__main__":
    unittest.main()

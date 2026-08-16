#!/usr/bin/env python3
"""Validate the explicit M2 final-disposition ledger."""

from __future__ import annotations

import hashlib
import json
import subprocess
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


class FinalDispositionTests(unittest.TestCase):
    def test_schema_and_unique_clusters(self) -> None:
        value = json.loads((HERE / "final-dispositions.json").read_text())
        schema = json.loads((HERE / "final-dispositions.schema.json").read_text())
        Draft202012Validator(schema).validate(value)
        ids = [record["clusterId"] for record in value["records"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_basis_receipts_are_exact(self) -> None:
        value = json.loads((HERE / "final-dispositions.json").read_text())
        for record in value["records"]:
            for item in record["basis"]:
                path = REPO / item["path"]
                data = path.read_bytes()
                self.assertEqual(len(data), item["bytes"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), item["sha256"])
                blob = subprocess.check_output(
                    ["git", "hash-object", "--", item["path"]],
                    cwd=REPO,
                    text=True,
                ).strip()
                self.assertEqual(blob, item["gitBlob"])

    def test_generator_is_current(self) -> None:
        subprocess.run(
            ["python3", str(HERE / "generate-final-dispositions.py"), "--check"],
            cwd=REPO,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()

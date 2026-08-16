#!/usr/bin/env python3
"""Regression tests for the checked-in M2 dynamic trace receipt."""

from __future__ import annotations

import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = Path(__file__).with_name("validate-pilot-traces.py")
SPEC = importlib.util.spec_from_file_location("m2_trace_validator", MODULE_PATH)
assert SPEC and SPEC.loader
validator = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validator)
TRACE_DIRECTORY = Path(__file__).with_name("generated") / "traces"


class PilotTraceArtifactTests(unittest.TestCase):
    def test_checked_in_trace_is_exact(self):
        manifest = validator.validate(ROOT, TRACE_DIRECTORY)
        self.assertEqual(manifest["counts"]["workflows"], 50)
        self.assertEqual(manifest["counts"]["workflowStatus"]["passed"], 46)
        self.assertEqual(manifest["counts"]["workflowStatus"]["hard-timeout"], 4)
        self.assertEqual(
            set(manifest["counts"]["nativeFunctionCallsByProvider"]),
            {"gap", "pari", "singular"},
        )

    def test_compressed_artifact_tamper_is_rejected(self):
        with tempfile.TemporaryDirectory() as raw:
            copied = Path(raw) / "traces"
            shutil.copytree(TRACE_DIRECTORY, copied)
            artifact = copied / "native-provider-calls.jsonl.gz"
            data = bytearray(artifact.read_bytes())
            data[-1] ^= 1
            artifact.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "compressed digest mismatch"):
                validator.validate(ROOT, copied)


if __name__ == "__main__":
    unittest.main()

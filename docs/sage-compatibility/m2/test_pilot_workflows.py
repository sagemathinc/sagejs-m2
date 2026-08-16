#!/usr/bin/env python3

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
GENERATED = HERE / "generated" / "workflows"


def load_generator():
    path = HERE / "generate-pilot-workflows.py"
    spec = importlib.util.spec_from_file_location("m2_pilot_workflows", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load workflow generator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rows(name: str):
    with gzip.open(GENERATED / name, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


class PilotWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((GENERATED / "manifest.json").read_text())
        cls.workflows = rows("pilot-workflows.jsonl.gz")
        cls.clues = rows("pilot-static-historical-clues.jsonl.gz")

    def test_generated_output_is_current_and_receipted(self):
        subprocess.run(
            [sys.executable, str(HERE / "generate-pilot-workflows.py"), "--check"],
            cwd=ROOT,
            check=True,
        )
        for artifact in self.manifest["artifacts"]:
            compressed = (GENERATED / artifact["name"]).read_bytes()
            decoded = gzip.decompress(compressed)
            self.assertEqual(len(compressed), artifact["compressedBytes"])
            self.assertEqual(
                hashlib.sha256(compressed).hexdigest(), artifact["compressedSha256"]
            )
            self.assertEqual(len(decoded), artifact["uncompressedBytes"])
            self.assertEqual(
                hashlib.sha256(decoded).hexdigest(), artifact["uncompressedSha256"]
            )
            self.assertEqual(decoded.count(b"\n"), artifact["rows"])

    def test_workflow_and_clue_schemas(self):
        workflow_schema = json.loads((HERE / "pilot-workflow.schema.json").read_text())
        clue_schema = json.loads((HERE / "pilot-static-clue.schema.json").read_text())
        workflow_validator = Draft202012Validator(workflow_schema)
        clue_validator = Draft202012Validator(clue_schema)
        for row in self.workflows:
            self.assertEqual(list(workflow_validator.iter_errors(row)), [])
        for row in self.clues:
            self.assertEqual(list(clue_validator.iter_errors(row)), [])

    def test_exact_selected_frames_and_honest_coverage(self):
        selection = json.loads((HERE / "pilot-selection.json").read_text())
        selected = {row["clusterId"] for row in selection["clusters"]}
        self.assertEqual(len(self.workflows), 50)
        self.assertEqual({row["clusterId"] for row in self.workflows}, selected)
        self.assertEqual(len({row["workflowId"] for row in self.workflows}), 50)
        self.assertEqual(
            Counter(row["coverageKind"] for row in self.workflows),
            Counter(self.manifest["counts"]["workflowCoverage"]),
        )
        self.assertTrue(
            any(row["coverageKind"] == "import-only" for row in self.workflows)
        )
        for row in self.workflows:
            if row["coverageKind"] == "import-only":
                self.assertEqual(row["source"]["kind"], "module-import")
            else:
                self.assertEqual(row["source"]["kind"], "native-doctest-group")
                self.assertTrue(
                    all(item["exampleId"] for item in row["source"]["statements"])
                )

    def test_static_historical_clue_frame_is_explicitly_pending(self):
        self.assertEqual(
            len(self.clues), self.manifest["counts"]["staticHistoricalClues"]
        )
        self.assertEqual(len({row["clueId"] for row in self.clues}), len(self.clues))
        self.assertEqual(
            Counter(row["providerId"] for row in self.clues),
            Counter(self.manifest["counts"]["staticCluesByProvider"]),
        )
        self.assertEqual({row["dynamicDisposition"] for row in self.clues}, {"pending"})
        self.assertEqual(
            {row["providerId"] for row in self.clues},
            {"gap", "maxima", "pari", "singular"},
        )

    def test_source_mapping_and_group_policy_regressions(self):
        module = load_generator()
        self.assertEqual(
            module.source_module("src/sage/rings/foo.pyx"), "sage.rings.foo"
        )
        self.assertEqual(
            module.source_module("src/sage/rings/foo/__init__.py"), "sage.rings.foo"
        )
        self.assertIsNone(module.source_module("src/doc/en/foo.rst"))
        row = {
            "language": "sage",
            "nativeDisposition": "runnable",
            "tags": {"effective": []},
            "markers": {
                "knownBug": False,
                "longTime": False,
                "notImplemented": False,
                "notTested": False,
                "random": False,
            },
        }
        self.assertEqual(module.eligible_group([row]), (True, None))
        row["markers"]["longTime"] = True
        self.assertEqual(module.eligible_group([row]), (False, "excluded-marker"))


if __name__ == "__main__":
    unittest.main()

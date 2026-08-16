import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parent


class PilotSelectionSchemaTest(unittest.TestCase):
    def test_selection_validates(self) -> None:
        schema = json.loads((ROOT / "pilot-selection.schema.json").read_text())
        selection = json.loads((ROOT / "pilot-selection.json").read_text())
        Draft202012Validator(schema).validate(selection)

    def test_schema_rejects_duplicate_count_drift(self) -> None:
        schema = json.loads((ROOT / "pilot-selection.schema.json").read_text())
        selection = json.loads((ROOT / "pilot-selection.json").read_text())
        selection["counts"]["selectedClusters"] = 49
        errors = list(Draft202012Validator(schema).iter_errors(selection))
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()

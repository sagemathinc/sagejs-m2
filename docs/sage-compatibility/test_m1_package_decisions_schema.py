#!/usr/bin/env python3
"""Validate every M1 package decision against its Draft 2020-12 schema."""

import json
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "package-decisions.schema.json"
DECISIONS_PATH = (
    HERE / "generated" / "sage-10.9" / "package-decisions.seed.jsonl"
)


def main() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    records = [
        json.loads(line)
        for line in DECISIONS_PATH.read_text(encoding="utf-8").splitlines()
        if line
    ]
    if len(records) != 437:
        raise AssertionError(f"expected 437 decision records, found {len(records)}")
    for line_number, record in enumerate(records, start=1):
        errors = sorted(validator.iter_errors(record), key=lambda error: list(error.path))
        if errors:
            error = errors[0]
            location = ".".join(str(part) for part in error.absolute_path) or "$"
            raise AssertionError(
                f"line {line_number}, {location}: {error.message}"
            )
    reviewed_without_clearance = deepcopy(records[0])
    reviewed_without_clearance["licenseAssessment"]["status"] = "reviewed"
    if not list(validator.iter_errors(reviewed_without_clearance)):
        raise AssertionError("schema accepted reviewed license without structured clearance")
    non_spdx = deepcopy(records[0])
    non_spdx["licenseAssessment"]["spdxIdentifiers"] = ["GPL-compatible"]
    if not list(validator.iter_errors(non_spdx)):
        raise AssertionError("schema accepted a non-allowlisted SPDX value")
    print("437 package decisions validate against Draft 2020-12")


if __name__ == "__main__":
    main()

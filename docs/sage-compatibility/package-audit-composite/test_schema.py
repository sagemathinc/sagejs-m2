#!/usr/bin/env python3
"""Validate every generated package-audit composite row against its schema."""

from __future__ import annotations

import gzip
import json
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator


HERE = Path(__file__).resolve().parent
SCHEMA_PATH = HERE / "package-audit-record.schema.json"
RECORDS_PATH = (
    HERE.parent
    / "generated"
    / "sage-10.9"
    / "package-audit-composite"
    / "package-audit-records.jsonl.gz"
)


def main() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    with gzip.open(RECORDS_PATH, "rt", encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]
    if len(records) != 437:
        raise AssertionError(f"expected 437 composite records, found {len(records)}")
    for line_number, record in enumerate(records, start=1):
        errors = sorted(
            validator.iter_errors(record), key=lambda error: list(error.path)
        )
        if errors:
            error = errors[0]
            location = ".".join(str(part) for part in error.absolute_path) or "$"
            raise AssertionError(f"line {line_number}, {location}: {error.message}")

    invalid_class = deepcopy(records[0])
    invalid_class["sourceFormClass"] = "binary"
    if not list(validator.iter_errors(invalid_class)):
        raise AssertionError("schema accepted an uncontrolled source-form class")
    missing_raw_record = deepcopy(records[0])
    del missing_raw_record["rawEvidence"]["packageDecision"]
    if not list(validator.iter_errors(missing_raw_record)):
        raise AssertionError("schema accepted a missing raw decision record")
    inferred_platform = deepcopy(records[0])
    inferred_platform["platformRouteClass"] = "windows-supported"
    if not list(validator.iter_errors(inferred_platform)):
        raise AssertionError("schema accepted an inferred platform-support class")
    print("437 package audit composite records validate against Draft 2020-12")


if __name__ == "__main__":
    main()

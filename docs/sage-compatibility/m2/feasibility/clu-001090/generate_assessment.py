#!/usr/bin/env python3
"""Deterministically generate the assessment and its closed JSON Schema."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


DIRECTORY = Path(__file__).resolve().parent
SOURCE = DIRECTORY / "assessment.source.json"
OUTPUT = DIRECTORY / "assessment.json"
SCHEMA = DIRECTORY / "assessment.schema.json"


def canonical(value) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def receipt(name: str) -> dict:
    data = (DIRECTORY / name).read_bytes()
    return {
        "path": name,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def infer(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, str):
        return {"type": "string"}
    if isinstance(value, list):
        if not value:
            return {"type": "array", "maxItems": 0}
        choices = []
        seen = set()
        for item in value:
            schema = infer(item)
            key = json.dumps(schema, sort_keys=True)
            if key not in seen:
                choices.append(schema)
                seen.add(key)
        return {
            "type": "array",
            "items": choices[0] if len(choices) == 1 else {"anyOf": choices},
        }
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: infer(item) for key, item in value.items()},
        }
    raise TypeError(type(value))


def build() -> dict:
    value = json.loads(SOURCE.read_bytes())
    value["scopeReceipt"] = receipt("scope.json")
    value["measurementReceipt"] = receipt("measurement.json")
    measurement = json.loads((DIRECTORY / "measurement.json").read_bytes())
    value["evidenceAuthority"]["boundInputs"] = measurement["evidenceReceipts"]
    value["evidenceAuthority"]["programReceipts"] = {
        name: receipt(name)
        for name in (
            "generate_scope.py",
            "collect_measurement.py",
            "probe.py",
            "generate_assessment.py",
            "test_feasibility.py",
        )
    }
    for row in value["historicalProviderResolution"]:
        row["evidenceRefs"] = [
            "evidenceAuthority.boundInputs.staticHistoricalClues",
            "evidenceAuthority.boundInputs.clueDispositions",
            "evidenceAuthority.boundInputs.nativeProviderCalls",
            "measurement.providerObservation",
        ]
    return value


def schema_for(value: dict) -> dict:
    schema = infer(value)
    schema.update(
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": "https://sagejs.org/schemas/m2-bounded-feasibility-assessment-v1.json",
            "title": "Sage.js M2 bounded-feasibility assessment",
        }
    )
    properties = schema["properties"]
    properties["schemaVersion"] = {"const": 1}
    properties["artifactKind"] = {"const": "sagejs-m2-bounded-feasibility-assessment"}
    properties["assessmentContract"] = {"const": "sagejs-m2-bounded-feasibility-v1"}
    properties["clusterId"] = {"type": "string", "pattern": "^clu-[0-9]{6}$"}
    properties["dispositionCandidate"] = {"const": "bounded-feasibility"}
    properties["reviewState"] = {"enum": ["ready-for-integration-review", "reviewed"]}
    properties["scopeReceipt"] = properties["measurementReceipt"] = {
        "type": "object",
        "additionalProperties": False,
        "required": ["path", "bytes", "sha256"],
        "properties": {
            "path": {"type": "string", "minLength": 1},
            "bytes": {"type": "integer", "minimum": 1},
            "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        },
    }
    return schema


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--bootstrap", action="store_true")
    args = parser.parse_args()
    if args.bootstrap:
        SOURCE.write_bytes(OUTPUT.read_bytes())
    value = build()
    output = canonical(value)
    schema = canonical(schema_for(value))
    if args.check:
        if OUTPUT.read_bytes() != output or SCHEMA.read_bytes() != schema:
            raise SystemExit("generated assessment artifacts are stale")
    else:
        OUTPUT.write_bytes(output)
        SCHEMA.write_bytes(schema)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

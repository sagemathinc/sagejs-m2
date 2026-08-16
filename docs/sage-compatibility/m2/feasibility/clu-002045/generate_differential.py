#!/usr/bin/env python3
import argparse
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path


HERE = Path(__file__).resolve().parent


def endpoints(text):
    match = re.fullmatch(r"\[([^,]+),([^]]+)\]", text)
    if match is None:
        raise ValueError(text)
    return Decimal(match.group(1)), Decimal(match.group(2))


def relation(left, right):
    la, lb = left
    ra, rb = right
    return {
        "overlap": max(la, ra) <= min(lb, rb),
        "leftContainsRight": la <= ra and rb <= lb,
        "rightContainsLeft": ra <= la and lb <= rb,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sage = json.loads((HERE / "measurement.json").read_text())
    sagejs = json.loads((HERE / "sagejs-measurement.json").read_text())
    cases = {row["caseId"]: row["observation"] for row in sage["results"]}
    sage_thirds = {
        row["precision"]: row["box"]["real"]
        for row in cases["precision-enclosures"]["observations"]
    }
    rows = []
    for row in sagejs["precisionRows"]:
        precision = row["precision"]
        sage_interval = (
            Decimal(sage_thirds[precision]["lower"]),
            Decimal(sage_thirds[precision]["upper"]),
        )
        rows.append(
            {
                "quantity": "oneThird",
                "precision": precision,
                **relation(endpoints(row["third"]), sage_interval),
            }
        )
    constant = cases["constants"]
    runtime100 = next(row for row in sagejs["precisionRows"] if row["precision"] == 100)
    for name, runtime_key, sage_value, component in (
        ("pi", "pi", constant["pi"], "real"),
        ("zeta5Real", "zeta5Real", constant["zeta5"], "real"),
        ("zeta5Imag", "zeta5Imag", constant["zeta5"], "imag"),
    ):
        part = sage_value[component]
        rows.append(
            {
                "quantity": name,
                "precision": 100,
                **relation(
                    endpoints(runtime100[runtime_key]),
                    (Decimal(part["lower"]), Decimal(part["upper"])),
                ),
            }
        )
    result = {
        "schemaVersion": 1,
        "clusterId": "clu-002045",
        "authority": "decimal endpoint comparison of retained Sage 10.9 and Sage.js mpmath.iv receipts",
        "inputs": {
            "generatorSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "sageMeasurementSha256": hashlib.sha256(
                (HERE / "measurement.json").read_bytes()
            ).hexdigest(),
            "sageJsMeasurementSha256": hashlib.sha256(
                (HERE / "sagejs-measurement.json").read_bytes()
            ).hexdigest(),
        },
        "rows": rows,
        "allOverlap": all(row["overlap"] for row in rows),
        "limitations": [
            "Overlap is necessary but not a proof of identical interval tightness or all edge semantics.",
            "The runtime benchmark shows the portable fallback is viable but currently slow.",
        ],
    }
    output = json.dumps(result, indent=2) + "\n"
    path = HERE / "differential.json"
    if args.check:
        if not path.is_file() or path.read_text() != output:
            raise SystemExit("stale differential.json")
    else:
        path.write_text(output)


if __name__ == "__main__":
    main()

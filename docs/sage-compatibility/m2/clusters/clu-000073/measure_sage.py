#!/usr/bin/env python3
"""Run capped Sage 10.9 Conway database measurements in clean workers."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
CASE_IDS = ("cold-load", "warm-lookups", "full-scan")
TIMEOUT_SECONDS = 30
LOOKUP_ROUNDS = 20_000
LADDER_LIMITS = (1, 100, 1_000, 10_000, 47_090)


def canonical_records(database):
    for prime, degree in sorted(database):
        yield prime, degree, database[prime, degree]


def stable_digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def worker(case_id: str) -> dict[str, Any]:
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    cpu_before = time.process_time_ns()
    wall_before = time.perf_counter_ns()
    from sage.databases.conway import ConwayPolynomials

    database = ConwayPolynomials()
    result: dict[str, Any] = {
        "recordCount": len(database),
        "primeCount": len(database.primes()),
        "lookupCount": 0,
        "lookupAccumulator": 0,
        "ladder": [],
        "canonicalDigest": None,
        "representative": None,
        "dictInMapping": None,
        "missingError": None,
    }
    if case_id == "cold-load":
        from pickle import dumps, loads
        from sage.databases.conway import DictInMapping

        try:
            database.polynomial(97, 128)
        except RuntimeError as error:
            missing_error = str(error)
        else:
            raise AssertionError("missing Conway entry unexpectedly succeeded")
        result["representative"] = {
            "repr": repr(database),
            "length": len(database),
            "firstSortedKey": list(min(database)),
            "p3n21": list(database.polynomial(3, 21)),
            "p60869n3": list(database[60869, 3]),
            "p60821Degrees": database.degrees(60821),
            "missingDegrees": database.degrees(10_000_019),
            "hasP97n12": database.has_polynomial(97, 12),
            "hasP60821n5": database.has_polynomial(60821, 5),
            "primesContain2": 2 in database.primes(),
            "primesContain10000019": 10_000_019 in database.primes(),
            "p60859": {
                str(degree): list(coefficients)
                for degree, coefficients in database[60859].items()
            },
            "pickleRoundtripEqual": loads(dumps(database)) == database,
        }
        mutable = {}
        view = DictInMapping(mutable)
        mutable[0] = 1
        try:
            view[2] = 3
        except TypeError as error:
            assignment_error = str(error)
        else:
            raise AssertionError("DictInMapping accepted item assignment")
        result["dictInMapping"] = {
            "reprAfterSourceMutation": repr(view),
            "lengthAfterSourceMutation": len(view),
            "firstKey": next(iter(view)),
            "value": view[0],
            "assignmentError": assignment_error,
        }
        result["missingError"] = missing_error
    elif case_id == "warm-lookups":
        keys = [(2, 5), (3, 21), (97, 12), (60859, 4), (109987, 3)]
        accumulator = 0
        lookup_start = time.perf_counter_ns()
        for index in range(LOOKUP_ROUNDS):
            coefficients = database[keys[index % len(keys)]]
            accumulator += coefficients[0] + len(coefficients)
        lookup_wall = time.perf_counter_ns() - lookup_start
        result["lookupCount"] = LOOKUP_ROUNDS
        result["lookupAccumulator"] = accumulator
        result["lookupNanoseconds"] = lookup_wall
    elif case_id == "full-scan":
        digest = hashlib.sha256()
        ladder = []
        coefficient_count = 0
        for index, (prime, degree, coefficients) in enumerate(
            canonical_records(database), start=1
        ):
            encoded = (
                str(prime)
                + ":"
                + str(degree)
                + ":"
                + ",".join(str(value) for value in coefficients)
                + "\n"
            ).encode()
            digest.update(encoded)
            coefficient_count += len(coefficients)
            if index in LADDER_LIMITS:
                ladder.append(
                    {
                        "records": index,
                        "coefficients": coefficient_count,
                        "prefixSha256": digest.hexdigest(),
                    }
                )
        result["ladder"] = ladder
        result["canonicalDigest"] = digest.hexdigest()
    else:
        raise ValueError(case_id)

    wall_ns = time.perf_counter_ns() - wall_before
    cpu_ns = time.process_time_ns() - cpu_before
    rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "id": case_id,
        "status": "passed",
        "wallNanoseconds": wall_ns,
        "cpuNanoseconds": cpu_ns,
        "maxRssKilobytesBefore": rss_before,
        "maxRssKilobytesAfter": rss_after,
        "resultSha256": stable_digest(result),
        "result": result,
    }


def run_workers() -> dict[str, Any]:
    cases = []
    started = time.perf_counter_ns()
    for case_id in CASE_IDS:
        completed = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker", case_id],
            text=True,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
            env={
                "HOME": os.environ.get("HOME", ""),
                "PATH": os.environ.get("PATH", ""),
                "PYTHONHASHSEED": "0",
            },
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"{case_id} failed ({completed.returncode}): {completed.stderr}"
            )
        cases.append(json.loads(completed.stdout))
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-conway-sage-measurement",
        "clusterId": "clu-000073",
        "runtime": {
            "sageVersion": "10.9",
            "pythonVersion": platform.python_version(),
            "platform": platform.system(),
            "machine": platform.machine(),
            "executable": sys.executable,
        },
        "caps": {
            "workerTimeoutSeconds": TIMEOUT_SECONDS,
            "workerCount": len(CASE_IDS),
            "lookupRounds": LOOKUP_ROUNDS,
            "ladderLimits": list(LADDER_LIMITS),
        },
        "cases": cases,
        "totalControllerWallNanoseconds": time.perf_counter_ns() - started,
        "gates": {
            "allWorkersPassed": all(row["status"] == "passed" for row in cases),
            "recordCountIs47090": all(
                row["result"]["recordCount"] == 47090 for row in cases
            ),
            "ladderIsComplete": cases[-1]["result"]["ladder"][-1]["records"] == 47090,
            "noWorkerExceededCap": all(
                row["wallNanoseconds"] < TIMEOUT_SECONDS * 1_000_000_000
                for row in cases
            ),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", choices=CASE_IDS)
    parser.add_argument("--output", type=Path, default=HERE / "sage-measurement.json")
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(args.worker), sort_keys=True))
        return 0
    result = run_workers()
    if not all(result["gates"].values()):
        raise SystemExit("Sage measurement gate failed")
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

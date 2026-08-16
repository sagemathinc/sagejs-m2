#!/usr/bin/env python3
"""Run one isolated Sage 10.9 Cremona-database observation."""

from __future__ import annotations

import hashlib
import json
import os
import resource
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def normalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): normalize(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [normalize(item) for item in value]
    if isinstance(value, (str, bool, int, float)) or value is None:
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        return repr(value)


def exception_record(callback: Any) -> dict[str, str]:
    try:
        callback()
    except Exception as error:  # Sage's exact public exception is the observation.
        return {"type": type(error).__name__, "message": str(error)}
    raise RuntimeError("expected callback to fail")


def main() -> None:
    import sage.all  # noqa: F401 - initialize Sage's extension-module graph

    from sage.databases.cremona import CremonaDatabase
    from sage.version import version as sage_version

    database = CremonaDatabase()
    database_path = Path(database.__dblocation__).resolve()
    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    schema = [
        row[0]
        for row in connection.execute(
            "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type,name"
        )
    ]
    curve_count = connection.execute("SELECT count(*) FROM t_curve").fetchone()[0]
    class_count = connection.execute("SELECT count(*) FROM t_class").fetchone()[0]
    conductor_bounds = list(
        connection.execute(
            "SELECT min(conductor),max(conductor) FROM t_class"
        ).fetchone()
    )
    connection.close()

    provider_calls: dict[str, int] = {}

    def profiler(frame: Any, event: str, _argument: Any) -> None:
        if event != "call":
            return
        module = str(frame.f_globals.get("__name__", ""))
        for provider in ("sage.libs.pari", "cypari2"):
            if module == provider or module.startswith(provider + "."):
                provider_calls[provider] = provider_calls.get(provider, 0) + 1

    modules_before = set(sys.modules)
    provider_modules_before = sorted(
        module
        for module in modules_before
        if module == "sage.libs.pari"
        or module.startswith("sage.libs.pari.")
        or module == "cypari2"
        or module.startswith("cypari2.")
    )
    sys.setprofile(profiler)
    started = time.perf_counter_ns()
    selected = database.data_from_coefficients([1, -1, 1, 31, 128])
    selected_elapsed = time.perf_counter_ns() - started
    fields = {
        field: normalize(selected[field])
        for field in ("conductor", "cremona_label", "rank", "torsion_order")
    }
    tuple_result = database.data_from_coefficients((1, -1, 1, 31, 128))
    generator_result = database.data_from_coefficients(
        value for value in [1, -1, 1, 31, 128]
    )
    missing = exception_record(lambda: database.data_from_coefficients([0, 0, 0, 0, 0]))
    from sage.schemes.elliptic_curves.constructor import EllipticCurve

    label = "100467a2"
    try:
        optional_ainvs = EllipticCurve(label).ainvs()
        label_lookup = {
            "label": label,
            "ainvs": normalize(optional_ainvs),
            "exception": None,
        }
    except Exception as error:  # Sage's exact public exception is the observation.
        optional_ainvs = None
        label_lookup = {
            "label": label,
            "ainvs": None,
            "exception": {"type": type(error).__name__, "message": str(error)},
        }
    optional_result = None
    if type(database).__name__ == "LargeCremonaDatabase":
        if optional_ainvs is None:
            raise RuntimeError("full database failed exact optional label lookup")
        optional_data = database.data_from_coefficients(optional_ainvs)
        optional_result = {
            "ainvs": normalize(optional_ainvs),
            "containsGens": "gens" in optional_data,
            "data": normalize(optional_data),
        }
    sys.setprofile(None)
    modules_after = set(sys.modules)

    benchmark = []
    for queries in (1, 10, 100, 1000):
        started = time.perf_counter_ns()
        for _index in range(queries):
            database.data_from_coefficients([1, -1, 1, 31, 128])
        benchmark.append(
            {"queries": queries, "elapsedNanoseconds": time.perf_counter_ns() - started}
        )

    output = {
        "artifactKind": "sagejs-m2-cremona-sage-10.9-probe-run",
        "schemaVersion": 1,
        "clusterId": "clu-000577",
        "sageVersion": sage_version,
        "pythonVersion": sys.version.split()[0],
        "mode": (
            "full-optional-data"
            if type(database).__name__ == "LargeCremonaDatabase"
            else "standard-mini-data"
        ),
        "databaseClass": type(database).__name__,
        "database": {
            "pathToken": "$SAGE_SHARE/cremona/" + database_path.name,
            "bytes": database_path.stat().st_size,
            "sha256": sha256(database_path),
            "schema": schema,
            "curveRows": curve_count,
            "classRows": class_count,
            "conductorBounds": conductor_bounds,
        },
        "selected": {
            "input": [1, -1, 1, 31, 128],
            "fields": fields,
            "completeData": normalize(selected),
            "tupleEquivalent": normalize(tuple_result) == normalize(selected),
            "generatorEquivalent": normalize(generator_result) == normalize(selected),
            "missing": missing,
            "elapsedNanoseconds": selected_elapsed,
        },
        "optional": optional_result,
        "labelLookup": label_lookup,
        "providerObservation": {
            "profiledCalls": provider_calls,
            "providerModulesLoadedBeforeSelection": provider_modules_before,
            "providerModulesLoadedAfterSelection": sorted(
                module
                for module in modules_after
                if module == "sage.libs.pari"
                or module.startswith("sage.libs.pari.")
                or module == "cypari2"
                or module.startswith("cypari2.")
            ),
            "providerModulesImportedDuringSelection": sorted(
                module
                for module in modules_after - modules_before
                if module == "sage.libs.pari"
                or module.startswith("sage.libs.pari.")
                or module == "cypari2"
                or module.startswith("cypari2.")
            ),
        },
        "benchmark": benchmark,
        "maxRssKilobytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()

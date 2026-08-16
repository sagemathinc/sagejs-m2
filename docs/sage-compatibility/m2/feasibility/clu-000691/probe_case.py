#!/usr/bin/env python3
"""Capture one isolated Sage 10.9 randstate semantic and provider run."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import time

from sage.all import ZZ  # Initialize Sage's normal runtime import order.
from sage.misc.randstate import (
    _doctest_libc_random,
    benchmark_libc,
    benchmark_mt,
    current_randstate,
    initial_seed,
    random,
    randstate,
    seed,
    set_random_seed,
)


def module_frame() -> list[str]:
    prefixes = ("sage.libs.gap", "sage.libs.ntl", "sage.libs.pari", "cypari2")
    return sorted(name for name in sys.modules if name.startswith(prefixes))


def timed(function, repetitions: int = 5) -> dict[str, object]:
    samples = []
    for _ in range(repetitions):
        started = time.perf_counter_ns()
        function()
        samples.append(time.perf_counter_ns() - started)
    return {"repetitions": repetitions, "elapsedNanoseconds": samples}


def core_semantics() -> dict[str, object]:
    set_random_seed(0)
    random_zero = [random() for _ in range(6)]
    set_random_seed(1)
    random_one = [random() for _ in range(6)]
    set_random_seed(-12345)
    random_negative = [random() for _ in range(4)]

    set_random_seed(1207)
    direct = current_randstate().c_random()
    set_random_seed(1207)
    alias = random()

    set_random_seed(2718281828)
    doubles = [current_randstate().c_rand_double() for _ in range(4)]
    set_random_seed(1414)
    zz_seeds = [int(current_randstate().ZZ_seed()) for _ in range(3)]
    set_random_seed(1618)
    long_seeds = [current_randstate().long_seed() for _ in range(3)]

    set_random_seed(5)
    python_rng = current_randstate().python_random()
    python_values = {
        "random": python_rng.random(),
        "randrange1000": python_rng.randrange(1000),
        "getrandbits37": python_rng.getrandbits(37),
        "cachedIdentity": python_rng is current_randstate().python_random(),
    }
    explicit_rng = randstate(99).python_random(seed=7)
    explicit_values = [explicit_rng.random(), explicit_rng.getrandbits(31)]

    set_random_seed(2024)
    reference = [random() for _ in range(5)]
    set_random_seed(2024)
    before = random()
    with seed(99) as inner_state:
        inner = [random(), random()]
        enter_identity = current_randstate() is inner_state
    after = [random() for _ in range(4)]
    restored_after_exception = False
    outer_state = current_randstate()
    try:
        with seed(88):
            raise RuntimeError("probe")
    except RuntimeError:
        restored_after_exception = current_randstate() is outer_state

    set_random_seed("17")
    coercion = initial_seed()
    return {
        "initialSeed": coercion,
        "seedAliasIdentity": seed is randstate,
        "randomSequences": {
            "0": random_zero,
            "1": random_one,
            "-12345": random_negative,
        },
        "cRandomEqualsModuleRandom": {
            "direct": direct,
            "module": alias,
            "equal": direct == alias,
        },
        "doubleSequence": doubles,
        "zzSeedSequence": zz_seeds,
        "longSeedSequence": long_seeds,
        "pythonRandom": python_values,
        "explicitPythonSeed": explicit_values,
        "contextIsolation": {
            "reference": reference,
            "before": before,
            "inner": inner,
            "after": after,
            "matchesReference": [before, *after] == reference,
            "enterIdentity": enter_identity,
            "restoredAfterException": restored_after_exception,
        },
    }


def provider_semantics() -> dict[str, object]:
    results: dict[str, object] = {}

    def capture(name: str, function) -> None:
        try:
            results[name] = {"status": "available", "value": function()}
        except Exception as error:
            results[name] = {
                "status": "unavailable",
                "errorType": type(error).__name__,
                "error": str(error),
            }

    def ntl_case() -> dict[str, str]:
        set_random_seed(2008)
        current_randstate().set_seed_ntl(False)
        from sage.libs.ntl.all import ZZ_random

        return {"ZZRandom10Pow40": str(ZZ_random(10**40))}

    def pari_case() -> dict[str, str]:
        set_random_seed(5551212)
        current_randstate().set_seed_pari()
        from sage.libs.pari import pari

        return {"seedType": pari.getrand().type(), "random": str(pari.random())}

    def gp_case() -> dict[str, str]:
        set_random_seed(987654321)
        current_randstate().set_seed_gp()
        import sage.interfaces.gp

        return {"random": str(sage.interfaces.gp.gp.random())}

    def libgap_case() -> dict[str, str]:
        set_random_seed(99900000999)
        current_randstate().set_seed_libgap()
        from sage.libs.gap.libgap import libgap

        return {
            "random1To10Pow50": str(libgap.Random(1, 10**50)),
            "classic35": str(libgap(35).SCRRandomString()),
        }

    def gap_case() -> dict[str, str]:
        set_random_seed(99900000999)
        current_randstate().set_seed_gap()
        from sage.interfaces.gap import gap

        return {
            "random1To10Pow50": str(gap.Random(1, 10**50)),
            "classic35": str(gap(35).SCRRandomString()),
        }

    capture("ntl", ntl_case)
    capture("pari", pari_case)
    capture("gp", gp_case)
    capture("libgap", libgap_case)
    capture("gap", gap_case)

    set_random_seed(0xBAD)
    current_randstate().set_seed_libc(False)
    results["libc"] = {
        "documentedNonPortable": True,
        "values": [_doctest_libc_random() for _ in range(4)],
    }
    return results


def main() -> None:
    before = module_frame()
    core = core_semantics()
    providers = provider_semantics()
    after = module_frame()
    set_random_seed(314159)
    benchmarks = {
        "benchmarkLibc100000": timed(benchmark_libc),
        "benchmarkMt100000": timed(benchmark_mt),
        "moduleRandom100000": timed(lambda: [random() for _ in range(100000)]),
        "pythonRandom100000": timed(
            lambda: [
                current_randstate().python_random().random() for _ in range(100000)
            ]
        ),
    }
    source = "/home/user/repos/sage-10.9/src/sage/misc/randstate.pyx"
    source_bytes = open(source, "rb").read()
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-randstate-sage-10.9-probe-run",
        "host": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "logicalCpus": os.cpu_count(),
        },
        "source": {
            "path": "src/sage/misc/randstate.pyx",
            "bytes": len(source_bytes),
            "sha256": hashlib.sha256(source_bytes).hexdigest(),
        },
        "core": core,
        "providers": providers,
        "providerModulesBefore": before,
        "providerModulesAfter": after,
        "benchmarks": benchmarks,
    }
    print(json.dumps(output, sort_keys=True))


if __name__ == "__main__":
    main()

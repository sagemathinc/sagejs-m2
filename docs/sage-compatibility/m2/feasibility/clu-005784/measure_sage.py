#!/usr/bin/env python3
"""Capped Sage 10.9 oracle and PARI-algorithm measurement for clu-005784."""

import argparse
import hashlib
import json
import os
import platform
import resource
import shutil
import statistics
import subprocess
import time
from pathlib import Path

from sage.all import QuadraticForm, ZZ, matrix
from sage.lfunctions.pari import LFunction, lfun_quadratic_form
from sage.libs.pari.all import pari
from sage.version import version as sage_version


CLUSTER = "clu-005784"
SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"
SAGE_SOURCE_SHA = "a213aef68dada35038d4693ee1aed8f19ff35956d00508b72c3d6369e1ec8a9d"
PARI_VERSION = "2.17.3"
PARI_TARBALL_SHA = "8d9c4fcd584c468d27e0f23c36836587284452094c4b1c404c20c4b810462dcb"


def digest(path):
    data = Path(path).read_bytes()
    return {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def timed(repetitions, function):
    samples = []
    result = None
    for _ in range(repetitions):
        start = time.perf_counter_ns()
        result = function()
        samples.append(time.perf_counter_ns() - start)
    return {
        "repetitions": repetitions,
        "wallNanoseconds": samples,
        "medianWallNanoseconds": int(statistics.median(samples)),
        "minimumWallNanoseconds": min(samples),
        "maximumWallNanoseconds": max(samples),
        "resultDigest": hashlib.sha256(str(result).encode()).hexdigest(),
    }


def coefficients(descriptor, limit):
    return [int(x) for x in pari.lfunan(descriptor, limit)]


def selected_enumeration(limit):
    # Q(x,y)=2x^2+3xy+4y^2.  The deliberately loose |x|,|y|<=limit
    # box is complete for values <= limit by positive definiteness.
    counts = [0] * (limit + 1)
    for x in range(-limit, limit + 1):
        for y in range(-limit, limit + 1):
            value = 2 * x * x + 3 * x * y + 4 * y * y
            if 1 <= value <= limit:
                counts[value] += 1
    return counts[1:]


def r2_formula(limit):
    values = []
    for n in range(1, limit + 1):
        values.append(4 * sum(1 if n // d % 4 == 1 else -1 if n // d % 4 == 3 else 0 for d in range(1, n + 1) if n % d == 0))
    return values


def directory_bytes(path):
    result = subprocess.run(["du", "-sb", str(path)], check=True, text=True, capture_output=True)
    return int(result.stdout.split()[0])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sage-source", type=Path, default=Path("/home/user/repos/sage-10.9/src/sage/lfunctions/pari.py"))
    parser.add_argument("--sage-root", type=Path, default=Path("/home/user/repos/sage-10.9"))
    parser.add_argument("--sage-prefix", type=Path, default=Path("/home/user/opt/sage-10.9"))
    parser.add_argument("--pari-source", type=Path, default=Path("/home/user/src/pari-2.17.3/src/basemath/lfunutils.c"))
    parser.add_argument("--pari-root", type=Path, default=Path("/home/user/src/pari-2.17.3"))
    parser.add_argument("--pari-tarball", type=Path, default=Path("/home/user/src/pari-2.17.3.tar.gz"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    started = time.time()
    before_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    sage_receipt = digest(args.sage_source)
    if sage_receipt["sha256"] != SAGE_SOURCE_SHA:
        raise RuntimeError("unexpected Sage source")
    sage_lines = args.sage_source.read_text().splitlines()
    pari_receipt = digest(args.pari_source)
    pari_tarball_receipt = digest(args.pari_tarball)
    if pari_tarball_receipt["sha256"] != PARI_TARBALL_SHA:
        raise RuntimeError("unexpected PARI tarball")
    pari_lines = args.pari_source.read_text().splitlines()

    q = QuadraticForm(ZZ, 2, [2, 3, 4])
    descriptor = lfun_quadratic_form(q)
    lfunction = LFunction(descriptor)
    coefficients_64 = coefficients(descriptor, 64)
    independently_enumerated = selected_enumeration(64)

    q_equivalent = QuadraticForm(ZZ, 2, [2, 7, 9])
    equivalent_coefficients = coefficients(lfun_quadratic_form(q_equivalent), 64)
    q_scaled = QuadraticForm(ZZ, 2, [4, 6, 8])
    scaled_coefficients = coefficients(lfun_quadratic_form(q_scaled), 64)
    identity = QuadraticForm(ZZ, 2, [1, 0, 1])
    identity_coefficients = coefficients(lfun_quadratic_form(identity), 128)
    identity_formula = r2_formula(128)

    import sage.lfunctions.pari as pari_module

    calls = []
    real_pari = pari_module.pari

    class Proxy:
        def lfunqf(self, value):
            calls.append({"method": "lfunqf", "matrix": [[int(z) for z in row] for row in value.rows()]})
            return "controlled-marker"

    pari_module.pari = Proxy()
    try:
        marker = pari_module.lfun_quadratic_form(q)
    finally:
        pari_module.pari = real_pari

    invalid = []
    for case_id, form in [
        ("indefinite", QuadraticForm(ZZ, 2, [1, 0, -1])),
        ("semidefinite", QuadraticForm(ZZ, 2, [1, 0, 0])),
    ]:
        try:
            lfun_quadratic_form(form)
            invalid.append({"caseId": case_id, "status": "unexpected-pass"})
        except Exception as error:
            invalid.append({"caseId": case_id, "status": "expected-error", "type": type(error).__name__, "message": str(error)})

    benchmarks = {
        "descriptor": timed(9, lambda: lfun_quadratic_form(q)),
        "coefficients": [
            {"coefficientLimit": limit, **timed(5, lambda limit=limit: coefficients(descriptor, limit))}
            for limit in [16, 64, 256, 1024]
        ],
        "evaluation": [
            {"argument": s, **timed(5, lambda s=s: LFunction(descriptor)(s))}
            for s in [2, 3, 4]
        ],
    }

    storage = {
        "sageSourceTreeBytes": directory_bytes(args.sage_root),
        "sageInstalledPrefixBytes": directory_bytes(args.sage_prefix),
        "pariSourceTreeBytes": directory_bytes(args.pari_root),
        "pariTarball": pari_tarball_receipt,
    }
    after_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    output = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-pinned-sage-provider-measurement",
        "clusterId": CLUSTER,
        "evidenceAuthority": {
            "sageVersion": str(sage_version),
            "sageSourceCommit": SAGE_COMMIT,
            "pariVersion": PARI_VERSION,
            "pariTarballSha256": PARI_TARBALL_SHA,
            "host": platform.node(),
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpuCountVisible": os.cpu_count(),
        },
        "sourceReceipts": {
            "sageWrapper": {**sage_receipt, "lineRange": [501, 517], "lineTextSha256": hashlib.sha256("\n".join(sage_lines[500:517]).encode()).hexdigest()},
            "pariAlgorithm": {**pari_receipt, "function": "lfunqf", "lineRange": [2669, 2711], "lineTextSha256": hashlib.sha256("\n".join(pari_lines[2668:2711]).encode()).hexdigest()},
            "pariTarball": pari_tarball_receipt,
        },
        "wrapperBoundary": {"result": marker, "calls": calls},
        "selectedCase": {
            "inputCoefficients": [2, 3, 4],
            "matrix": [[int(z) for z in row] for row in q.matrix().rows()],
            "determinant": int(q.det()),
            "positiveDefinite": bool(q.is_positive_definite()),
            "descriptor": str(descriptor),
            "parameters": str(pari.lfunparams(descriptor)),
            "coefficients1Through64": coefficients_64,
            "independentEnumeration1Through64": independently_enumerated,
            "enumerationCompletenessProof": "Q=2*(x+3*y/4)^2+23*y^2/8; Q<=N bounds |y|<=sqrt(8N/23) and |x|<=sqrt(N/2)+3|y|/4, both within the enumerated [-N,N] box for integer N>=1 (the N=1 box is checked directly)",
            "values": {str(s): str(lfunction(s)) for s in [2, 3, 4]},
            "functionalEquationCheck": str(pari.lfuncheckfeq(descriptor)),
        },
        "independentCertificates": {
            "selectedEnumerationMatches": coefficients_64 == independently_enumerated,
            "unimodularEquivalentCoefficientsMatch": coefficients_64 == equivalent_coefficients,
            "primitiveScalingCoefficientsMatch": coefficients_64 == scaled_coefficients,
            "sumOfTwoSquaresFormulaMatches128": identity_coefficients == identity_formula,
            "sumOfTwoSquaresFormula": "r_2(n)=4*(number of divisors congruent to 1 mod 4 minus number congruent to 3 mod 4)",
        },
        "invalidCases": invalid,
        "benchmarks": benchmarks,
        "resources": {
            "measurementWallSeconds": time.time() - started,
            "measurementParentMaxRssKiBBefore": before_rss,
            "measurementParentMaxRssKiBAfter": after_rss,
            "storage": storage,
            "freeHomeBytesAfter": shutil.disk_usage(args.output.parent).free,
            "qualifier": "RUSAGE_SELF is the measurement parent only; no child/tree RSS claim is made",
        },
        "gates": {
            "exactWrapperCallObserved": marker == "controlled-marker" and calls == [{"method": "lfunqf", "matrix": [[4, 3], [3, 8]]}],
            "selectedEnumerationCertified": coefficients_64 == independently_enumerated,
            "unimodularEquivalenceCertified": coefficients_64 == equivalent_coefficients,
            "primitiveScalingCertified": coefficients_64 == scaled_coefficients,
            "independentKnownFormulaCertified": identity_coefficients == identity_formula,
            "invalidInputsRejected": all(x["status"] == "expected-error" and x["message"] == "quadratic form must be positive definite" for x in invalid),
        },
    }
    if not all(output["gates"].values()):
        raise RuntimeError(output["gates"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"output": str(args.output), "gates": output["gates"]}, sort_keys=True))


if __name__ == "__main__":
    main()

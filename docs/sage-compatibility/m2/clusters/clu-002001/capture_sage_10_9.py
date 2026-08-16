#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 API and decoding witnesses."""

from __future__ import annotations

import hashlib
import inspect
import json
import platform
import random
import sys
import time

from sage.all import GF, LinearCode, matrix, set_random_seed, vector
from sage.coding.information_set_decoder import (
    InformationSetAlgorithm,
    LeeBrickellISDAlgorithm,
    LinearCodeInformationSetDecoder,
)
import sage.coding.information_set_decoder as module


def text_error(call):
    try:
        call()
    except Exception as error:
        return {"type": type(error).__name__, "message": str(error)}
    raise RuntimeError("expected an exception")


def main() -> None:
    source = inspect.getsourcefile(module)
    source_bytes = open(source, "rb").read()
    generator = matrix(GF(2), [[1, 0, 0, 1, 1], [0, 1, 0, 1, 0], [0, 0, 1, 0, 1]])
    code = LinearCode(generator)
    abstract = InformationSetAlgorithm(code, (0, 1), "Abstract", {"probe": 7})
    algorithm = LeeBrickellISDAlgorithm(code, (0, 1), search_size=1)
    decoder = LinearCodeInformationSetDecoder(code, 1, "Lee-Brickell", search_size=1)
    codeword = vector(GF(2), [1, 0, 1]) * generator
    received = codeword + vector(GF(2), [0, 0, 0, 1, 0])
    set_random_seed(20260816)
    decoded = algorithm.decode(received)
    set_random_seed(20260816)
    decoded_via_decoder = decoder.decode_to_code(received)
    calibrated = LeeBrickellISDAlgorithm(code, (0, 1))
    set_random_seed(20260816)
    calibrated.calibrate()
    signatures = {}
    for owner, names in (
        (InformationSetAlgorithm, ("calibrate", "decode", "decoding_interval", "name", "parameters", "time_estimate")),
        (LeeBrickellISDAlgorithm, ("calibrate", "decode")),
        (LinearCodeInformationSetDecoder, ("algorithm", "decoding_interval", "decoding_radius", "known_algorithms")),
    ):
        signatures[owner.__name__] = {name: str(inspect.signature(getattr(owner, name))) for name in names}
    signatures["classes"] = {
        owner.__name__: str(inspect.signature(owner))
        for owner in (InformationSetAlgorithm, LeeBrickellISDAlgorithm, LinearCodeInformationSetDecoder)
    }
    out = {
        "schemaVersion": 1,
        "authority": {
            "release": "Sage 10.9",
            "python": platform.python_version(),
            "sourcePath": source,
            "sourceBytes": len(source_bytes),
            "sourceSha256": hashlib.sha256(source_bytes).hexdigest(),
            "captureScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
        },
        "signatures": signatures,
        "selectedSurface": {
            "InformationSetAlgorithm": {
                "name": abstract.name(),
                "parameters": abstract.parameters(),
                "decodingInterval": list(abstract.decoding_interval()),
                "decodeError": text_error(lambda: abstract.decode(received)),
                "calibrateError": text_error(abstract.calibrate),
                "timeEstimateError": text_error(abstract.time_estimate),
            },
            "LeeBrickellISDAlgorithm": {
                "parameters": algorithm.parameters(),
                "calibratedParameters": calibrated.parameters(),
                "calibratedTimeEstimateFinitePositive": bool(0 <= calibrated.time_estimate() < float("inf")),
                "decoded": [int(x) for x in decoded],
                "distance": int((received - decoded).hamming_weight()),
                "isCodeword": bool(decoded in code),
                "invalidNegativeSearch": text_error(lambda: LeeBrickellISDAlgorithm(code, (0, 1), -1)),
                "invalidLargeSearch": text_error(lambda: LeeBrickellISDAlgorithm(code, (0, 1), 2)),
            },
            "LinearCodeInformationSetDecoder": {
                "knownAlgorithms": sorted(decoder.known_algorithms()),
                "algorithmName": decoder.algorithm().name(),
                "decodingRadius": int(decoder.decoding_radius()),
                "decodingInterval": list(decoder.decoding_interval()),
                "decoded": [int(x) for x in decoded_via_decoder],
                "invalidAlgorithm": text_error(lambda: LinearCodeInformationSetDecoder(code, 1, "missing")),
                "invalidInterval": text_error(lambda: LinearCodeInformationSetDecoder(code, (2, 1))),
            },
        },
        "independentInvariants": {
            "expectedCodeword": [int(x) for x in codeword],
            "algorithmRecoveredExpected": decoded == codeword,
            "decoderRecoveredExpected": decoded_via_decoder == codeword,
            "receivedDistanceOne": (received - codeword).hamming_weight() == 1,
            "generatorTimesMessage": codeword == vector(GF(2), [1, 0, 1]) * generator,
        },
    }
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Independently verify the pinned Conway table and mathematical samples."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
SAMPLES = ((2, 12), (3, 6), (5, 4), (7, 3), (23, 2))
EXPECTED_DIGEST = "c4548b660375b0a465a1be20dceac7a3b5c8d7c9df5e04f5beab991c8f73cb23"


def parse_database(path: Path) -> dict[int, dict[int, tuple[int, ...]]]:
    database: dict[int, dict[int, tuple[int, ...]]] = {}
    with path.open(encoding="utf-8") as source:
        if source.readline() != "allConwayPolynomials := [\n":
            raise RuntimeError("unexpected Conway table header")
        for line in source:
            if line == "0];\n":
                break
            fields = line.replace("[", "")[:-4].split(",")
            prime, degree = int(fields[0]), int(fields[1])
            coefficients = tuple(int(value) for value in fields[2:])
            database.setdefault(prime, {})[degree] = coefficients
        else:
            raise RuntimeError("missing Conway table terminator")
    return database


def prime_factors(value: int) -> list[int]:
    factors = []
    divisor = 2
    while divisor * divisor <= value:
        if value % divisor == 0:
            factors.append(divisor)
            while value % divisor == 0:
                value //= divisor
        divisor = 3 if divisor == 2 else divisor + 2
    if value > 1:
        factors.append(value)
    return factors


def is_prime(value: int) -> bool:
    return value >= 2 and prime_factors(value) == [value]


def trim(poly: list[int]) -> list[int]:
    while len(poly) > 1 and poly[-1] == 0:
        poly.pop()
    return poly


def subtract(left: list[int], right: list[int], prime: int) -> list[int]:
    size = max(len(left), len(right))
    return trim(
        [
            (
                (left[index] if index < len(left) else 0)
                - (right[index] if index < len(right) else 0)
            )
            % prime
            for index in range(size)
        ]
    )


def remainder(poly: list[int], modulus: tuple[int, ...], prime: int) -> list[int]:
    answer = [value % prime for value in poly]
    degree = len(modulus) - 1
    for index in range(len(answer) - 1, degree - 1, -1):
        factor = answer[index]
        if factor:
            for offset in range(degree + 1):
                answer[index - degree + offset] = (
                    answer[index - degree + offset] - factor * modulus[offset]
                ) % prime
    return trim(answer[:degree] or [0])


def multiply(
    left: list[int],
    right: list[int],
    modulus: tuple[int, ...],
    prime: int,
) -> list[int]:
    product = [0] * (len(left) + len(right) - 1)
    for left_index, left_value in enumerate(left):
        for right_index, right_value in enumerate(right):
            product[left_index + right_index] = (
                product[left_index + right_index] + left_value * right_value
            ) % prime
    return remainder(product, modulus, prime)


def power(
    base: list[int],
    exponent: int,
    modulus: tuple[int, ...],
    prime: int,
) -> list[int]:
    result = [1]
    while exponent:
        if exponent & 1:
            result = multiply(result, base, modulus, prime)
        base = multiply(base, base, modulus, prime)
        exponent >>= 1
    return result


def polynomial_remainder(
    dividend: list[int], divisor: list[int], prime: int
) -> list[int]:
    result = trim([value % prime for value in dividend])
    divisor = trim([value % prime for value in divisor])
    inverse = pow(divisor[-1], prime - 2, prime)
    while result != [0] and len(result) >= len(divisor):
        shift = len(result) - len(divisor)
        factor = result[-1] * inverse % prime
        for index, value in enumerate(divisor):
            result[shift + index] = (result[shift + index] - factor * value) % prime
        trim(result)
    return result


def polynomial_gcd(left: list[int], right: list[int], prime: int) -> list[int]:
    while right != [0]:
        left, right = right, polynomial_remainder(left, right, prime)
    inverse = pow(left[-1], prime - 2, prime)
    return [(value * inverse) % prime for value in left]


def evaluate_extension(
    coefficients: tuple[int, ...],
    value: list[int],
    modulus: tuple[int, ...],
    prime: int,
) -> list[int]:
    answer = [0]
    for coefficient in reversed(coefficients):
        answer = multiply(answer, value, modulus, prime)
        answer[0] = (answer[0] + coefficient) % prime
    return trim(answer)


def check_sample(
    database: dict[int, dict[int, tuple[int, ...]]], prime: int, degree: int
) -> dict[str, Any]:
    modulus = database[prime][degree]
    x = [0, 1]
    irreducible = power(x, prime**degree, modulus, prime) == x
    for divisor in prime_factors(degree):
        candidate = subtract(
            power(x, prime ** (degree // divisor), modulus, prime), x, prime
        )
        irreducible = irreducible and polynomial_gcd(
            list(modulus), candidate, prime
        ) == [1]
    order = prime**degree - 1
    primitive = all(
        power(x, order // divisor, modulus, prime) != [1]
        for divisor in prime_factors(order)
    )
    compatible_degrees = []
    for lower_degree, lower_modulus in database[prime].items():
        if lower_degree < degree and degree % lower_degree == 0:
            beta = power(
                x,
                order // (prime**lower_degree - 1),
                modulus,
                prime,
            )
            if evaluate_extension(lower_modulus, beta, modulus, prime) != [0]:
                raise RuntimeError(
                    f"compatibility failed for ({prime}, {degree}, {lower_degree})"
                )
            compatible_degrees.append(lower_degree)
    return {
        "prime": prime,
        "degree": degree,
        "orderPrimeFactors": prime_factors(order),
        "irreducible": irreducible,
        "primitive": primitive,
        "compatibleDegrees": compatible_degrees,
    }


def verify(path: Path) -> dict[str, Any]:
    database = parse_database(path)
    digest = hashlib.sha256()
    record_count = 0
    coefficient_count = 0
    maximum_degree = 0
    structural = True
    for prime in sorted(database):
        structural = structural and is_prime(prime)
        for degree in sorted(database[prime]):
            coefficients = database[prime][degree]
            structural = structural and len(coefficients) == degree + 1
            structural = structural and coefficients[-1] == 1
            structural = structural and all(
                0 <= value < prime for value in coefficients
            )
            digest.update(
                (
                    f"{prime}:{degree}:"
                    + ",".join(str(value) for value in coefficients)
                    + "\n"
                ).encode()
            )
            record_count += 1
            coefficient_count += len(coefficients)
            maximum_degree = max(maximum_degree, degree)
    samples = [check_sample(database, *sample) for sample in SAMPLES]
    result = {
        "schemaVersion": 1,
        "artifactKind": "sagejs-conway-independent-invariants",
        "clusterId": "clu-000073",
        "dataSha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "recordCount": record_count,
        "primeCount": len(database),
        "coefficientCount": coefficient_count,
        "maximumDegree": maximum_degree,
        "canonicalDigest": digest.hexdigest(),
        "samples": samples,
        "gates": {
            "allRecordsStructural": structural,
            "canonicalDigestMatchesSage": digest.hexdigest() == EXPECTED_DIGEST,
            "allSamplesIrreducible": all(row["irreducible"] for row in samples),
            "allSamplesPrimitive": all(row["primitive"] for row in samples),
            "allDivisorCompatibilitiesPassed": all(
                row["compatibleDegrees"] for row in samples
            ),
        },
    }
    if not all(result["gates"].values()):
        raise RuntimeError("independent Conway invariant gate failed")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=HERE / "invariants.json")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    encoded = json.dumps(verify(args.data), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit("invariants.json is stale")
    else:
        args.output.write_text(encoded, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

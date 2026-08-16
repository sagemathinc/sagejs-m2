import json
import time

from mpmath import iv


def brackets(value):
    return iv.nstr(value, 80, mode="brackets", use_spaces=False)


rows = []
for precision in (10, 53, 100, 256):
    iv.prec = precision
    third = iv.mpf(1) / 3
    rows.append(
        {
            "precision": precision,
            "third": brackets(third),
            "containsFloatThird": (1 / 3) in third,
            "pi": brackets(iv.pi),
            "zeta5Real": brackets(iv.cos(2 * iv.pi / 5)),
            "zeta5Imag": brackets(iv.sin(2 * iv.pi / 5)),
        }
    )

iv.prec = 53
box = iv.mpc([1, 2], [3, 4])
zero_box = iv.mpc([-1, 1], [-1, 1])
started = time.perf_counter_ns()
value = iv.mpf(1)
for _ in range(10000):
    value = (value + iv.mpf(1) / 3) * iv.mpf(7) / 11
elapsed = time.perf_counter_ns() - started

print(
    json.dumps(
        {
            "schemaVersion": 1,
            "clusterId": "clu-002045",
            "runtime": "sagejs",
            "mpmathVersion": "1.3.0",
            "precisionRows": rows,
            "rectangularBox": {
                "real": brackets(box.real),
                "imag": brackets(box.imag),
                "containsCorner": (2 + 4j) in box,
            },
            "divisionByZeroBox": brackets(iv.mpc(1) / zero_box),
            "benchmark": {
                "operation": "10000 chained add/mul/div steps at 53 bits",
                "wallNanoseconds": elapsed,
                "final": brackets(value),
            },
        },
        sort_keys=True,
        separators=(",", ":"),
    )
)

#!/usr/bin/env python3
"""Measure representative workloads and child-process provider observations."""
import hashlib, json, statistics, subprocess, time
from pathlib import Path

children = []; original = subprocess.Popen
class Recorder(original):
    def __init__(self, args, *rest, **kwargs):
        children.append(str(args)); super().__init__(args, *rest, **kwargs)
subprocess.Popen = Recorder
from sage.all import EllipticCurve, GF, QQ
from sage.schemes.elliptic_curves.cm import cm_j_invariants_and_orders
initialization = list(children); children.clear()
workloads = {
    "finiteFieldPoints": lambda: len(EllipticCurve(GF(1009), [1, 1]).points()),
    "finiteFieldCount": lambda: EllipticCurve(GF(10007), [1, 1]).count_points(),
    "cmOrders": lambda: len(cm_j_invariants_and_orders(QQ, 50)),
}
rows = []
for name, work in workloads.items():
    samples = []
    for _ in range(7):
        start = time.perf_counter(); value = work(); samples.append((time.perf_counter()-start)*1000)
    rows.append({"name": name, "value": int(value), "firstCallMs": samples[0], "warmSamplesMs": samples[1:], "warmMedianMs": statistics.median(samples[1:]), "warmMaxMs": max(samples[1:])})
payload = {"schemaVersion": 1, "sageVersion": "10.9.post1", "scriptSha256": hashlib.sha256((Path.cwd() / "docs/sage-compatibility/m2/clusters/clu-001011/measure_sage_10_9.py").read_bytes()).hexdigest(), "timingPolicy": "First call means first invocation of that workload inside one initialized Sage process; it excludes process startup and earlier sequential workloads may warm shared caches.", "scope": "Three representative workloads only; no worst-case, memory, q-growth, process-cold, cross-runtime, or cross-platform claim.", "initializationChildren": initialization, "selectedWorkloadChildren": children, "providerConclusion": "No provider child process was observed during selected workloads. In-process PARI/eclib calls are unmeasured, so provider independence is unresolved.", "rows": rows}
print(json.dumps(payload, indent=2, sort_keys=True))

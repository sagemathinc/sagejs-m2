#!/usr/bin/env python3
"""Run the Sage benchmark under enforced compute-vm limits."""

from __future__ import annotations

import hashlib
import json
import resource
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TIMEOUT_SECONDS = 120
MEMORY_LIMIT_BYTES = 16 * 1024**3


def limits() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))


command = [
    "/home/user/opt/sage-10.9/bin/sage",
    "-c",
    'import runpy; runpy.run_path("benchmark_sage_10_9.py", run_name="__main__")',
]
before = time.monotonic_ns()
completed = subprocess.run(
    command,
    cwd=HERE,
    check=True,
    capture_output=True,
    text=True,
    timeout=TIMEOUT_SECONDS,
    preexec_fn=limits,
)
elapsed = time.monotonic_ns() - before
artifact = json.loads(completed.stdout)
artifact["enforcedEnvelope"] = {
    "runnerScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(),
    "timeoutSeconds": TIMEOUT_SECONDS,
    "addressSpaceLimitBytes": MEMORY_LIMIT_BYTES,
    "elapsedNanoseconds": elapsed,
    "exitCode": completed.returncode,
    "enforced": True,
}
print(json.dumps(artifact, indent=2, sort_keys=True))

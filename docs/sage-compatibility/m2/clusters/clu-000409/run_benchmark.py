#!/usr/bin/env python3
"""Run the bounded Sage benchmark under timeout/address-space limits."""

from __future__ import annotations

import hashlib
import json
import resource
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIMIT = 16 * 1024**3
TIMEOUT = 120


def limits() -> None:
    resource.setrlimit(resource.RLIMIT_AS, (LIMIT, LIMIT))


sage = sys.argv[1]
target = Path(sys.argv[2])
subprocess.run(
    [sage, str(HERE / "benchmark_sage_10_9.py"), str(target)],
    cwd=HERE,
    check=True,
    timeout=TIMEOUT,
    preexec_fn=limits,
)
artifact = json.loads(target.read_text())
artifact["enforcedEnvelope"] = {
    "enforced": True,
    "timeoutSeconds": TIMEOUT,
    "addressSpaceLimitBytes": LIMIT,
    "runnerScriptSha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
}
target.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")

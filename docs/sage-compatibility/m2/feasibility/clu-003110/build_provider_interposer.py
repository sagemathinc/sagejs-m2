#!/usr/bin/env python3
"""Run the shared interposer builder with the complete matrix provider set."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


HERE = Path(__file__).resolve().parent
SHARED = HERE.parents[1] / "build-provider-interposer.py"
SPEC = importlib.util.spec_from_file_location("m2_shared_interposer", SHARED)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"cannot load {SHARED}")
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
MODULE.PROVIDER_LIBRARIES = {
    "flint": "libflint.so",
    "fplll": "libfplll.so",
    "gmp": "libgmp.so",
    "ntl": "libntl.so",
    "pari": "libpari.so",
    "singular": "libSingular.so",
}


if __name__ == "__main__":
    raise SystemExit(MODULE.main(sys.argv[1:]))

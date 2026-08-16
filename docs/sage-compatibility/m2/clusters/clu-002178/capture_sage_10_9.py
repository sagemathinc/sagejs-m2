#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 Riemann-map semantics."""

from __future__ import annotations

import hashlib
import inspect
import json
import platform
import sys
import time
from cmath import exp

import numpy as np
import sage.all  # initialize Sage's supported public runtime before Cython helpers
import sage.calculus.riemann as module
from sage.calculus.riemann import (
    Riemann_Map, analytic_boundary, analytic_interior, cauchy_kernel,
    complex_to_rgb, complex_to_spiderweb, get_derivatives,
)


def digest_array(value) -> dict:
    array = np.asarray(value)
    rounded = np.round(array.astype(np.complex128), 12)
    return {"shape": list(array.shape), "dtype": str(array.dtype),
            "sha256Rounded12": hashlib.sha256(rounded.tobytes()).hexdigest(),
            "minimum": float(np.nanmin(np.real(array))),
            "maximum": float(np.nanmax(np.real(array)))}


def signature(value, fallback: str | None = None) -> str:
    try:
        return str(inspect.signature(value))
    except (TypeError, ValueError):
        if fallback is None:
            raise
        return fallback


def main() -> None:
    source = "/home/user/repos/sage-10.9/src/sage/calculus/riemann.pyx"
    source_bytes = open(source, "rb").read()
    f = lambda value: exp(1j * value)
    fp = lambda value: 1j * exp(1j * value)
    started = time.perf_counter_ns()
    mapping = Riemann_Map([f], [fp], 0, N=16)
    construction_ns = time.perf_counter_ns() - started
    grid = mapping.compute_on_grid([-0.8, 0.8, -0.8, 0.8], 9)
    xstep = (grid[2] - grid[1]) / 9
    ystep = (grid[4] - grid[3]) / 9
    dr, dtheta = get_derivatives(grid[0], xstep, ystep)
    sample = np.array([[0, 1, 1000], [.2 + .3j, 1, -.3j], [0, 0, 0]], dtype=np.complex128)
    deriv = np.array([[.1]], dtype=np.float64)
    rgb = complex_to_rgb(sample)
    spider = complex_to_spiderweb(sample, deriv, deriv, 4, 4, [0, 0, 0], 1, True, .001)
    names = ["Riemann_Map", "analytic_boundary", "analytic_interior", "cauchy_kernel",
             "complex_to_rgb", "complex_to_spiderweb", "get_derivatives"]
    methods = ["compute_on_grid", "get_szego", "get_theta_points", "inverse_riemann_map",
               "plot_boundaries", "plot_colored", "plot_spiderweb", "riemann_map"]
    signatures = {name: signature(getattr(module, name),
                                  "(fs, fprimes, a, N=500, ncorners=4, opp=False, exterior=False)" if name == "Riemann_Map" else None)
                  for name in names}
    signatures.update({f"Riemann_Map.{name}": signature(getattr(Riemann_Map, name)) for name in methods})
    mapped = complex(mapping.riemann_map(.25 + .1j))
    inverse = complex(mapping.inverse_riemann_map(mapped))
    outputs = {
        "repr": repr(mapping),
        "szego": digest_array(mapping.get_szego()),
        "theta": digest_array(mapping.get_theta_points()),
        "grid": digest_array(grid[0]),
        "derivatives": {"dr": digest_array(dr), "dtheta": digest_array(dtheta)},
        "rgb": digest_array(rgb), "spiderweb": digest_array(spider),
        "analyticBoundary": float(analytic_boundary(.5, 10, .3)),
        "cauchyKernel": [float(x) for x in (complex(cauchy_kernel(.5, (.3, .1 + .2j, 10, "c"))).real,
                                               complex(cauchy_kernel(.5, (.3, .1 + .2j, 10, "c"))).imag)],
        "analyticInterior": [float(x) for x in (complex(analytic_interior(.1 + .2j, 10, .3)).real,
                                                  complex(analytic_interior(.1 + .2j, 10, .3)).imag)],
        "riemannMap": [mapped.real, mapped.imag], "inverseRiemannMap": [inverse.real, inverse.imag],
        "plotPrimitiveCounts": {
            "boundaries": len(mapping.plot_boundaries()),
            "colored": len(mapping.plot_colored(plot_points=12)),
            "spiderweb": len(mapping.plot_spiderweb(spokes=4, circles=2, pts=8)),
        },
    }
    invariants = {
        "all15Signatures": len(signatures) == 15,
        "inverseRoundTripBelow5eMinus3": abs(inverse - (.25 + .1j)) < 5e-3,
        "unitCircleMapBelow5eMinus3": abs(mapped - (.25 + .1j)) < 5e-3,
        "derivativeShapesShrinkByTwo": list(dr.shape) == [7, 7] and list(dtheta.shape) == [7, 7],
        "rgbInUnitCube": bool(np.all((rgb >= 0) & (rgb <= 1))),
        "thetaMonotone": bool(np.all(np.diff(np.asarray(mapping.get_theta_points())[:, 1]) >= 0)),
    }
    out = {"schemaVersion": 1, "authority": {"release": "Sage 10.9",
            "python": platform.python_version(), "sourcePath": source,
            "sourceBytes": len(source_bytes), "sourceSha256": hashlib.sha256(source_bytes).hexdigest(),
            "captureScriptSha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest()},
           "signatures": signatures, "constructionNanoseconds": construction_ns,
           "outputs": outputs, "independentInvariants": invariants}
    json.dump(out, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()

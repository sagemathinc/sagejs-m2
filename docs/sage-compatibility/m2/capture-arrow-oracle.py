#!/usr/bin/env python3
"""Capture deterministic Sage 10.9 semantics for pilot cluster clu-000876."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


SAGE_COMMIT = "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50"


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def capture() -> dict[str, Any]:
    import sage.all  # noqa: F401 - initialize the canonical Sage session
    import sage.version
    from sage.plot.arrow import Arrow, CurveArrow, arrow, arrow2d

    if sage.version.version != "10.9":
        raise RuntimeError(f"expected Sage 10.9, found {sage.version.version}")
    straight = arrow((1, 5), (-2, 3), width=5, head=2)[0]
    curve = CurveArrow(
        path=[[(0, 0), (0.5, 0.5), (1, 0)], [(0.5, 1), (0, 0)]],
        options={},
    )
    direct = Arrow(0, 1, 2, 3, {})
    promoted = arrow((0, 0, 1), (1, 2, 3))
    plot3d = straight.plot3d(3, 4)
    straight_allowed = straight._allowed_options()
    curve_allowed = curve._allowed_options()
    facts = {
        "directArrowRepr": repr(direct),
        "straightArrowRepr": repr(straight),
        "straightMinmax": {
            key: float(value) for key, value in straight.get_minmax_data().items()
        },
        "straightAllowedOptions": sorted(straight_allowed),
        "straightAllowedOptionDescriptions": {
            key: straight_allowed[key] for key in sorted(straight_allowed)
        },
        "straightPlot3dThickness": float(plot3d.thickness),
        "curveArrowRepr": repr(curve),
        "curveMinmax": {
            key: float(value) for key, value in curve.get_minmax_data().items()
        },
        "curveCodes": [int(value) for value in curve.codes],
        "curveVertices": [[float(x), float(y)] for x, y in curve.vertices],
        "curveAllowedOptions": sorted(curve_allowed),
        "curveAllowedOptionDescriptions": {
            key: curve_allowed[key] for key in sorted(curve_allowed)
        },
        "emptyArrow2dPrimitiveCount": len(arrow2d(headpoint=None, tailpoint=None)),
        "promotedArrowType": (
            f"{type(promoted).__module__}.{type(promoted).__qualname__}"
        ),
    }
    return {
        "schemaVersion": 1,
        "artifactKind": "sagejs-m2-sage-10.9-arrow-oracle",
        "clusterId": "clu-000876",
        "target": {"sageVersion": "10.9", "sageCommit": SAGE_COMMIT},
        "facts": facts,
        "factSha256": sha256(canonical_json(facts).encode()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = (json.dumps(capture(), indent=2, sort_keys=True) + "\n").encode()
    if args.check:
        if not args.output.is_file() or args.output.read_bytes() != data:
            raise SystemExit(f"arrow oracle fixture differs: {args.output}")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(f".{args.output.name}.tmp")
        temporary.write_bytes(data)
        temporary.replace(args.output)
    print(f"Sage 10.9 arrow oracle is current: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

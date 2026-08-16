"""Capture deterministic Sage 10.9 behavior for `clu-000291`."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

import numpy
from sage.all import set_random_seed
from sage.env import SAGE_VERSION
from sage.stats.hmm.distributions import (
    DiscreteDistribution,
    Distribution,
    GaussianDistribution,
    GaussianMixtureDistribution,
    unpickle_gaussian_mixture_distribution_v1,
)
from sage.stats.hmm.util import HMM_Util
from sage.stats.time_series import TimeSeries


SOURCE_PATHS = (
    "src/sage/stats/hmm/distributions.pyx",
    "src/sage/stats/hmm/distributions.pxd",
    "src/sage/stats/hmm/util.pyx",
    "src/sage/stats/hmm/util.pxd",
    "src/sage/stats/time_series.pyx",
    "src/sage/stats/time_series.pxd",
    "src/sage/stats/intlist.pyx",
    "src/sage/stats/intlist.pxd",
    "src/sage/misc/randstate.pyx",
    "src/sage/misc/randstate.pxd",
    "src/sage/plot/plot.py",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exception(call):
    try:
        call()
    except Exception as error:
        return {"type": type(error).__name__, "message": str(error)}
    raise AssertionError("expected an exception")


def float_bytes_sha256(values) -> str:
    encoded = b"".join(struct.pack(">d", float(value)) for value in values)
    return hashlib.sha256(encoded).hexdigest()


def capture(source_root: Path):
    source_root = source_root.resolve()
    source_commit = subprocess.check_output(
        ["git", "-C", str(source_root), "rev-parse", "HEAD"], text=True
    ).strip()
    providers = [
        {
            "path": relative,
            "bytes": (source_root / relative).stat().st_size,
            "sha256": sha256(source_root / relative),
        }
        for relative in SOURCE_PATHS
    ]

    abstract = {}
    for distribution_class in (
        Distribution,
        DiscreteDistribution,
        GaussianDistribution,
    ):
        value = distribution_class()
        abstract[distribution_class.__name__] = {
            "typeModule": type(value).__module__,
            "sample": exception(value.sample),
            "prob": exception(lambda: value.prob(0)),
        }

    components = [(0.2, -10, 0.5), (0.6, 1, 1), (0.2, 20, 0.5)]
    mixture = GaussianMixtureDistribution(components)
    probability_points = [-100.0, -1.0, 0.5, 20.0]
    probability = [mixture.prob(value) for value in probability_points]
    component_probability = [
        [mixture.prob_m(value, component) for component in range(len(mixture))]
        for value in probability_points
    ]
    swallowed_prob_m = []
    for component in (-1, len(mixture)):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            value = mixture.prob_m(0, component)
        swallowed_prob_m.append(
            {
                "component": component,
                "return": value,
                "stderrContains": "IndexError: index out of range"
                if "IndexError: index out of range" in stderr.getvalue()
                else None,
            }
        )

    seeded_samples = []
    for seed in (0, 1, 20260816):
        set_random_seed(seed)
        values = [mixture.sample(), *list(mixture.sample(5))]
        set_random_seed(seed)
        repeated = [mixture.sample(), *list(mixture.sample(5))]
        assert values == repeated
        seeded_samples.append(
            {"seed": seed, "values": values, "floatBytesSha256": float_bytes_sha256(values)}
        )

    sample_count = 50_000
    set_random_seed(20260816)
    statistical_values = list(mixture.sample(sample_count))
    analytic_mean = math.fsum(weight * mean for weight, mean, _ in components)
    analytic_variance = math.fsum(
        weight * (std * std + (mean - analytic_mean) ** 2)
        for weight, mean, std in components
    )
    analytic_fourth_central = math.fsum(
        weight
        * (
            (mean - analytic_mean) ** 4
            + 6 * (mean - analytic_mean) ** 2 * std * std
            + 3 * std**4
        )
        for weight, mean, std in components
    )
    empirical_mean = math.fsum(statistical_values) / sample_count
    empirical_second_central = (
        math.fsum((value - analytic_mean) ** 2 for value in statistical_values)
        / sample_count
    )
    mean_tolerance = 0.5
    second_moment_tolerance = 5.0
    mean_failure_bound = analytic_variance / (
        sample_count * mean_tolerance * mean_tolerance
    )
    second_moment_failure_bound = (
        analytic_fourth_central - analytic_variance**2
    ) / (sample_count * second_moment_tolerance**2)
    assert abs(empirical_mean - analytic_mean) <= mean_tolerance
    assert abs(empirical_second_central - analytic_variance) <= second_moment_tolerance

    state = []
    state.append({"label": "initial", "all": mixture.is_fixed(), "items": [mixture.is_fixed(i) for i in range(3)]})
    mixture.fix(1)
    state.append({"label": "fix-1", "all": mixture.is_fixed(), "items": [mixture.is_fixed(i) for i in range(3)]})
    mixture.fix()
    state.append({"label": "fix-all", "all": mixture.is_fixed(), "items": [mixture.is_fixed(i) for i in range(3)]})
    mixture.unfix(-1)
    state.append({"label": "unfix-minus-1", "all": mixture.is_fixed(), "items": [mixture.is_fixed(i) for i in range(3)]})
    mixture.unfix()
    state.append({"label": "unfix-all", "all": mixture.is_fixed(), "items": [mixture.is_fixed(i) for i in range(3)]})

    reduced = mixture.__reduce__()[1]
    restored = unpickle_gaussian_mixture_distribution_v1(*reduced)

    util = HMM_Util()
    normalization_cases = []
    for values, start, stop in (
        ([0.1, -0.3, 0.7, 0.5], 0, 3),
        ([-1, -2, 4], 0, 2),
        ([0.1, -0.3, 0.7, 0.5], 2, 2),
        ([0.1, -0.3, 0.7, 0.5], 3, 1),
    ):
        series = TimeSeries(values)
        returned = util.normalize_probability_TimeSeries(series, start, stop)
        normalization_cases.append(
            {
                "input": values,
                "start": start,
                "stop": stop,
                "return": returned,
                "values": list(series),
            }
        )
    normalization_errors = [
        exception(
            lambda start=start, stop=stop: util.normalize_probability_TimeSeries(
                TimeSeries([1, 2, 3]), start, stop
            )
        )
        for start, stop in ((-1, 2), (0, 4))
    ]

    set_random_seed(314159)
    graphic = mixture.plot(-10, 30, plot_points=9)
    primitive = graphic[0]
    plot_evidence = {
        "typeModule": type(graphic).__module__,
        "typeName": type(graphic).__name__,
        "primitiveCount": len(graphic),
        "primitiveType": type(primitive).__name__,
        "pointCount": len(primitive),
        "xFloatBytesSha256": float_bytes_sha256(primitive.xdata),
        "yFloatBytesSha256": float_bytes_sha256(primitive.ydata),
        "minmax": primitive.get_minmax_data(),
    }

    normalized_all_zero = GaussianMixtureDistribution(
        [(-1, 0, -2), (0, 1, 0)], eps=0.25
    )
    normalized_weights = GaussianMixtureDistribution([(2, 1, 2), (3, -1, 1)])
    unnormalized_weights = GaussianMixtureDistribution(
        [(2, 1, 2), (3, -1, 1)], normalize=False
    )

    return {
        "schemaVersion": 1,
        "sageVersion": SAGE_VERSION,
        "pythonVersion": sys.version.split()[0],
        "numpyVersion": numpy.__version__,
        "sourceCommit": source_commit,
        "providers": providers,
        "providerAuthority": {
            "distribution": "Sage Cython source in distributions.pyx",
            "normalization": "Sage Cython source in util.pyx over mutable TimeSeries storage",
            "sampling": "Box-Muller over sage.misc.randstate GMP gmp_randstate_t draws",
            "plot": "sage.plot.plot.plot adaptive function graph",
            "externalRuntime": "GMP 6.3.0 as reported by pkg-config on the capture host",
        },
        "abstractClasses": abstract,
        "mixture": {
            "repr": repr(mixture),
            "length": len(mixture),
            "items": [mixture[index] for index in range(len(mixture))],
            "negativeItem": mixture[-1],
            "itemErrors": [
                exception(lambda index=index: mixture[index]) for index in (-4, 3)
            ],
            "probabilityPoints": probability_points,
            "probability": probability,
            "componentProbability": component_probability,
            "componentSumMaximumError": max(
                abs(probability[index] - math.fsum(component_probability[index]))
                for index in range(len(probability))
            ),
            "invalidComponentNoexceptBehavior": swallowed_prob_m,
            "stateTransitions": state,
            "unpickleEqual": restored == mixture,
            "unpickleRepr": repr(restored),
        },
        "constructorCases": {
            "empty": exception(lambda: GaussianMixtureDistribution([])),
            "allZeroNormalized": [
                normalized_all_zero[index] for index in range(len(normalized_all_zero))
            ],
            "weightsNormalized": [
                normalized_weights[index] for index in range(len(normalized_weights))
            ],
            "weightsNotNormalized": [
                unnormalized_weights[index]
                for index in range(len(unnormalized_weights))
            ],
        },
        "seededSamples": seeded_samples,
        "statisticalCertificate": {
            "seed": 20260816,
            "sampleCount": sample_count,
            "floatBytesSha256": float_bytes_sha256(statistical_values),
            "analyticMean": analytic_mean,
            "analyticVariance": analytic_variance,
            "analyticFourthCentralMoment": analytic_fourth_central,
            "empiricalMean": empirical_mean,
            "empiricalSecondCentralMoment": empirical_second_central,
            "meanTolerance": mean_tolerance,
            "secondCentralMomentTolerance": second_moment_tolerance,
            "chebyshevMeanFailureBound": mean_failure_bound,
            "chebyshevSecondMomentFailureBound": second_moment_failure_bound,
            "unionFailureBound": mean_failure_bound + second_moment_failure_bound,
        },
        "normalization": {
            "cases": normalization_cases,
            "errors": normalization_errors,
        },
        "plot": plot_evidence,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--check", type=Path)
    arguments = parser.parse_args()
    encoded = json.dumps(capture(arguments.source_root), indent=2, sort_keys=True) + "\n"
    if arguments.check is not None:
        assert arguments.check.read_text() == encoded
    else:
        print(encoded, end="")


if __name__ == "__main__":
    main()

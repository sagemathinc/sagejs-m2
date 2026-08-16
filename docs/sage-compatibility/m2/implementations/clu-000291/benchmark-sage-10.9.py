"""Benchmark the Sage 10.9 reference surfaces for `clu-000291`."""

from __future__ import annotations

import argparse
import json
import platform
import resource
import statistics
import time

from sage.all import set_random_seed
from sage.env import SAGE_VERSION
from sage.stats.hmm.distributions import GaussianMixtureDistribution
from sage.stats.hmm.util import HMM_Util
from sage.stats.time_series import TimeSeries


SIZES = (1_000, 10_000, 100_000, 1_000_000)
REPETITIONS = 5
SEED = 20260816


def distribution():
    return GaussianMixtureDistribution(
        [(0.2, -10, 0.5), (0.6, 1, 1), (0.2, 20, 0.5)]
    )


def timed(call):
    start = time.perf_counter()
    call()
    return time.perf_counter() - start


def summarize(samples):
    return {
        "minimumSeconds": min(samples),
        "medianSeconds": statistics.median(samples),
        "maximumSeconds": max(samples),
        "maximumToMedian": max(samples) / statistics.median(samples),
    }


def capture():
    mixture = distribution()
    util = HMM_Util()
    results = {"sample": [], "prob": [], "normalize": []}
    for size in SIZES:
        set_random_seed(SEED)
        mixture.sample(size)
        sample_times = []
        for _ in range(REPETITIONS):
            set_random_seed(SEED)
            sample_times.append(timed(lambda: mixture.sample(size)))

        points = [((index % 401) - 200) / 10 for index in range(size)]
        for point in points[: min(size, 10_000)]:
            mixture.prob(point)
        probability_times = [
            timed(lambda: [mixture.prob(point) for point in points])
            for _ in range(REPETITIONS)
        ]

        normalization_times = []
        for repetition in range(REPETITIONS + 1):
            series = TimeSeries(
                [-1.0 if index % 7 == 0 else float((index % 11) + 1) for index in range(size)]
            )
            elapsed = timed(
                lambda: util.normalize_probability_TimeSeries(series, 0, size)
            )
            if repetition > 0:
                normalization_times.append(elapsed)

        results["sample"].append({"size": size, **summarize(sample_times)})
        results["prob"].append({"size": size, **summarize(probability_times)})
        results["normalize"].append(
            {"size": size, **summarize(normalization_times)}
        )

    return {
        "schemaVersion": 1,
        "sageVersion": SAGE_VERSION,
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
        },
        "policy": {
            "sizes": SIZES,
            "warmupsPerSize": 1,
            "repetitionsPerSize": REPETITIONS,
            "sampleSeedReset": SEED,
            "statistics": ["minimum", "median", "maximum", "maximum/median"],
            "candidateCeilingsAtOneMillionSeconds": {
                "sample": 5,
                "prob": 2,
                "normalize": 0.5,
            },
            "candidateMaximumToMedian": 1.5,
            "candidateMaximum100kTo1mRatio": 15,
            "candidatePeakResidentBytes": 536870912,
        },
        "measurements": results,
        "maximumResidentKiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.parse_args()
    print(json.dumps(capture(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

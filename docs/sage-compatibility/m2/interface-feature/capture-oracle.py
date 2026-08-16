#!/usr/bin/env python3
"""Capture the Sage 10.9 oracle for M2 cluster ``clu-003998``."""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import sys
import types
from pathlib import Path

import sage.all  # noqa: F401  # initialize the Sage import environment
from sage.features import (
    Feature,
    FeatureNotPresentError,
    PythonModule,
)
from sage.features.join_feature import JoinFeature
from sage.features.interfaces import (
    InterfaceFeature,
    Regina,
    all_features,
)
from sage.version import version as sage_version


OPERATION_IDS = [
    "op-106129d75fdb1c1ca1ba2026",
    "op-219c8b1a004fb06417c54621",
    "op-3dad600e46262d6a52ad158a",
    "op-728d06f1b837c69ea0d9c595",
    "op-76a9d8a359f861e099491b4e",
    "op-964e20fda9c328fc29e84afe",
    "op-982dc9bc3a58204846aa2023",
    "op-9a4960458d9d1dc5814ec4d9",
    "op-b11249d95121c57341923154",
    "op-c66c7904dfc729b7d0becb49",
    "op-d36b2f7ce81a1588155a1dca",
    "op-e4ab40c55997f6625369827b",
    "op-ed54fdcc621362c98aa9bc3b",
    "op-f7bb707c6c3e008800278869",
    "op-fcec46b26a7ec284ff67e03e",
]

OCCURRENCE_IDS = [
    "0152dcee2f2002a0f682d3e35674c1889680a801f7a94af6845e6e6f15b7eeb6",
    "03b1974fe4a6c91cc2aad4b4b0f6e5a92eb19c4e2720207153dfe9ea0b9af7c0",
    "08f279a52dd9ef432bea33f3da1eac5aeefee06683c75398a90cd9ffef3a3a35",
    "0e34c48853f6a1509f4970c3acd5ca3ada76434e296157dea47042deda6d2499",
    "16e963e720a72176f901dc26fa2ef94c7b27f7f8166dc6b7a9f3ec150161cdd0",
    "1938b5807c799bf7dac04562ec8a12f46c20158d2d7a23b9c2678925a3da1326",
    "1d33f3fd081007b54cc094f4e35b74c8138d44a8de866d0b2cc38288c57b5fac",
    "1ed166cc7e402ce1628d4c90da1c2aa17071c546bb508859e7c47d27f71f1712",
    "21a4b0eb5e57309370328dfa63a482886a262370e5694eed9725aafabc6a6fd1",
    "32139e4aef30e15695b11fbc9f2640d6b0499eadf11dd8e557d6077510e528e4",
    "32492e054d3b74b3d97490b99861297b148b430cd88ec8c96879ef75e6263e13",
    "384b06952e07f63b77b985e526108db938bfc8e574a1e90c984567b4c36d4a64",
    "3d0199a62fb194d6b8d88918febdb1e87ac2dd18cac8bd175c873dc95398f865",
    "40cfe7ce62cc05f4678b2a3c48f12e29c3969dba82a286ecb82c87725ca05b22",
    "410e338b334ba8326cf29096324a20ad4d6ff5e9f9688c461d4943ae9a6b8566",
    "41ec5dcd0effca0f3b6e23dc43efb183d4d58d705c41778a6e19e2765ab1a67e",
    "5e8d236d30057aad2d9db1325c82a42af240ba49d67e80298f71876a8f33af67",
    "6368b35487ab75105ef3d450262c6d48a795ac3949bdc51d670081fbcce28aa0",
    "740feb54c90ee9ca91b962d3eca6325a92ef94e28c4e15a4eb715264e27ccee1",
    "8668e1e2a55fc2d01b3509fc498421e1f5a258435ca19e78beb21ff498d1ecfa",
    "8eed229588333b6d08e4f3aa2637e70e9d98c623e823fd2b5bacf7d744e71f2e",
    "8ff410cd33be0976d5a496075d7db5168fc41aa2bbe53311b51febfac4d9f1f4",
    "9472dcafea55a69dff88fb2d4c58903c4fb14bd121da4a17d33a69d0046e0f6c",
    "952892c90afdb804516a1906577e8dd4ff8baff993c1b11bfa7e9df907490282",
    "a24a8ed9ae3090d1874a812c3ec4ce8e4c186845ca289bd0367ebfbe8ea9e988",
    "a9f9abb443372f4a5ea1df215508cdfe9d42a739cac9b86d7d7c69a4fb41df69",
    "af97a28f391f8470a9190e71112a4dcbfdb05c3b72398166569ae71a4db30609",
    "bb56bbe04a27442415281740826d26529cd5747c499e1a3e5445a5d34ab8e23a",
    "c1724796c01fe5149d33346e576e300d13df77d2eefb11a8bf5462ca37ea0cee",
    "c2acb97c4e1c7a51b7f5b9af8d58f8dc51dc242116ef9c5acef3807aa0f39b3f",
    "c712f8a2f41ec148c4e49135f85ed79d29fd9659f6616e69a7e36980144e955d",
    "c944f8d6b51db2ff531ad4b025a8c99e930e2e043078f60cb1729488d73920f1",
    "d4135f29646ed86eae8f8ad9c7396fefca61f08479648926fe4a1c4479810b53",
    "d4699722fde1b1960506e8736792eedc2948412a9b1714be1f419c1e4a104d74",
    "d558be5ff18a2df73d924423ca3377f5def52055e0fd95182feefe9a2e7fcbdf",
    "d5ec93daa2bf322495b4f2eb3f097d000c68ec059ca3b8ca0746df99a17c7eea",
    "d663577645a365516578fbabb9582b2e1aa7c112b67f0564ee1a809df3f56ed3",
    "dd2d29157a47cef03eef3a520a0767bd83e48b2c9b2212e2ab506a7db1c574a4",
    "e3c59f6e592d4d162c712ce7a7ba62cc1272d724aeb5b7197c499d8e9993491f",
    "e7e5e498bf406f5b631c710ea10f81c2b8921d018da22a44f190a8ce84ea2d54",
    "ede64f669bada01a86d800e94a24997ff2e80ebea128a4f84579e9ff1e53ab84",
    "f2439be18b02a596b44984f4dbbbd580f7eb51bc3caacaae3beb336026416bfa",
    "feb5178a5639cf8e922254a5cf4622fa864f65d86e9c23e62a29683b693487e7",
]


def _source_sha256(value: object) -> str:
    source = Path(inspect.getsourcefile(value) or "")
    return hashlib.sha256(source.read_bytes()).hexdigest()


class CountingFeature(Feature):
    calls = 0

    def _is_present(self):
        CountingFeature.calls += 1
        return 7


class StableFailure:
    def __call__(self, expression):
        raise ValueError("bad evaluation")

    def __str__(self):
        return "BAD_INTERFACE_REPR"


def capture() -> dict[str, object]:
    synthetic = types.ModuleType("m2_feature_oracle")
    synthetic_calls = []

    def probe(expression):
        synthetic_calls.append(expression)

    synthetic.probe = probe
    synthetic.bad = StableFailure()
    sys.modules[synthetic.__name__] = synthetic

    missing_module = PythonModule("m2_feature_module_that_does_not_exist")
    missing_result = missing_module.is_present()
    dotted_missing = PythonModule("m2_missing_parent.m2_missing_child").is_present()
    missing_interface = InterfaceFeature(
        "missing",
        "m2_feature_module_that_does_not_exist",
    )
    missing_interface_result = missing_interface.is_present()

    no_attribute = InterfaceFeature("absent", synthetic.__name__)
    no_attribute_result = no_attribute.is_present()
    functional = InterfaceFeature("probe", synthetic.__name__)
    functional_first = functional.is_present()
    functional_second = functional.is_present()
    broken = InterfaceFeature("bad", synthetic.__name__).is_present()

    CountingFeature.calls = 0
    counting = CountingFeature("m2_counting_feature")
    counting_first = counting.is_present()
    counting_second = counting.is_present()
    counting.hide()
    hidden_first = counting.is_present()
    hidden_second = counting.is_present()
    hidden_resolution = counting.resolution()
    hidden_state = counting.is_hidden()
    counting.unhide()
    unhidden = counting.is_present()

    required = Feature("m2_required", url="https://example.invalid/m2")
    required._cache_is_present = type(missing_result)(
        required,
        False,
        reason="oracle reason",
        resolution="oracle resolution",
    )
    try:
        required.require()
    except FeatureNotPresentError as exception:
        require_error = str(exception)
        require_error_args = repr(exception.args)
    else:
        raise AssertionError("missing feature unexpectedly passed require()")

    normalized_string = InterfaceFeature("probe", synthetic.__name__)
    normalized_feature = InterfaceFeature("probe", PythonModule(synthetic.__name__))
    inherited_join = JoinFeature(
        "m2_join_inherited",
        (
            Feature(
                "m2_join_child",
                spkg="m2-spkg",
                url="https://example.invalid/m2-join",
            ),
        ),
    )
    same_metadata_join = JoinFeature(
        "m2_join_same_metadata",
        (
            Feature("m2_join_same_a", spkg="same-spkg", url="same-url"),
            Feature("m2_join_same_b", spkg="same-spkg", url="same-url"),
        ),
    )
    try:
        JoinFeature(
            "m2_join_conflicting_spkg",
            (
                Feature("m2_join_spkg_a", spkg="spkg-a"),
                Feature("m2_join_spkg_b", spkg="spkg-b"),
            ),
        )
    except ValueError as exception:
        conflicting_spkg = str(exception)
    else:
        raise AssertionError("conflicting child spkg values were accepted")
    try:
        JoinFeature(
            "m2_join_conflicting_url",
            (
                Feature("m2_join_url_a", url="url-a"),
                Feature("m2_join_url_b", url="url-b"),
            ),
        )
    except ValueError as exception:
        conflicting_url = str(exception)
    else:
        raise AssertionError("conflicting child url values were accepted")
    explicit_join = JoinFeature(
        "m2_join_explicit",
        (
            Feature("m2_join_explicit_a", spkg="spkg-a", url="url-a"),
            Feature("m2_join_explicit_b", spkg="spkg-b", url="url-b"),
        ),
        spkg="join-spkg",
        url="join-url",
    )
    named = list(all_features())
    regina = Regina()

    return {
        "schemaVersion": 1,
        "clusterId": "clu-003998",
        "oracle": {
            "sageVersion": sage_version,
            "sageSourceCommit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "featureSourceSha256": _source_sha256(Feature),
            "interfaceSourceSha256": _source_sha256(InterfaceFeature),
        },
        "coverage": {
            "operationIds": sorted(OPERATION_IDS),
            "occurrenceIds": sorted(OCCURRENCE_IDS),
        },
        "facts": {
            "pythonModule": {
                "presentRepr": repr(PythonModule("sys").is_present()),
                "presentReason": PythonModule("sys").is_present().reason,
                "missingRepr": repr(missing_result),
                "missingReason": missing_result.reason,
                "dottedMissingReason": dotted_missing.reason,
                "positionalIdentity": PythonModule("sys") is PythonModule("sys"),
                "keywordIdentityDiffers": PythonModule("sys")
                is not PythonModule(name="sys"),
            },
            "interface": {
                "normalizedIdentity": normalized_string is normalized_feature,
                "moduleType": type(normalized_string.module).__name__,
                "functionalRepr": repr(functional_first),
                "functionalCachedIdentity": functional_first is functional_second,
                "functionalCalls": synthetic_calls,
                "missingRepr": repr(missing_interface_result),
                "missingResultBelongsToModule": missing_interface_result.feature
                is missing_interface.module,
                "noAttributeRepr": repr(no_attribute_result),
                "noAttributeReason": no_attribute_result.reason,
                "brokenReason": broken.reason,
            },
            "cacheAndHide": {
                "rawValueRepr": repr(counting_first),
                "cachedIdentity": counting_first is counting_second,
                "callsAfterCachedAndIsHidden": CountingFeature.calls,
                "hiddenRepr": repr(hidden_first),
                "hiddenReason": hidden_first.reason,
                "hiddenResultsDiffer": hidden_first is not hidden_second,
                "hiddenResolution": hidden_resolution,
                "isHidden": hidden_state,
                "unhideRestoresCachedIdentity": unhidden is counting_first,
            },
            "joinMetadata": {
                "inheritedSpkg": inherited_join.spkg,
                "inheritedUrl": inherited_join.url,
                "sameSpkg": same_metadata_join.spkg,
                "sameUrl": same_metadata_join.url,
                "conflictingSpkgError": conflicting_spkg,
                "conflictingUrlError": conflicting_url,
                "explicitSpkg": explicit_join.spkg,
                "explicitUrl": explicit_join.url,
            },
            "requireError": require_error,
            "requireErrorArgs": require_error_args,
            "allFeatures": {
                "names": [feature.name for feature in named],
                "repr": repr(named),
                "stableIdentities": [
                    feature is list(all_features())[index]
                    for index, feature in enumerate(named)
                ],
                "reginaModuleName": regina.module.name,
                "reginaJoinedNames": [
                    feature.name for feature in regina.module.joined_features()
                ],
            },
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    encoded = json.dumps(capture(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not args.output.is_file() or args.output.read_text() != encoded:
            raise SystemExit("InterfaceFeature Sage oracle fixture is stale")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

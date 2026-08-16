"""Capture the Sage 10.9 oracle for M2 cluster ``clu-003838``."""

from __future__ import annotations

import json
import warnings
from pathlib import Path

import sage.all  # noqa: F401 -- initialize the complete Sage runtime
from sage.env import SAGE_VERSION
from sage.misc.abstract_method import abstract_method
from sage.misc.lazy_attribute import lazy_attribute
from sage.structure.sage_object import SageObject


def outcome(value: SageObject, **options: object) -> dict[str, object]:
    """Return a deterministic observation of the selected test method."""
    try:
        value._test_not_implemented_methods(**options)
    except BaseException as error:
        return {
            "status": "raised",
            "type": type(error).__name__,
            "message": str(error),
        }
    return {"status": "passed"}


class Abstract(SageObject):
    @abstract_method
    def required(self):
        """A required operation."""


class Concrete(Abstract):
    def required(self):
        return 1


class Incomplete(Abstract):
    pass


class OptionalOnly(SageObject):
    @abstract_method(optional=True)
    def optional(self):
        """An optional operation."""


class OrdinaryNotImplemented(SageObject):
    @lazy_attribute
    def value(self):
        raise NotImplementedError("not implemented")


class MisleadingMessage(SageObject):
    @property
    def value(self):
        raise NotImplementedError("unrelated abstract method marker")


class CaseSensitiveMessage(SageObject):
    @property
    def value(self):
        raise NotImplementedError("Abstract method marker")


class OtherException(SageObject):
    @property
    def value(self):
        raise RuntimeError("unrelated failure")


class MultipleIncomplete(SageObject):
    @abstract_method
    def zeta(self):
        """The later required operation."""

    @abstract_method
    def alpha(self):
        """The earlier required operation."""


class EmitsWarning(SageObject):
    @property
    def value(self):
        warnings.warn("oracle warning", UserWarning)
        return 1


class Interrupting(SageObject):
    @property
    def value(self):
        raise KeyboardInterrupt("stop")


class RecordingTester:
    def __init__(self, instance: SageObject):
        self._instance = instance
        self.messages: list[str] = []

    def fail(self, message: str) -> None:
        self.messages.append(message)


def capture() -> dict[str, object]:
    multiple = MultipleIncomplete()
    tester = RecordingTester(multiple)
    tester_outcome = outcome(multiple, tester=tester)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        warning_outcome = outcome(EmitsWarning())
    with warnings.catch_warnings():
        warnings.simplefilter("error", ResourceWarning)
        filters_before_interrupt = list(warnings.filters)
        interrupt_outcome = outcome(Interrupting())
        filters_after_interrupt = list(warnings.filters)
    return {
        "schemaVersion": 1,
        "clusterId": "clu-003838",
        "operationId": "op-8b25f215999fe2fe6ceeac12",
        "sageVersion": SAGE_VERSION,
        "sageSource": {
            "commit": "686dc1a8d420c2e0aabadd4f602d9a0aa4690c50",
            "path": "src/sage/structure/sage_object.pyx",
            "sha256": "e8a2d5c5ed328f777a1c9985936381e16fc07cfee88d6db8b069e72c258e897f",
        },
        "cases": {
            "concrete": outcome(Concrete()),
            "incomplete": outcome(Incomplete()),
            "optional": outcome(OptionalOnly()),
            "ordinaryNotImplemented": outcome(OrdinaryNotImplemented()),
            "misleadingSubstring": outcome(MisleadingMessage()),
            "caseSensitiveSubstring": outcome(CaseSensitiveMessage()),
            "otherException": outcome(OtherException()),
            "firstFailureIsAlphabetical": outcome(MultipleIncomplete()),
            "baseExceptionPropagates": interrupt_outcome,
            "warningFiltersAfterBaseException": {
                "restored": filters_after_interrupt == filters_before_interrupt,
                "beforeLength": len(filters_before_interrupt),
                "afterLength": len(filters_after_interrupt),
                "sentinelAction": filters_before_interrupt[0][0],
            },
            "warningAttribute": {
                "outcome": warning_outcome,
                "warningsObserved": len(caught),
            },
            "nonRaisingTester": {
                "outcome": tester_outcome,
                "messages": tester.messages,
            },
        },
    }


if __name__ == "__main__":
    destination = Path(__file__).with_name("sage-10.9-oracle.json")
    destination.write_text(
        json.dumps(capture(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(destination)

#!/usr/bin/env python3
"""Observe the frozen permutation-group maps/actions surface in Sage.js."""


def attempt(callback):
    try:
        value = callback()
        return {"status": "present", "type": str(type(value)), "value": str(value)}
    except Exception as caught:
        return {
            "status": "failed",
            "type": str(type(caught)),
            "message": str(caught),
        }


result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-permutation-group-maps-actions-runtime-probe",
    "clusterId": "clu-002494",
    "moduleImports": {},
    "selectedOwners": {},
    "lightweightCore": {},
    "globalConstructors": {},
}

for module_name in SELECTED_MODULES:
    try:
        __import__(module_name)
        result["moduleImports"][module_name] = {"status": "present"}
    except Exception as caught:
        result["moduleImports"][module_name] = {
            "status": "missing",
            "type": str(type(caught)),
            "message": str(caught),
        }

for owner in SELECTED_OWNERS:
    module_name = next(
        module for module in SELECTED_MODULES if owner == module or owner.startswith(module + ".")
    )
    attributes = owner[len(module_name) + 1 :].split(".") if owner != module_name else []
    try:
        value = __import__(module_name, fromlist=[attributes[0] if attributes else "*"])
        for attribute in attributes:
            value = getattr(value, attribute)
        result["selectedOwners"][owner] = {"status": "present", "type": str(type(value))}
    except Exception as caught:
        result["selectedOwners"][owner] = {
            "status": "missing",
            "type": str(type(caught)),
            "message": str(caught),
        }

result["globalConstructors"]["PermutationGroup"] = attempt(lambda: PermutationGroup)

try:
    group = PermutationGroup(["(1,2,3)(4,5)", "(3,4)"])
    result["lightweightCore"]["construction"] = attempt(lambda: group)
    result["lightweightCore"]["order"] = attempt(lambda: group.order())
    for method in (
        "group_id",
        "group_primitive_id",
        "isomorphism_type_info_simple_group",
        "ambient_group",
        "subgroup",
    ):
        result["lightweightCore"][method] = attempt(
            lambda method=method: getattr(group, method)
        )
except Exception as caught:
    result["lightweightCore"]["construction"] = {
        "status": "failed",
        "type": str(type(caught)),
        "message": str(caught),
    }

print(repr(result))

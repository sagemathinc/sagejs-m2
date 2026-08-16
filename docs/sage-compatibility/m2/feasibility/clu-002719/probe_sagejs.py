#!/usr/bin/env python3
"""Observe the number-field prerequisite surface in a built Sage.js runtime."""


def attempt(callback):
    try:
        value = callback()
        return {"status": "present", "type": str(type(value)), "value": str(value)}
    except Exception as error:
        return {"status": "missing", "type": str(type(error)), "message": str(error)}


MODULES = [
    "sage.rings.number_field.S_unit_solver",
    "sage.rings.number_field.number_field",
    "sage.rings.number_field.number_field_rel",
    "sage.rings.number_field.totallyreal",
    "sage.rings.number_field.totallyreal_rel",
]

result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-number-field-prerequisite-probe",
    "clusterId": "clu-002719",
    "moduleImports": [],
    "selectedSurface": [],
    "prerequisites": {},
}

for module_name in MODULES:
    observation = attempt(lambda module_name=module_name: __import__(module_name))
    observation["module"] = module_name
    result["moduleImports"].append(observation)

R = PolynomialRing(QQ, "x")
x = R.gen()
K = NumberField(x**2 - 2, "a")
result["prerequisites"]["absoluteNumberField"] = attempt(
    lambda: {"degree": K.degree(), "generator": str(K.gen()), "square": str(K.gen() ** 2)}
)
result["prerequisites"]["absoluteCompositeMethod"] = attempt(lambda: getattr(K, "composite_fields"))
result["prerequisites"]["relativeTowerConstructor"] = attempt(
    lambda: NumberField([x**2 + 5, x**2 - 2], names=("a", "b"))
)
result["prerequisites"]["pAdicField"] = attempt(lambda: Qp(3, 50))
result["prerequisites"]["integerLll"] = attempt(
    lambda: Matrix(ZZ, [[1, 2], [3, 5]]).LLL()
)

for public_name in SELECTED_PUBLIC_NAMES:
    module_name = next(name for name in MODULES if public_name.startswith(name + "."))
    attributes = public_name[len(module_name) + 1 :].split(".")
    try:
        value = __import__(module_name, fromlist=[attributes[0]])
        for attribute in attributes:
            value = getattr(value, attribute)
        result["selectedSurface"].append(
            {"publicName": public_name, "status": "present", "type": str(type(value))}
        )
    except Exception as error:
        result["selectedSurface"].append(
            {
                "publicName": public_name,
                "status": "missing",
                "type": str(type(error)),
                "message": str(error),
            }
        )

print(repr(result))

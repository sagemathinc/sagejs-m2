#!/usr/bin/env python3
"""Observe the benchmark and prerequisite surface in built Sage.js."""


def attempt(callback):
    try:
        value = callback()
        return {"status": "present", "type": str(type(value)), "value": str(value)}
    except Exception as error:
        return {"status": "missing", "type": str(type(error)), "message": str(error)}


PROVIDER_MODULES = [
    "sage.interfaces.gp",
    "sage.interfaces.macaulay2",
    "sage.interfaces.magma",
    "sage.interfaces.maple",
    "sage.interfaces.mathematica",
    "sage.interfaces.maxima_lib",
    "sage.interfaces.singular",
    "sage.libs.gap.libgap",
    "sage.libs.pari",
]

result = {
    "schemaVersion": 1,
    "artifactKind": "sagejs-m2-benchmark-prerequisite-probe",
    "clusterId": "clu-000756",
    "moduleImport": attempt(lambda: __import__("sage.tests.benchmark")),
    "providerModules": [],
    "selectedSurface": [],
    "prerequisites": {},
}

for module_name in PROVIDER_MODULES:
    observation = attempt(lambda module_name=module_name: __import__(module_name))
    observation["module"] = module_name
    result["providerModules"].append(observation)

for operation in SELECTED_OPERATIONS:
    name = operation["doctestName"]
    attributes = name.split(".")[3:]
    try:
        value = __import__("sage.tests.benchmark", fromlist=[attributes[0] if attributes else "*"])
        for attribute in attributes:
            value = getattr(value, attribute)
        result["selectedSurface"].append(
            {"operationId": operation["id"], "doctestName": name, "status": "present", "type": str(type(value))}
        )
    except Exception as error:
        result["selectedSurface"].append(
            {
                "operationId": operation["id"],
                "doctestName": name,
                "status": "missing",
                "type": str(type(error)),
                "message": str(error),
            }
        )

result["prerequisites"]["univariatePolynomialSquare"] = attempt(
    lambda: str((PolynomialRing(QQ, "x")([1, 2, 3])) ** 2)
)
result["prerequisites"]["univariatePolynomialFactor"] = attempt(
    lambda: str((PolynomialRing(QQ, "x")([1, 2, 1])).factor())
)
result["prerequisites"]["multivariatePolynomialRing"] = attempt(
    lambda: PolynomialRing(QQ, 2, "x")
)
result["prerequisites"]["largeIntegerSquare"] = attempt(lambda: Integer(10) ** 1000)
result["prerequisites"]["finiteField"] = attempt(lambda: GF(5))
result["prerequisites"]["ellipticCurve"] = attempt(lambda: EllipticCurve([1, 2, 3, 4, 5]))
result["prerequisites"]["cpuTime"] = attempt(lambda: cputime())
result["prerequisites"]["wallTime"] = attempt(lambda: walltime())
result["prerequisites"]["alarm"] = attempt(lambda: __import__("cysignals.alarm"))

print(repr(result))

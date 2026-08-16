"""Portable runtime feature detection and interface feature declarations.

This module implements the small, dependency-free core of Sage's
`sage.features` protocol.  Feature checks are lazy and cached; hiding a
feature only masks the cached result, so `unhide()` can reveal it again
without repeating an import or an interface probe.
"""

from __future__ import annotations

from typing import Any

_feature_instance_cache = []


def _feature_unique_instance(
    cls: type,
    args: Any,
    options: dict[str, Any],
) -> Any:
    """Return the cached object for an exact normalized constructor call.

    Sage uses a hash table keyed by the class object.  Sage.js class objects
    are intentionally unhashable, so the portable dynamic implementation uses
    a small linear identity table.  Runtime feature inventories contain only a
    few dozen entries, making lookup cost negligible and deterministic.
    """
    for cached_cls, cached_args, cached_options, cached in _feature_instance_cache:
        if cls is cached_cls and args == cached_args and options == cached_options:
            return cached
    cached = object.__new__(cls)
    _feature_instance_cache.append((cls, args, options, cached))
    return cached


def _import_feature_module(name: str) -> Any:
    """Import an absolute Python module through the portable host loader."""
    return __import__(name, globals(), locals(), ["*"], 0)


def _initialize_feature(
    feature: Any,
    name: str,
    spkg: str | None = None,
    url: str | None = None,
    description: str | None = None,
    feature_type: str = "optional",
) -> None:
    """Initialize a freshly allocated feature exactly once."""
    if getattr(feature, "_feature_initialized", False):
        return
    feature._feature_initialized = True
    feature.name = name
    feature.spkg = spkg
    feature.url = url
    feature.description = description
    feature._cache_is_present = None
    feature._cache_resolution = None
    feature._hidden = False
    feature._type = feature_type


def _initialize_interface_feature(
    feature: Any,
    name: str,
    module: Any,
    description: str | None = None,
) -> None:
    """Initialize an interface feature after normalizing its module."""
    if getattr(feature, "_feature_initialized", False):
        return
    if isinstance(module, str):
        module = PythonModule(module)
    _initialize_feature(feature, name, description=description)
    feature.module = module


class Feature:
    """A testable feature of the runtime environment."""

    def __new__(cls, *args: Any, **options: Any) -> Any:
        return _feature_unique_instance(cls, tuple(args), options)

    @staticmethod
    def __classcall__(class_: type, *args: Any, **options: Any) -> Any:
        """Compatibility entry point for Sage's normalized constructors."""
        instance = _feature_unique_instance(class_, tuple(args), options)
        class_.__init__(instance, *args, **options)
        return instance

    def __init__(
        self,
        name: str,
        spkg: str | None = None,
        url: str | None = None,
        description: str | None = None,
        type: str = "optional",
    ) -> None:
        already_initialized = getattr(self, "_feature_initialized", False)
        _initialize_feature(
            self,
            name,
            spkg=spkg,
            url=url,
            description=description,
            feature_type=type,
        )
        if already_initialized:
            return
        self.name = name
        self.spkg = spkg
        self.url = url
        self.description = description
        self._cache_is_present = None
        self._cache_resolution = None
        self._hidden = False
        self._type = type

    def _is_present(self) -> Any:
        raise NotImplementedError(
            "_is_present not implemented for feature " + repr(self.name)
        )

    def is_present(self) -> "FeatureTestResult":
        """Return and cache the feature's unmasked presence result."""
        if self._cache_is_present is None:
            result = self._is_present()
            if not isinstance(result, FeatureTestResult):
                result = FeatureTestResult(self, result)
            self._cache_is_present = result
        if self._hidden:
            return FeatureTestResult(
                self,
                False,
                reason="Feature `" + self.name + "` is hidden.",
            )
        return self._cache_is_present

    def require(self) -> None:
        """Raise `FeatureNotPresentError` unless this feature is present."""
        presence = self.is_present()
        if not presence:
            raise FeatureNotPresentError(
                self,
                presence.reason,
                presence.resolution,
            )

    def resolution(self) -> str:
        """Return a portable suggestion for making this feature available."""
        if self._hidden:
            return "Use method `unhide` to make it available again."
        if self._cache_resolution is not None:
            return self._cache_resolution
        lines = []
        if self.spkg:
            lines.append(
                "Install the optional package `"
                + self.spkg
                + "` for feature `"
                + self.name
                + "`."
            )
        if self.url:
            lines.append(
                "Further installation instructions might be available at "
                + self.url
                + "."
            )
        self._cache_resolution = "\n".join(lines)
        return self._cache_resolution

    def hide(self) -> None:
        """Temporarily mask this feature as unavailable."""
        self._hidden = True

    def unhide(self) -> None:
        """Remove the availability mask set by `hide`."""
        self._hidden = False

    def is_hidden(self) -> bool:
        """Return whether a present feature is currently hidden."""
        return bool(self._hidden and self._is_present())

    def joined_features(self) -> list["Feature"]:
        """Return the component features of a join, or an empty list."""
        return []

    def is_standard(self) -> bool:
        """Return whether this feature is part of the standard environment."""
        return self.name.startswith("sage.") or self._type == "standard"

    def is_optional(self) -> bool:
        """Return whether this feature is optional."""
        return self._type == "optional"

    def _spkg_type(self) -> str:
        return self._type

    def __repr__(self) -> str:
        if self.description:
            return "Feature(" + repr(self.name) + ": " + self.description + ")"
        return "Feature(" + repr(self.name) + ")"


class FeatureNotPresentError(RuntimeError):
    """Raised when a required feature is unavailable."""

    def __init__(
        self,
        feature: Feature,
        reason: str | None = None,
        resolution: str | None = None,
    ) -> None:
        RuntimeError.__init__(self, feature, reason, resolution)
        self.feature = feature
        self.reason = reason
        self._resolution = resolution

    @property
    def resolution(self) -> str:
        if self._resolution:
            return self._resolution
        return self.feature.resolution()

    def __str__(self) -> str:
        lines = [self.feature.name + " is not available."]
        if self.reason:
            lines.append(self.reason)
        resolution = self.resolution
        if resolution:
            lines.append(str(resolution))
        return "\n".join(lines)


class FeatureTestResult:
    """Boolean feature-test result with diagnostic information."""

    def __init__(
        self,
        feature: Feature,
        is_present: Any,
        reason: str | None = None,
        resolution: str | None = None,
    ) -> None:
        self.feature = feature
        self.is_present = is_present
        self.reason = reason
        self._resolution = resolution

    @property
    def resolution(self) -> str:
        if self._resolution:
            return self._resolution
        return self.feature.resolution()

    def __bool__(self) -> bool:
        return bool(self.is_present)

    def __repr__(self) -> str:
        return (
            "FeatureTestResult("
            + repr(self.feature.name)
            + ", "
            + repr(self.is_present)
            + ")"
        )


class PythonModule(Feature):
    """A feature describing whether a Python module can be imported."""

    def __new__(cls, *args: Any, **options: Any) -> Any:
        return _feature_unique_instance(cls, tuple(args), options)

    def _is_present(self) -> FeatureTestResult:
        try:
            _import_feature_module(self.name)
        except ImportError as exception:
            return FeatureTestResult(
                self,
                False,
                reason="Failed to import `" + self.name + "`: " + str(exception),
            )
        return FeatureTestResult(
            self,
            True,
            reason="Successfully imported `" + self.name + "`.",
        )


class JoinFeature(Feature):
    """A feature present exactly when all component features are present."""

    def __new__(cls, *args: Any, **options: Any) -> Any:
        return _feature_unique_instance(cls, tuple(args), options)

    def __init__(
        self,
        name: str,
        features: Any,
        spkg: str | None = None,
        url: str | None = None,
        description: str | None = None,
        type: str | None = None,
    ) -> None:
        if getattr(self, "_feature_initialized", False):
            return
        if spkg is None:
            spkgs = []
            for feature in features:
                if feature.spkg and feature.spkg not in spkgs:
                    spkgs.append(feature.spkg)
            if len(spkgs) > 1:
                raise ValueError(
                    "given features have more than one spkg; provide spkg argument"
                )
            if len(spkgs) == 1:
                spkg = spkgs[0]
        if url is None:
            urls = []
            for feature in features:
                if feature.url and feature.url not in urls:
                    urls.append(feature.url)
            if len(urls) > 1:
                raise ValueError(
                    "given features have more than one url; provide url argument"
                )
            if len(urls) == 1:
                url = urls[0]
        if type is None:
            if any(feature._spkg_type() == "experimental" for feature in features):
                type = "experimental"
            elif any(feature._spkg_type() == "optional" for feature in features):
                type = "optional"
            else:
                type = "standard"
        _initialize_feature(
            self,
            name,
            spkg=spkg,
            url=url,
            description=description,
            feature_type=type,
        )
        self._features = features

    def _is_present(self) -> FeatureTestResult:
        for feature in self._features:
            result = feature._is_present()
            if not result:
                return result
        return FeatureTestResult(self, True)

    def hide(self) -> None:
        for feature in self._features:
            feature.hide()
        self._hidden = True

    def unhide(self) -> None:
        for feature in self._features:
            feature.unhide()
        self._hidden = False

    def joined_features(self) -> list[Feature]:
        result = []
        for feature in self._features:
            result += [feature] + feature.joined_features()
        return result


class InterfaceFeature(Feature):
    """Whether an interpreter interface module is present and functional."""

    def __new__(
        cls,
        name: str,
        module: Any,
        description: str | None = None,
    ) -> Any:
        if isinstance(module, str):
            module = PythonModule(module)
        instance = _feature_unique_instance(cls, (name, module, description), {})
        _initialize_interface_feature(instance, name, module, description)
        return instance

    @staticmethod
    def __classcall__(
        class_: type,
        name: str,
        module: Any,
        description: str | None = None,
    ) -> Any:
        if isinstance(module, str):
            module = PythonModule(module)
        instance = _feature_unique_instance(
            class_,
            (name, module, description),
            {},
        )
        _initialize_interface_feature(instance, name, module, description)
        return instance

    def __init__(
        self,
        name: str,
        module: Any,
        description: str | None = None,
    ) -> None:
        already_initialized = getattr(self, "_feature_initialized", False)
        _initialize_interface_feature(self, name, module, description)
        if already_initialized:
            return
        if isinstance(module, str):
            module = PythonModule(module)
        self.module = module

    def _is_present(self) -> FeatureTestResult:
        result = self.module.is_present()
        if not result:
            return result
        module = _import_feature_module(self.module.name)
        try:
            interface_object = getattr(module, self.name)
        except AttributeError:
            return FeatureTestResult(
                self,
                False,
                reason="Interface "
                + self.name
                + " cannot be imported: module '"
                + self.module.name
                + "' has no attribute '"
                + self.name
                + "'",
            )
        except Exception as exception:
            return FeatureTestResult(
                self,
                False,
                reason="Interface "
                + self.name
                + " cannot be imported: "
                + str(exception),
            )
        try:
            interface_object("2+3")
            return FeatureTestResult(self, True)
        except Exception as exception:
            return FeatureTestResult(
                self,
                False,
                reason="Interface "
                + str(interface_object)
                + " is not functional: "
                + str(exception),
            )


class Mathics(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(
            cls,
            "mathics",
            "sage.interfaces.mathics",
        )

    def __init__(self) -> None:
        _initialize_interface_feature(self, "mathics", "sage.interfaces.mathics")


class Regina(InterfaceFeature):
    def __new__(cls) -> Any:
        module_name = "sage.interfaces.regina"
        module = JoinFeature(
            module_name,
            (PythonModule("regina"), PythonModule(module_name)),
        )
        return InterfaceFeature.__new__(cls, "regina", module)

    def __init__(self) -> None:
        module_name = "sage.interfaces.regina"
        module = JoinFeature(
            module_name,
            (PythonModule("regina"), PythonModule(module_name)),
        )
        _initialize_interface_feature(self, "regina", module)


class Magma(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(cls, "magma", "sage.interfaces.magma")

    def __init__(self) -> None:
        _initialize_interface_feature(self, "magma", "sage.interfaces.magma")


class Matlab(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(cls, "matlab", "sage.interfaces.matlab")

    def __init__(self) -> None:
        _initialize_interface_feature(self, "matlab", "sage.interfaces.matlab")


class Mathematica(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(
            cls,
            "mathematica",
            "sage.interfaces.mathematica",
        )

    def __init__(self) -> None:
        _initialize_interface_feature(
            self,
            "mathematica",
            "sage.interfaces.mathematica",
        )


class Maple(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(cls, "maple", "sage.interfaces.maple")

    def __init__(self) -> None:
        _initialize_interface_feature(self, "maple", "sage.interfaces.maple")


class Macaulay2(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(
            cls,
            "macaulay2",
            "sage.interfaces.macaulay2",
        )

    def __init__(self) -> None:
        _initialize_interface_feature(
            self,
            "macaulay2",
            "sage.interfaces.macaulay2",
        )


class Octave(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(cls, "octave", "sage.interfaces.octave")

    def __init__(self) -> None:
        _initialize_interface_feature(self, "octave", "sage.interfaces.octave")


class Scilab(InterfaceFeature):
    def __new__(cls) -> Any:
        return InterfaceFeature.__new__(cls, "scilab", "sage.interfaces.scilab")

    def __init__(self) -> None:
        _initialize_interface_feature(self, "scilab", "sage.interfaces.scilab")


def all_features() -> list[InterfaceFeature]:
    """Return the canonical interpreter-interface feature inventory."""
    return [
        Magma(),
        Matlab(),
        Mathematica(),
        Mathics(),
        Maple(),
        Macaulay2(),
        Octave(),
        Regina(),
        Scilab(),
    ]

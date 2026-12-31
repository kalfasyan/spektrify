"""Preprocessing steps, pipelines and their scientific contracts.

A *step* is a small dataclass whose fields are its parameters and whose ``__call__`` maps a
:class:`~spektrify.model.Cube` to a new one. Registering it with :func:`register_step` makes
it available everywhere at once: the Python API, the CLI (``--step name:param=value``) and
the viewer's Preprocess panel, which builds its form from :func:`step_schema`.

Every built-in step declares the cube axis (or axes) it uses and an explicit invalid-value
policy.  The policy is intentionally a step parameter, rather than a hidden global setting,
so it is visible in the UI, CLI, pipeline JSON and exported provenance.
"""

from __future__ import annotations

import dataclasses
import types
import typing
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar

import numpy as np

from spektrify._metadata import decode_value, encode_value
from spektrify.model import Cube

DOMAINS = ("spatial", "spectral", "both")
INVALID_POLICIES = ("nan", "zero", "raise")
_DEFAULT_INVALID_HANDLING = (
    "Custom steps should declare invalid='nan', 'zero' or 'raise' and document their "
    "missing-value behavior."
)


class Step(Protocol):
    def __call__(self, cube: Cube) -> Cube: ...


@dataclass(frozen=True)
class InvalidStep:
    """Shared, keyword-only invalid-value parameter for built-in preprocessing steps.

    ``nan`` treats NaN and both infinities as missing values (and canonicalizes infinities to
    NaN); ``zero`` replaces them with zero before the algorithm; ``raise`` rejects a cube with
    any non-finite value.  The step-specific schema text describes how each algorithm then
    handles missing values.
    """

    invalid: str = field(
        default="nan",
        kw_only=True,
        metadata={
            "help": (
                "Invalid values: 'nan' = missing/NaN, 'zero' = replace with 0, 'raise' = error."
            ),
            "choices": list(INVALID_POLICIES),
        },
    )


_STEPS: dict[str, Any] = {}  # name -> dataclass
_HELP: dict[str, str] = {}
_DOMAINS: dict[str, str] = {}
_INVALID_HANDLING: dict[str, str] = {}
T = TypeVar("T", bound=type)


def register_step(
    name: str,
    help: str,  # noqa: A002
    *,
    domain: str = "both",
    invalid_handling: str | None = None,
) -> Callable[[T], T]:
    """Register a dataclass step and its spatial/spectral and invalid-value contracts.

    ``domain`` is ``"spatial"``, ``"spectral"`` or ``"both"``.  The conservative ``"both"``
    default keeps third-party steps safe until their author classifies them explicitly.
    """
    if domain not in DOMAINS:
        raise ValueError(f"domain must be one of {', '.join(DOMAINS)}; got {domain!r}")

    def deco(cls: T) -> T:
        if not dataclasses.is_dataclass(cls):
            raise TypeError(f"step {name!r} must be a dataclass")
        _STEPS[name], _HELP[name] = cls, help
        _DOMAINS[name], _INVALID_HANDLING[name] = (
            domain,
            invalid_handling or _DEFAULT_INVALID_HANDLING,
        )
        original_call = cls.__call__
        has_invalid_policy = any(f.name == "invalid" for f in dataclasses.fields(cls))

        def call_with_contract(self: Any, cube: Cube) -> Cube:
            if has_invalid_policy:
                cube = _apply_invalid_policy(cube, self.invalid)
            out = original_call(self, cube)
            if out is cube:
                # Keep the pipeline's non-mutation guarantee even for a custom identity step.
                out = cube.with_data(cube.data)
            _append_provenance(out, self)
            return out

        call_with_contract.__name__ = original_call.__name__
        cls.__call__ = call_with_contract  # ty: ignore[invalid-assignment]
        return cls

    return deco


def param(default: Any, help: str, *, path: bool = False) -> Any:  # noqa: A002
    """A step parameter with a help text (shown in the CLI and the viewer).

    ``path=True`` marks a parameter that names an external file; the viewer offers a file
    browser for it. (In Python such a parameter may also be given an array directly.)
    """
    return field(default=default, metadata={"help": help, "path": path})


def _ordered_fields(cls: Any) -> list[dataclasses.Field[Any]]:
    """Put the shared keyword-only policy last, preserving the original positional parameters."""
    fields = list(dataclasses.fields(cls))
    return [f for f in fields if f.name != "invalid"] + [f for f in fields if f.name == "invalid"]


def _base_type(t: Any) -> type:
    """``str | ndarray`` (a file path, or an array in Python) is a ``str`` parameter."""
    if typing.get_origin(t) in (typing.Union, types.UnionType):
        return str if str in typing.get_args(t) else typing.get_args(t)[0]
    return t


def _params(cls: Any) -> list[tuple[dataclasses.Field[Any], type]]:
    hints = typing.get_type_hints(cls)
    return [(f, _base_type(hints[f.name])) for f in _ordered_fields(cls)]


def step_schema() -> list[dict[str, Any]]:
    """Every registered step with its parameters and scientific contracts as JSON-able data."""
    return [
        {
            "name": name,
            "help": _HELP[name],
            "domain": _DOMAINS[name],
            "invalid_handling": _INVALID_HANDLING[name],
            "params": [
                {
                    "name": f.name,
                    "type": t.__name__,
                    "default": f.default,
                    "help": f.metadata["help"],
                    "kind": "path" if f.metadata.get("path") else t.__name__,
                    **({"choices": list(f.metadata["choices"])} if "choices" in f.metadata else {}),
                }
                for f, t in _params(cls)
            ],
        }
        for name, cls in _STEPS.items()
    ]


def _coerce(value: Any, t: type) -> Any:
    value = decode_value(value)
    # A decoded array (or an array-like list passed through Python/JSON) must not be stringified
    # merely because the schema presents a path-or-array parameter as a string.
    if isinstance(value, np.ndarray) or (t is str and isinstance(value, (list, tuple, dict))):
        return value
    if t is bool and isinstance(value, str):
        if value.lower() in ("1", "true", "yes", "on"):
            return True
        if value.lower() in ("0", "false", "no", "off"):
            return False
        raise ValueError(f"expected true/false, got {value!r}")
    return t(value)


def _validate_invalid_policy(policy: Any) -> None:
    if policy not in INVALID_POLICIES:
        raise ValueError(f"invalid must be one of {', '.join(INVALID_POLICIES)}; got {policy!r}")


def _apply_invalid_policy(cube: Cube, policy: str) -> Cube:
    """Apply the common policy before a step's own NumPy kernel runs."""
    _validate_invalid_policy(policy)
    finite = np.isfinite(cube.data)
    if policy == "raise":
        if not finite.all():
            raise ValueError(
                "cube contains NaN or Inf; use invalid='nan' or invalid='zero' to handle them"
            )
        return cube
    if finite.all():
        return cube
    data = cube.data.copy()
    data[~finite] = 0.0 if policy == "zero" else np.nan
    return cube.with_data(data)


def make_step(name: str, params: Mapping[str, Any] | None = None) -> Step:
    """Instantiate a registered step, converting string parameters to the right types."""
    try:
        cls = _STEPS[name]
    except KeyError:
        raise ValueError(f"unknown step {name!r}; have {sorted(_STEPS)}") from None
    types = {f.name: t for f, t in _params(cls)}
    kwargs = {}
    for k, v in (params or {}).items():
        if k not in types:
            raise ValueError(f"step {name!r} has no parameter {k!r}; have {list(types)}")
        try:
            kwargs[k] = _coerce(v, types[k])
        except (TypeError, ValueError) as e:
            raise ValueError(f"{name}.{k}: {e}") from None
    step = cls(**kwargs)
    if "invalid" in types:
        try:
            _validate_invalid_policy(step.invalid)
        except ValueError as e:
            raise ValueError(f"{name}.invalid: {e}") from None
    return step


def describe(step: Any) -> str:
    """``bin(factor=2)``: the step name and its parameters."""
    name = next(n for n, c in _STEPS.items() if isinstance(step, c))
    args = [
        f"{f.name}={_short(getattr(step, f.name))}"
        for f in _ordered_fields(type(step))
        if f.name != "invalid" or getattr(step, "invalid", "nan") != "nan"
    ]
    return f"{name}({', '.join(args)})"


def _short(value: Any) -> str:
    if hasattr(value, "shape"):  # an array passed in Python: don't print its content
        return f"<array {'x'.join(map(str, value.shape))}>"
    return repr(value)


def _record_for_step(step: Any) -> dict[str, Any]:
    """A complete, JSON-safe provenance record for one instantiated step."""
    name = next(n for n, c in _STEPS.items() if isinstance(step, c))
    return {
        "name": name,
        "params": {
            f.name: encode_value(getattr(step, f.name)) for f in _ordered_fields(type(step))
        },
        "domain": _DOMAINS[name],
        "invalid_handling": _INVALID_HANDLING[name],
    }


def _append_provenance(cube: Cube, step: Any) -> None:
    """Append one step without mutating the input cube's metadata lists."""
    previous_text = cube.meta.get("preprocessing")
    text = describe(step)
    cube.meta["preprocessing"] = f"{previous_text} → {text}" if previous_text else text
    previous = cube.meta.get("preprocessing_steps", [])
    if not isinstance(previous, (list, tuple)):
        previous = []
    cube.meta["preprocessing_steps"] = [*previous, _record_for_step(step)]


@dataclass(frozen=True)
class Pipeline:
    """An ordered list of ``(step name, parameters)``; applying it never mutates the input."""

    steps: tuple[tuple[str, dict[str, Any]], ...] = ()

    @classmethod
    def parse(cls, specs: Iterable[str]) -> Pipeline:
        """From CLI specs: ``"clip"``, ``"bin:2"``, ``"crop:x0=10,x1=200"``. A bare value sets
        the step's first parameter."""
        steps = []
        for spec in specs:
            name, _, rest = spec.strip().partition(":")
            params: dict[str, Any] = {}
            for i, item in enumerate(filter(None, (p.strip() for p in rest.split(",")))):
                key, eq, value = item.partition("=")
                if not eq:
                    if i:
                        raise ValueError(f"{spec!r}: only the first parameter can be unnamed")
                    key, value = _first_param(name), key
                params[key.strip()] = value.strip()
            make_step(name, params)  # validate early
            steps.append((name, params))
        return cls(tuple(steps))

    @classmethod
    def from_json(cls, items: Iterable[Mapping[str, Any]]) -> Pipeline:
        steps = tuple((str(it["name"]), dict(it.get("params") or {})) for it in items)
        for name, params in steps:
            make_step(name, params)
        return cls(steps)

    def to_json(self) -> list[dict[str, Any]]:
        return [{"name": n, "params": p} for n, p in self.steps]

    def records(self) -> list[dict[str, Any]]:
        """Complete effective parameters and contracts, ready for export alongside a cube."""
        return [_record_for_step(make_step(name, params)) for name, params in self.steps]

    def __bool__(self) -> bool:
        return bool(self.steps)

    def apply(self, cube: Cube) -> Cube:
        for name, params in self.steps:
            cube = make_step(name, params)(cube)
        return cube


def _first_param(name: str) -> str:
    cls = _STEPS.get(name)
    if cls is None:
        raise ValueError(f"unknown step {name!r}; have {sorted(_STEPS)}")
    fields = [f for f in _ordered_fields(cls) if f.name != "invalid"]
    if not fields:
        raise ValueError(f"step {name!r} takes no parameters")
    return fields[0].name

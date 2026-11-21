from dataclasses import dataclass
from typing import Any, ClassVar, dataclass_transform

from dataplane.model import Number


@dataclass_transform(frozen_default=True)
@dataclass(frozen=True)
class Issue:
    message: ClassVar[str]

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        if "message" not in cls.__dict__:
            raise TypeError(
                f"issue {cls.__name__} has no 'message' field."
                "Subclasses of `Issue` need a field of type `str` named message"
            )
        dataclass(frozen=True)(cls)

    def describe(self) -> str:
        """The message, with {name} read from this issue: a field or a property."""
        return self.message.format_map(_Attributes(self))


class _Attributes:
    def __init__(self, issue: Issue):
        self.issue = issue

    def __getitem__(self, name: str) -> object:
        return getattr(self.issue, name)


# --- Number type names (Number.of) ---


class UnknownNumberName(Issue):
    message = "unknown number type name {name!r}; use uN, iN (N in 1..128), f32 or f64"
    name: str


class BadFloatSize(Issue):
    message = "number type name {name!r}: floats are f32 or f64"
    name: str


class MissingSize(Issue):
    message = "number type name {name!r}: {name[0]} must be followed by a size, such as {name[0]}8"
    name: str


class LeadingZero(Issue):
    message = "number type name {name!r}: write the size without leading zeros"
    name: str


class SizeOutOfRange(Issue):
    message = "number type name {name!r}: size {size} must be 1 to 128"
    name: str
    size: int


# --- Lowering ---


class SignedMismatch(Issue):
    message = "signed is {signed}, but app_type is {app_type}"
    signed: bool
    app_type: str


class NotWhole(Issue):
    message = "{field} is {value}, but an integer needs whole values; for fractions use app_type f32 or f64"
    field: str
    value: str


class StepNotPositive(Issue):
    message = "step is {step}; it must be more than 0"
    step: str


class MinNotLessThanMax(Issue):
    message = "min {min} must be less than max {max}"
    min: str
    max: str


class StepNotDivisor(Issue):
    message = "max - min ({span}) is not a whole number of steps of {step}"
    span: str
    step: str


class TooFewBits(Issue):
    message = "bits is {bits}, but the range needs {needed}"
    bits: int
    needed: int


class NoAppType(Issue):
    message = "no {kind} app type holds {min} to {max}"
    kind: str
    min: str
    max: str


class PartialFloatRange(Issue):
    message = (
        "{given_values} {given_is} set, but {missing} {missing_is} not."
        " Set {missing} for a compressed float,"
        " or remove {given} for a full-width {number.app_type}"
    )
    number: Number

    @property
    def _params(self) -> dict[str, object]:
        n = self.number
        return {"min": n.min, "max": n.max, "step": n.step}

    @property
    def _given(self) -> list[str]:
        return [name for name, value in self._params.items() if value is not None]

    @property
    def _missing(self) -> list[str]:
        return [name for name, value in self._params.items() if value is None]

    @property
    def given_values(self) -> str:
        return ", ".join(f"{name}={self._params[name]}" for name in self._given)

    @property
    def given(self) -> str:
        return " and ".join(self._given)

    @property
    def missing(self) -> str:
        return " and ".join(self._missing)

    @property
    def given_is(self) -> str:
        return "is" if len(self._given) == 1 else "are"

    @property
    def missing_is(self) -> str:
        return "is" if len(self._missing) == 1 else "are"

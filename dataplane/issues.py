"""Authoring issues.

Nothing raises while the model is built. A problem is attached to its model
node as a typed issue, and analysis collects them all before code gen.
"""

from dataclasses import dataclass, fields
from typing import Any, ClassVar, dataclass_transform


@dataclass_transform(frozen_default=True)
@dataclass(frozen=True)
class Issue:
    """Base of every issue. Subclasses become frozen dataclasses.

    message: a str.format template, filled in from the issue's fields.
    """

    message: ClassVar[str]

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        if "message" not in cls.__dict__:
            raise TypeError(f"issue {cls.__name__} has no message")
        dataclass(frozen=True)(cls)

    def describe(self) -> str:
        return self.message.format(**{f.name: getattr(self, f.name) for f in fields(self)})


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

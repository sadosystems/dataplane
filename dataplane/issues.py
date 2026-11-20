"""Authoring issues.

Nothing raises while the model is built. A problem is attached to its model
node as a typed issue, and analysis collects them all before code gen.
"""

from dataclasses import dataclass
from typing import assert_never

# --- Number type names (Number.of) ---

@dataclass(frozen=True)
class UnknownNumberName:
    name: str

@dataclass(frozen=True)
class BadFloatSize:
    name: str

@dataclass(frozen=True)
class MissingSize:
    name: str

@dataclass(frozen=True)
class LeadingZero:
    name: str

@dataclass(frozen=True)
class SizeOutOfRange:
    name: str
    size: int

type Issue = UnknownNumberName | BadFloatSize | MissingSize | LeadingZero | SizeOutOfRange

def describe(issue: Issue) -> str:
    match issue:
        case UnknownNumberName(name):
            return f"unknown number type name {name!r}; use uN, iN (N in 1..128), f32 or f64"
        case BadFloatSize(name):
            return f"number type name {name!r}: floats are f32 or f64"
        case MissingSize(name):
            return f"number type name {name!r}: {name[:1]} must be followed by a size, such as {name[:1]}8"
        case LeadingZero(name):
            return f"number type name {name!r}: write the size without leading zeros"
        case SizeOutOfRange(name, size):
            return f"number type name {name!r}: size {size} must be 1 to 128"
        case _:
            assert_never(issue)

from dataclasses import dataclass
import sys
from fractions import Fraction
from typing import Literal

# An exact number. A float is read as its shortest decimal form, so 0.1
# means exactly 1/10 (lowering uses Fraction(repr(x))).
type Exact = int | float | str | Fraction

type Option[T] = T | None

type AppType = Literal[
    "u8", "u16", "u32", "u64", "u128",
    "i8", "i16", "i32", "i64", "i128",
    "f32", "f64",
]

# --- Model nodes ---

@dataclass(frozen=True)
class CodeLocation:
    """Where the user created a model node."""

    file: str
    line: int


def _location(skip: int) -> CodeLocation:
    """The location `skip` frames above the function that calls this one."""
    f = sys._getframe(skip + 1) # pyright: ignore[reportPrivateUsage]
    return CodeLocation(f.f_code.co_filename, f.f_lineno)


def _init_caller() -> CodeLocation:
    # Called by the dataclass __init__, so 2 frames up is the user's code.
    return _location(2)

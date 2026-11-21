import inspect
import linecache
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal, dataclass_transform

# An exact number. A float is read as its shortest decimal form, so 0.1
# means exactly 1/10 (lowering uses Fraction(repr(x))).
# inf and nan are illegal.
type Exact = int | float | Fraction

type Option[T] = T | None

type AppType = Literal[
    "u8",
    "u16",
    "u32",
    "u64",
    "u128",
    "i8",
    "i16",
    "i32",
    "i64",
    "i128",
    "f32",
    "f64",
]

# --- Model nodes ---


@dataclass(frozen=True)
class CodeLocation:
    """Where the user created a model node: the span of the call expression.

    Lines are 1-based. Columns are 0-based UTF-8 byte offsets, as Python
    reports them; end_col is exclusive. If Python has no column data,
    the span is the full line.
    """

    file: str
    line: int
    col: int
    end_line: int
    end_col: int


def _location(skip: int) -> CodeLocation:
    """The location `skip` frames above the function that calls this one."""
    f = sys._getframe(skip + 1)
    file = f.f_code.co_filename
    pos = inspect.getframeinfo(f, context=0).positions
    if pos is not None:
        line, end_line = pos.lineno, pos.end_lineno
        col, end_col = pos.col_offset, pos.end_col_offset
        if (
            line is not None
            and end_line is not None
            and col is not None
            and end_col is not None
        ):
            return CodeLocation(file, line, col, end_line, end_col)
    line = f.f_lineno or 0
    text = linecache.getline(file, line).rstrip()
    col = len(text.encode()) - len(text.lstrip().encode())
    return CodeLocation(file, line, col, line, len(text.encode()))


def _init_caller() -> CodeLocation:
    # Called by the dataclass __init__, so 2 frames up is the user's code.
    return _location(2)


@dataclass_transform(kw_only_default=True, frozen_default=True, eq_default=False)
@dataclass(frozen=True, kw_only=True, eq=False)
class _ModelNode:
    """Base of every model node. Subclasses become frozen, keyword-only dataclasses.

    eq=False: equality is identity, so 2 types with the same fields are different types.

    _at: where the user created the node. Set automatically; a constructor
    function such as Number.of passes its own caller's location.
    """

    _at: CodeLocation = field(default_factory=_init_caller, repr=False)

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        dataclass(frozen=True, kw_only=True, eq=False)(cls)


# --- Packages ---


def _init_caller_module() -> str:
    # Called by the dataclass __init__, so 2 frames up is the user's module.
    return str(sys._getframe(2).f_globals["__name__"])


class Package(_ModelNode):
    name: str
    _module: str = field(default_factory=_init_caller_module, repr=False)

    def __post_init__(self) -> None:
        _PACKAGES.setdefault(self._module, []).append(self)


_PACKAGES: dict[str, list[Package]] = {}


def packages_in(module_name: str) -> list[Package]:
    return list(_PACKAGES.get(module_name, []))


def collect_types(package: Package) -> dict[str, _Type]:
    module = sys.modules[package._module]
    return {
        name: value for name, value in vars(module).items() if isinstance(value, _Type)
    }


# --- Type stuff ---


class _Type(_ModelNode):
    """dummy"""


# Scalars


class Number(_Type):
    """A number. Fields that you don't set are inferred when it is lowered.

    `min`, `max`: the lowest and highest value.
    If not set: from bits and signed, so bits=12 is 0 to 4095.

    `step`: the distance between 2 values. If not set: 1.
    For an integer, max - min must be a whole number of steps.

    `bits`: the wire width. If not set: the bits that the range needs.
    Can't be less than the range needs. More is padding.

    `signed`: if not set: from app_type, then min < 0, then unsigned.

    `app_type`: the type in application code.
    If not set: the smallest uN or iN that holds the range.

    With nothing set, a Number is a u8.

    Floats (app_type f32 or f64): set none of min, max and step for a
    full-width float, or all 3 for a compressed float. As in schema, a
    compressed float has ceil((max - min) / step) steps, so the real step can
    be less than `step`.
    """

    min: Option[Exact] = None
    max: Option[Exact] = None
    step: Option[Exact] = None
    bits: Option[int] = None
    signed: Option[bool] = None
    app_type: Option[AppType] = None

    _from: Option[str] = None

    @classmethod
    def of(cls, name: str) -> Number:
        """A Number from a type name: uN, iN (N in 1..128), f32 or f64."""
        return cls(_from=name, _at=_location(1))


f32 = Number.of("f32")
f64 = Number.of("f64")
u8 = Number.of("u8")
u16 = Number.of("u16")
u32 = Number.of("u32")
u64 = Number.of("u64")
u128 = Number.of("u128")
i8 = Number.of("i8")
i16 = Number.of("i16")
i32 = Number.of("i32")
i64 = Number.of("i64")
i128 = Number.of("i128")


class Bool(_Type):
    """True or False. 1 bit on the wire."""


class Enum(_Type):
    """Classic Enum"""

    variants: list[_Type]


# class Bytes(_Type):
#     ...

# Fixed Collections

# class Struct(_Type):
#     ...

# class TaggedUnion(_Type):
#     ...

# class Array(_Type):
#     ...

# Dynamic Collections

# class List(_Type):
#     ...

# class Map(_Type):
#     ...

# --- Well Known Types ---

# types of tagged Union

# Option

# Result

# Duration

# TimeStamp

type DataPlaneType = Number | Bool | Enum

# --- Network stuff ---


class ProtocolDataUnit(_ModelNode): ...

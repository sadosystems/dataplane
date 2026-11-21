import inspect
import linecache
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal, dataclass_transform

from dataplane.issues import (
    BadFloatSize,
    Issue,
    LeadingZero,
    MissingSize,
    SizeOutOfRange,
    UnknownNumberName,
)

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

    _issues: problems with this node, from construction or from analysis.
    A node with issues is poisoned.

    _at: where the user created the node. Set automatically; a constructor
    function such as Number.of passes its own caller's location.
    """

    _issues: list[Issue] = field(default_factory=list[Issue])
    _at: CodeLocation = field(default_factory=_init_caller, repr=False)

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        dataclass(frozen=True, kw_only=True, eq=False)(cls)

    def borked(self) -> bool:
        return bool(self._issues)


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
    """A number.
    All fields are optional, if you dont set one it will be infered.

    `min`: The lowest possible scaled value
    If None:
        min of app_type
    Cannot be less than min of app_type
    Must be expressible in app_type

    `max`: The highest possible scaled value
    If None:
        max of app_type
    Cannot be more than max of app_type
    Must be expressible in app_type

    `step`: aka resolution
    If None and app_type is not float: 1
    else: None (full width floats, unless a step is specified)
    Can not be more than (max - min)
    Must be expressible in app_type

    `bits`: The wire width.
    If None: min/max/step, then app_type, fallback to 8
    Can be less than app_type.
    Can be more than the app type, but this results in padding.
    Cannot be less than the ceil(log2(cardinality)).

    `signed`: priority: app_type, min

    `app_type`:       the type in application code.
    """

    min: Option[Exact] = None
    max: Option[Exact] = None
    step: Option[Exact] = None
    bits: Option[int] = None
    signed: Option[bool] = None
    app_type: Option[AppType] = None

    @classmethod
    def of(cls, name: str) -> Number:
        """
        Construct a Number from a type name.
            uN, iN (N in 1..128), f32 or f64.
        """
        at = _location(1)
        first_letter, digits = name[:1], name[1:]
        issue: Issue

        match first_letter:
            case "f" if name in ("f32", "f64"):
                return cls(app_type=name, _at=at)
            case "f":
                issue = BadFloatSize(name)
            case "u" | "i" if not digits.isdigit():
                issue = MissingSize(name)
            case "u" | "i" if len(digits) > 1 and digits.startswith("0"):
                issue = LeadingZero(name)
            case "u" | "i" if not 1 <= int(digits) <= 128:
                issue = SizeOutOfRange(name, int(digits))
            case "u" | "i":
                return cls(bits=int(digits), signed=first_letter == "i", _at=at)
            case _:
                issue = UnknownNumberName(name)

        return cls(_issues=[issue], _at=at)


f32 = Number(app_type="f32")
f64 = Number(app_type="f64")
u8 = Number(app_type="u8")
u16 = Number(app_type="u16")
u32 = Number(app_type="u32")
u64 = Number(app_type="u64")
u128 = Number(app_type="u128")
i8 = Number(app_type="i8")
i16 = Number(app_type="i16")
i32 = Number(app_type="i32")
i64 = Number(app_type="i64")
i128 = Number(app_type="i128")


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

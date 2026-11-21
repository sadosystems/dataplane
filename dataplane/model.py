import inspect
import linecache
import sys
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any, Literal, cast, dataclass_transform, final, overload, override

# An exact number. A float is read as its shortest decimal form, so 0.1
# means exactly 1/10 (lowering uses Fraction(repr(x))).
# inf and nan are illegal.
type Exact = int | float | Fraction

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

    def collect(self) -> dict[str, DataPlaneType | ProtocolDataUnit]:
        """Every type and PDU in the module of this package, by variable name."""
        module = sys.modules[self._module]
        collected: dict[str, DataPlaneType | ProtocolDataUnit] = {}
        for name, value in vars(module).items():
            match value:
                case ProtocolDataUnit():
                    collected[name] = value
                case _Type():
                    collected[name] = cast(DataPlaneType, value)
        return collected


_PACKAGES: dict[str, list[Package]] = {}


def packages_in(module_name: str) -> list[Package]:
    return list(_PACKAGES.get(module_name, []))


# --- Type stuff ---


class _Type(_ModelNode):
    """dummy"""


# Scalars


class Number(_Type):
    """A number."""

    min: Exact | None = None
    max: Exact | None = None
    step: Exact | None = None
    bits: int | None = None
    signed: bool | None = None
    app_type: AppType | None = None

    _from: str | None = None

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


@final
class Auto:
    """The type of AUTO."""

    @override
    def __repr__(self) -> str:
        return "AUTO"


AUTO = Auto()  # An Enum value that gets picked automatically


class Enum(_Type):
    """Classic Enum.

    color = Enum.of(
        "red",
        "green",
        "blue",
    )

    status = Enum.of(
        ok=AUTO,
        warn=AUTO,
        error=0xFE,
        na=AUTO,
    )
    """

    variants: list[str] | dict[str, int | Auto]

    _mixed_names: list[str] = field(default_factory=list[str])

    @overload
    @classmethod
    def of(cls, *names: str) -> Enum: ...

    @overload
    @classmethod
    def of(cls, **values: int | Auto) -> Enum: ...

    @classmethod
    def of(cls, *names: str, **values: int | Auto) -> Enum:
        """
        Enum.of("red", "green", "blue")
        Enum.of(ok=AUTO, warn=AUTO, error=0xFE, na=AUTO)
        """
        at = _location(1)
        if names and values:
            return cls(variants=values, _mixed_names=list(names), _at=at)
        if values:
            return cls(variants=values, _at=at)
        return cls(variants=list(names), _at=at)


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

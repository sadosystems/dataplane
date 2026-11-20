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


@dataclass_transform(kw_only_default=True, frozen_default=True)
@dataclass(frozen=True, kw_only=True)
class _ModelNode:
    """Base of every model node. Subclasses become frozen, keyword-only dataclasses.

    _issues: problems with this node, from construction or from analysis.
    A node with issues is poisoned. The list is mutable, but it isn't part of
    equality or the hash.

    _at: where the user created the node. Set automatically; a constructor
    function such as Number.of passes its own caller's location.
    """

    _issues: list[Issue] = field(default_factory=list[Issue], compare=False, hash=False)
    _at: CodeLocation = field(default_factory=_init_caller, compare=False, hash=False, repr=False)

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        dataclass(frozen=True, kw_only=True)(cls)

    def borked(self) -> bool:
        return bool(self._issues)

# --- Packages ---

def _init_caller_module() -> str:
    # Called by the dataclass __init__, so 2 frames up is the user's module.
    return sys._getframe(2).f_globals["__name__"] # pyright: ignore[reportPrivateUsage]


class Package(_ModelNode):
    """Every model node in the module that creates the Package, by variable name.

    The package's name is `name`. Assigning the Package to a variable is
    optional, and the variable's name doesn't matter: the Package registers
    itself when it's created, and packages_in finds it.

    Imported nodes are included, so Python's import system shares types
    between packages. The types are collected by collect_types, after the
    module has finished loading, so the Package can be anywhere in the file.
    """

    name: str
    _module: str = field(default_factory=_init_caller_module, compare=False, hash=False, repr=False)

    def __post_init__(self) -> None:
        _PACKAGES.setdefault(self._module, []).append(self)


# Every Package created, by the name of the module that created it.
_PACKAGES: dict[str, list[Package]] = {}


def packages_in(module_name: str) -> list[Package]:
    """The packages created in a module, in the order they were created."""
    return list(_PACKAGES.get(module_name, []))


def collect_types(package: Package) -> dict[str, _ModelNode]:
    """The package's types: every model node in its module, except packages."""
    module = sys.modules[package._module] # pyright: ignore[reportPrivateUsage]
    return {
        name: value
        for name, value in vars(module).items()
        if isinstance(value, _ModelNode) and not isinstance(value, Package)
    }

# --- Network stuff ---

class DataUnit(_ModelNode):
    ...

# --- Type stuff ---

# Scalars

class Number(_ModelNode):
    """A number. Every field is optional; lowering fills in the rest.

    min, max, step: the value set, a grid from min to max.
    bits:           the wire width.
    signed:         None means derive it from min.
    app_type:       the type in application code.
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


class Bool(_ModelNode):
    """True or False. 1 bit on the wire."""

# class Enum(_ModelNode):
#     ...

# class Bytes(_ModelNode):
#     ...

# Fixed Collections

# class Struct(_ModelNode):
#     ...

# class TaggedUnion(_ModelNode):
#     ...

# class Array(_ModelNode):
#     ...

# Dynamic Collections

# class List(_ModelNode):
#     ...

# class Map(_ModelNode):
#     ...

# Well Known Types

# types of tagged Union

# Option

# Result

# Duration

# TimeStamp


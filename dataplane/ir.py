"""The IR: the narrow types that codegen uses.

Every IR type is a set of `card` values, numbered 0 to card - 1.
"""

import math
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Literal, dataclass_transform

from dataplane.issues import Issue
from dataplane.model import Package, ProtocolDataUnit, _ModelNode

type IntAppType = Literal[
    "u8", "u16", "u32", "u64", "u128", "i8", "i16", "i32", "i64", "i128"
]


@dataclass_transform(kw_only_default=True, frozen_default=True)
@dataclass(frozen=True, kw_only=True)
class _IrNode:
    """Base of every IR node.

    origin: the model node that this node came from. Its _at is the location.
    issues: problems with this node. A node that failed to resolve has issues
    and stand-in values, so that lowering can go on and find other problems.
    Codegen never runs while any node has issues.
    """

    origin: _ModelNode = field(compare=False, hash=False, repr=False)
    issues: list[Issue] = field(default_factory=list[Issue], compare=False, hash=False)

    def __init_subclass__(cls, **kwargs: Any):
        super().__init_subclass__(**kwargs)
        dataclass(frozen=True, kw_only=True)(cls)

    def borked(self) -> bool:
        return bool(self.issues)


class _IrType(_IrNode):
    """Base of every IR type."""


@dataclass(frozen=True, kw_only=True)
class IntegerInfo:
    min: int
    max: int
    step: int
    app_type: IntAppType

    @property
    def card(self) -> int:
        return (self.max - self.min) // self.step + 1


@dataclass(frozen=True, kw_only=True)
class FloatInfo:
    width: Literal[32, 64]

    @property
    def card(self) -> int:
        return 1 << self.width


@dataclass(frozen=True, kw_only=True)
class CompressedFloatInfo:
    width: Literal[32, 64]
    min: float
    max: float
    resolution: float
    steps: int

    @property
    def card(self) -> int:
        return self.steps + 1


@dataclass(frozen=True, kw_only=True)
class BoolInfo:
    @property
    def card(self) -> int:
        return 2


@dataclass(frozen=True)
class EnumVariant:
    name: str
    value: int


@dataclass(frozen=True, kw_only=True)
class EnumInfo:
    variants: tuple[EnumVariant, ...]

    @property
    def card(self) -> int:
        return len(self.variants)


type Info = IntegerInfo | FloatInfo | CompressedFloatInfo | BoolInfo | EnumInfo


class Scalar(_IrType):
    info: Info
    bits_override: int | None = None

    def __post_init__(self) -> None:
        bits = self.bits_override
        assert bits is None or self.card <= 1 << bits

    @classmethod
    def bad(cls, origin: _ModelNode, issue: Issue) -> Scalar:
        stand_in = IntegerInfo(min=0, max=255, step=1, app_type="u8")
        return cls(origin=origin, issues=[issue], info=stand_in)

    @property
    def card(self) -> int:
        return self.info.card


class Product(_IrType):
    fields: tuple[tuple[str, IrType], ...]

    @property
    def card(self) -> int:
        return math.prod(t.card for _, t in self.fields)


class Vector(_IrType):
    element: IrType
    length: int

    @property
    def card(self) -> int:
        return math.prod([self.element.card] * self.length)


@dataclass(frozen=True)
class Variant:
    name: str
    type: IrType
    offset: int


class Sum(_IrType):
    variants: tuple[Variant, ...]

    def __post_init__(self) -> None:
        if any(v.type.borked() for v in self.variants):
            return  # a stand-in's card is not real, so skip the check
        ranges = sorted((v.offset, v.offset + v.type.card) for v in self.variants)
        assert ranges and ranges[0][0] >= 0
        for (_, end), (start, _) in pairwise(ranges):
            assert end <= start, "variants overlap"

    @classmethod
    def of(
        cls,
        origin: _ModelNode,
        *variants: tuple[str, IrType] | tuple[str, IrType, int],
    ) -> Sum:
        placed: list[Variant] = []
        offset = 0
        for v in variants:
            offset = v[2] if len(v) == 3 else offset
            placed.append(Variant(v[0], v[1], offset))
            offset += v[1].card
        return cls(origin=origin, variants=tuple(placed))

    @property
    def card(self) -> int:
        return max(v.offset + v.type.card for v in self.variants)


type IrType = Scalar | Product | Vector | Sum


class IrPdu(_IrNode):
    origin: ProtocolDataUnit = field(compare=False, hash=False, repr=False)


class IrPackage(_IrNode):
    origin: Package = field(compare=False, hash=False, repr=False)
    types: dict[str, IrType]
    pdus: dict[str, IrPdu]

    @property
    def name(self) -> str:
        return self.origin.name

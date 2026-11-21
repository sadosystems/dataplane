"""Lowering: build the IR from the model."""

# TODO: deslop. this file is about half slop.

import math
import struct
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from dataplane import issues, model
from dataplane.dataplane_ir import (
    BoolInfo,
    CompressedFloatInfo,
    EnumInfo,
    EnumVariant,
    FloatInfo,
    IntAppType,
    IntegerInfo,
    IrPackage,
    IrPdu,
    IrType,
    Scalar,
)


class _Bad(Exception):
    def __init__(self, issue: issues.Issue):
        super().__init__(issue)
        self.issue = issue


type Resolved = dict[model.DataPlaneType, IrType]
"""Each model node that is resolved so far, and its IR."""


def lower(package: model.Package) -> IrPackage:
    """Lower every type and PDU in the package."""
    resolved: Resolved = {}
    types: dict[str, IrType] = {}
    pdus: dict[str, IrPdu] = {}
    for name, node in package.collect().items():
        match node:
            case model.ProtocolDataUnit():
                pdus[name] = layout(node, resolved)
            case _:
                types[name] = resolve(node, resolved)
    return IrPackage(origin=package, types=types, pdus=pdus)


def layout(pdu: model.ProtocolDataUnit, resolved: Resolved) -> IrPdu:
    """Lay out a PDU. It resolves its field types with `resolved`. A dummy
    for now."""
    return IrPdu(origin=pdu)


def resolve(t: model.DataPlaneType, resolved: Resolved) -> IrType:
    if t in resolved:
        return resolved[t]
    match t:
        case model.Number():
            ir = resolve_number(t)
        case model.Enum():
            ir = resolve_enum(t)
        case model.Bool():
            ir = Scalar(origin=t, info=BoolInfo())
    resolved[t] = ir
    return ir


# --- Number ---


@dataclass(kw_only=True)
class NumberInfo:
    min: Fraction | None = None
    max: Fraction | None = None
    step: Fraction | None = None
    bits: int | None = None
    signed: bool | None = None
    app_type: model.AppType | None = None


def _exact(value: model.Exact) -> Fraction:
    # A float means its shortest decimal form, so 0.1 is exactly 1/10.
    match value:
        case float():
            return Fraction(repr(value))
        case _:
            return Fraction(value)


def number_info(number: model.Number) -> NumberInfo:
    """User authored number info"""
    info = NumberInfo()
    if number._from is not None:
        _add_name(info, number._from)
        return info
    if number.min is not None:
        info.min = _exact(number.min)
    if number.max is not None:
        info.max = _exact(number.max)
    if number.step is not None:
        info.step = _exact(number.step)
    info.bits = number.bits
    info.signed = number.signed
    info.app_type = number.app_type
    return info


def _add_name(info: NumberInfo, name: str) -> None:
    """Add what a type name says: uN, iN (N in 1..128), f32 or f64."""
    first_letter, digits = name[:1], name[1:]

    match first_letter:
        case "f" if name in ("f32", "f64"):
            info.bits = int(digits)
            info.app_type = "f32" if name == "f32" else "f64"
        case "f":
            raise _Bad(issues.BadFloatSize(name))
        case "u" | "i" if not digits.isdigit():
            raise _Bad(issues.MissingSize(name))
        case "u" | "i" if len(digits) > 1 and digits.startswith("0"):
            raise _Bad(issues.LeadingZero(name))
        case "u" | "i" if not 1 <= int(digits) <= 128:
            raise _Bad(issues.SizeOutOfRange(name, int(digits)))
        case "u" | "i":
            info.bits = int(digits)
            info.signed = first_letter == "i"
        case _:
            raise _Bad(issues.UnknownNumberName(name))


# --- Resolve ---

_UNSIGNED: tuple[IntAppType, ...] = ("u8", "u16", "u32", "u64", "u128")
_SIGNED: tuple[IntAppType, ...] = ("i8", "i16", "i32", "i64", "i128")


def _int_range(bits: int, signed: bool) -> tuple[int, int]:
    if signed:
        return -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return 0, (1 << bits) - 1


def resolve_number(number: model.Number) -> Scalar:
    """Resolve a Number to a Scalar. If it fails, the Scalar is Scalar.bad."""
    try:
        info = number_info(number)
        if info.app_type in ("f32", "f64"):
            return _resolve_float(number, info)
        return _resolve_integer(number, info)
    except _Bad as bad:
        return Scalar.bad(number, bad.issue)


def _resolve_integer(number: model.Number, info: NumberInfo) -> Scalar:
    if info.step is None:
        info.step = Fraction(1)
    if info.app_type is not None:
        app_type_signed = info.app_type[0] == "i"
        if info.signed is not None and info.signed != app_type_signed:
            raise _Bad(issues.SignedMismatch(info.signed, info.app_type))
        info.signed = app_type_signed
    if info.signed is None:
        info.signed = info.min is not None and info.min < 0
    step, signed = info.step, info.signed

    for name, value in (("min", info.min), ("max", info.max), ("step", step)):
        if value is not None and value.denominator != 1:
            raise _Bad(issues.NotWhole(name, str(value)))
    if step <= 0:
        raise _Bad(issues.StepNotPositive(str(step)))

    # Without min or max, the range comes from bits and signed.
    if info.min is None or info.max is None:
        if info.bits is not None:
            bits = info.bits
        elif info.app_type is not None:
            bits = int(info.app_type[1:])
        else:
            bits = 8
        lo, hi = _int_range(bits, signed)
        if info.min is None:
            info.min = lo * step
        if info.max is None:
            info.max = hi * step

    lo, hi = info.min, info.max
    if lo >= hi:
        raise _Bad(issues.MinNotLessThanMax(str(lo), str(hi)))
    if (hi - lo) % step:
        raise _Bad(issues.StepNotDivisor(str(hi - lo), str(step)))
    needed = int((hi - lo) / step).bit_length()
    if info.bits is not None and info.bits < needed:
        raise _Bad(issues.TooFewBits(info.bits, needed))

    if info.app_type is None:
        family = _SIGNED if signed else _UNSIGNED
        fits: list[IntAppType] = [t for t in family if _fits(t, lo, hi)]
        if not fits:
            kind = "signed" if signed else "unsigned"
            raise _Bad(issues.NoAppType(kind, str(lo), str(hi)))
        app_type: IntAppType = fits[0]
    else:
        assert info.app_type != "f32" and info.app_type != "f64"
        app_type = info.app_type
        if not _fits(app_type, lo, hi):
            raise _Bad(issues.NoAppType(app_type, str(lo), str(hi)))

    return Scalar(
        origin=number,
        info=IntegerInfo(min=int(lo), max=int(hi), step=int(step), app_type=app_type),
        bits_override=info.bits,
    )


def _fits(app_type: IntAppType, lo: Fraction, hi: Fraction) -> bool:
    a_lo, a_hi = _int_range(int(app_type[1:]), app_type[0] == "i")
    return a_lo <= lo and hi <= a_hi


def _resolve_float(number: model.Number, info: NumberInfo) -> Scalar:
    assert info.app_type in ("f32", "f64")

    if (info.min, info.max, info.step) == (None, None, None):
        return _float(number, info)

    if info.min is not None and info.max is not None and info.step is not None:
        return _compressed_float(number, info, info.min, info.max, info.step)

    raise _Bad(issues.PartialFloatRange(number))


def _float(number: model.Number, info: NumberInfo) -> Scalar:
    """A full-width float: the raw IEEE bits."""
    app_width = 32 if info.app_type == "f32" else 64
    if info.bits is not None and info.bits < app_width:
        raise _Bad(issues.TooFewBits(info.bits, app_width))
    return Scalar(
        origin=number, info=FloatInfo(width=app_width), bits_override=info.bits
    )


def _compressed_float(
    number: model.Number, info: NumberInfo, lo: Fraction, hi: Fraction, step: Fraction
) -> Scalar:
    """Schema's compressed float: steps = ceil((hi - lo) / step), computed in
    the float of the app type."""
    app_width = 32 if info.app_type == "f32" else 64
    f_lo = _to_float(lo, app_width)
    f_hi = _to_float(hi, app_width)
    f_step = _to_float(step, app_width)
    if f_lo >= f_hi:
        raise _Bad(issues.MinNotLessThanMax(str(f_lo), str(f_hi)))
    if f_step <= 0:
        raise _Bad(issues.StepNotPositive(str(f_step)))
    delta = _round(f_hi - f_lo, app_width)
    values = max(1.0, _round(delta / f_step, app_width))
    if app_width == 32:
        values = min(values, 4294967040.0)
    steps = math.ceil(values)
    needed = steps.bit_length()
    if info.bits is not None and info.bits < needed:
        raise _Bad(issues.TooFewBits(info.bits, needed))
    return Scalar(
        origin=number,
        info=CompressedFloatInfo(
            width=app_width,
            min=f_lo,
            max=f_hi,
            resolution=f_step,
            steps=steps,
        ),
        bits_override=info.bits,
    )


def _round(x: float, width: Literal[32, 64]) -> float:
    """x rounded to the float of this width."""
    if width == 64:
        return x
    rounded: float = struct.unpack("<f", struct.pack("<f", x))[0]
    return rounded


def _to_float(value: Fraction, width: Literal[32, 64]) -> float:
    return _round(float(value), width)


# --- Enum ---


def normalize_enum_variants(enum: model.Enum) -> list[tuple[str, int | model.Auto]]:
    """The variants as (name, value) pairs, in order. Names alone are AUTO."""
    match enum.variants:
        case list() as names:
            return [(name, model.AUTO) for name in names]
        case dict() as values:
            return list(values.items())


def resolve_enum(enum: model.Enum) -> Scalar:
    try:
        variants = _enum_variants(enum)
        _check_variant_names(variants)
        resolved = _resolve_variants(enum, variants)
    except _Bad as bad:
        return Scalar.bad(enum, bad.issue)

    variants = tuple(EnumVariant(name, value) for name, value in resolved.items())
    return Scalar(origin=enum, info=EnumInfo(variants=variants))


def _enum_variants(enum: model.Enum) -> list[tuple[str, int | model.Auto]]:
    if enum._mixed_names:
        raise _Bad(issues.MixedEnumArgs(enum))
    variants = normalize_enum_variants(enum)
    if not variants:
        raise _Bad(issues.EmptyEnum())
    return variants


def _check_variant_names(variants: list[tuple[str, int | model.Auto]]) -> None:
    seen: set[str] = set()
    for name, _ in variants:
        if name in seen:
            raise _Bad(issues.DuplicateVariantName(name))
        seen.add(name)


def _resolve_variants(
    enum: model.Enum, variants: list[tuple[str, int | model.Auto]]
) -> dict[str, int]:
    resolved: dict[str, int] = {}
    next_num = 0
    for name, n in variants:
        match n:
            case int():
                resolved_num = n
            case model.Auto():
                resolved_num = next_num

        if resolved_num in resolved.values():
            raise _Bad(issues.DuplicateVariantValue(enum, resolved, name, resolved_num))

        resolved[name] = resolved_num
        next_num = resolved_num + 1

    return resolved

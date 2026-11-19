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

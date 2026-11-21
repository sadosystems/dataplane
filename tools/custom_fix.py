"""Custom fixes.
`uv run custom-fix` runs all of them. `uv run fix` runs these and the ruff fixes.
"""

import re
from pathlib import Path
from types import ModuleType
from typing import TypeAliasType, get_args

import dataplane.dataplane_ir
import dataplane.model
from dataplane.dataplane_ir import IrType, _IrType
from dataplane.model import DataPlaneType, _Type


def all_subclasses(cls: type) -> list[type]:
    """All subclasses of cls (at any depth), in definition order."""
    found: list[type] = []
    for sub in cls.__subclasses__():
        found.append(sub)
        found.extend(all_subclasses(sub))
    return found


def fix_union(alias: TypeAliasType, base: type, module: ModuleType) -> None:
    """Ensure the type alias in module is the union of all subclasses of base."""
    subclasses = all_subclasses(base)
    if set(get_args(alias.__value__)) == set(subclasses):
        return

    assert module.__file__ is not None
    path = Path(module.__file__)
    name = alias.__name__
    names = [t.__name__ for t in subclasses]
    union_new = f"type {name} = " + " | ".join(names)
    pattern = re.compile(rf"^type {name} = (\([^)]*\)|.*)$", re.MULTILINE)
    union_old = path.read_text()

    new, n = pattern.subn(union_new, union_old)
    assert n == 1, f"Found {n} {name} lines, expected 1"

    path.write_text(new)


def main() -> None:
    fix_union(DataPlaneType, _Type, dataplane.model)
    fix_union(IrType, _IrType, dataplane.dataplane_ir)

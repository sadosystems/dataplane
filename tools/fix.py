"""Custom fixes.
`uv run custom-fix` runs all of them. `uv run fix` runs these and the ruff fixes.
"""

import re
from pathlib import Path
from typing import get_args

import dataplane.model
from dataplane.model import DataPlaneType, _Type


def all_subclasses(cls: type) -> list[type]:
    """All subclasses of cls (at any depth), in definition order."""
    found: list[type] = []
    for sub in cls.__subclasses__():
        found.append(sub)
        found.extend(all_subclasses(sub))
    return found


def fix_dataplane_type_union() -> None:
    """Ensure DataPlaneType is the union of all _Type subclasses."""
    subclasses = all_subclasses(_Type)
    if set(get_args(DataPlaneType.__value__)) == set(subclasses):
        return

    path = Path(dataplane.model.__file__)
    names = [t.__name__ for t in subclasses]
    union_new = "type DataPlaneType = " + " | ".join(names)
    pattern = re.compile(r"^type DataPlaneType = (\([^)]*\)|.*)$", re.MULTILINE)
    union_old = path.read_text()

    new, n = pattern.subn(union_new, union_old)
    assert n == 1, f"Found {n} DataPlaneType lines, expected 1"

    path.write_text(new)


def main() -> None:
    fix_dataplane_type_union()

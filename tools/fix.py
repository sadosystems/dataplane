"""Custom fixes.
`uv run fix` runs all of them. It exits with 1 if a fix changed a file.
"""

import re
import sys
from pathlib import Path

import dataplane.model
from dataplane.model import _Type


def all_subclasses(cls: type) -> list[type]:
    """All subclasses of cls (at any depth), in definition order."""
    found: list[type] = []
    for sub in cls.__subclasses__():
        found.append(sub)
        found.extend(all_subclasses(sub))
    return found


def fix_dataplane_type_union() -> bool:
    """Ensure DataPlaneType is the union of all _Type subclasses."""
    path = Path(dataplane.model.__file__)
    names = [t.__name__ for t in all_subclasses(_Type)]
    union_new = "type DataPlaneType = " + " | ".join(names)
    pattern = re.compile(r"^type DataPlaneType = (\([^)]*\)|.*)$", re.MULTILINE)
    union_old = path.read_text()

    matches = pattern.findall(union_old)
    assert len(matches) == 1, f"{path}: found {len(matches)} DataPlaneType lines"

    # Compare names, not text, so that the formatter's line wrapping is not a change.
    current = {name.strip() for name in matches[0].strip("()").split("|")}
    if current == set(names):
        return False

    path.write_text(pattern.sub(union_new, union_old))
    print(f"fixed: DataPlaneType in {path}")
    return True


FIXES = [
    fix_dataplane_type_union,
]


def main() -> None:
    changed = [fix() for fix in FIXES]
    if any(changed):
        sys.exit(1)


if __name__ == "__main__":
    main()

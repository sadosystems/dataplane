from typing import get_args

from dataplane.model import DataPlaneType, _Type  # pyright: ignore[reportPrivateUsage]


def test_type_union_is_complete():
    """
    This is a ratchet to make sure that the list of types that get added to the union DataPlaneType contains all the DataPlaneTypes (subclasses of _Type)
    """
    def _concrete_subclasses(cls: type) -> set[type]:
        found: set[type] = set()
        for sub in cls.__subclasses__():
            if not sub.__name__.startswith("_"):
                found.add(sub)
            found |= _concrete_subclasses(sub)
        return found

    assert set(get_args(DataPlaneType.__value__)) == _concrete_subclasses(_Type)

from typing import get_args

from dataplane.model import DataPlaneType, _Type
from tools.custom_fix import all_subclasses


def test_type_union_is_complete():
    """
    This is a ratchet to make sure that the list of types that get added to the
    union DataPlaneType contains all the DataPlaneTypes (subclasses of _Type)
    """
    assert set(get_args(DataPlaneType.__value__)) == set(all_subclasses(_Type))

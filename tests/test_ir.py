from typing import get_args

from dataplane.dataplane_ir import IrType, _IrType
from tools.custom_fix import all_subclasses


def test_ir_type_union_is_complete():
    """
    This is a ratchet to make sure that the union IrType contains all the IR
    types (subclasses of _IrType)
    """
    assert set(get_args(IrType.__value__)) == set(all_subclasses(_IrType))

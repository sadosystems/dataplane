# region: package
from dataplane.model import Bool, Number, Package

ships = Package(name="ships")

health = Number(min=0, max=1000)
fuel = Number.of("u8")
docked = Bool()
# endregion


def test_collect_types():
    # region: collect
    from dataplane.model import collect_types

    types = collect_types(ships)
    # endregion
    assert list(types) == ["health", "fuel", "docked"]
    assert types["health"] is health

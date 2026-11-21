def test_types():
    # region: types
    from dataplane.model import Bool, Number

    health = Number(min=0, max=1000)
    tag = Number.of("u12")
    mass = Number.of("f32")
    docked = Bool()
    # endregion
    from dataplane.lower import number_info

    assert isinstance(docked, Bool)

    assert (health.min, health.max) == (0, 1000)
    t = number_info(tag)
    assert (t.bits, t.signed) == (12, False)
    assert number_info(mass).app_type == "f32"


def test_bad_type():
    # region: bad_type
    from dataplane.model import Number

    wide = Number.of("u129")
    # endregion
    from dataplane.issues import SizeOutOfRange
    from dataplane.lower import resolve_number

    [issue] = resolve_number(wide).issues
    assert isinstance(issue, SizeOutOfRange)

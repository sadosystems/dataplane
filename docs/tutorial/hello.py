def test_types():
    # region: types
    from dataplane.model import Bool, Number

    health = Number(min=0, max=1000)
    tag = Number.of("u12")
    mass = Number.of("f32")
    docked = Bool()
    # endregion
    assert (health.min, health.max) == (0, 1000)
    assert (tag.bits, tag.signed) == (12, False)
    assert mass.app_type == "f32"
    assert not (health.borked() or tag.borked() or mass.borked() or docked.borked())

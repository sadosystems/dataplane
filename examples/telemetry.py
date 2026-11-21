"""A ship telemetry package with one error of each kind.

Try:
    uv run dataplane gen examples/telemetry.py
    uv run dataplane gen examples/telemetry.py:telemetry
    uv run dataplane gen examples/fleet.py
    uv run dataplane gen examples/fleet.py:nope
    uv run dataplane gen examples/fleet.py:ships
    uv run dataplane gen examples/missing.py

Fix the types under "Bad" one at a time and watch the error count go down.
When all are fixed, gen succeeds (it prints nothing yet).
"""

from dataplane.model import Bool, Number, Package

telemetry = Package(name="telemetry")

# --- Good: these resolve ---

docked = Bool()
fuel = Number.of("u8")
heading = Number(min=0, max=359)
altitude = Number(min=-500, max=40_000, step=10)
mass = Number.of("f64")
throttle = Number(app_type="f32", min=0, max=1, step=0.01)

# --- Bad: number type names ---

hull_id = Number.of("int32")  # "i" must be followed by only digits
pressure = Number.of("f16")  # floats are f32 or f64 only
crew = Number.of("u")  # no size
cargo = Number.of("u08")  # leading zero
sector = Number.of("u129")  # size out of range

# --- Bad: fields that disagree ---

temperature = Number(signed=True, app_type="u16")

shield = Number(min=0, max=99.5)  # an integer needs whole values

thrust = Number(min=0, max=100, step=-5)

# A call on many lines: the span covers all of it.
orbit = Number(
    min=10_000,
    max=500,
    step=10,
)

ammo = Number(min=0, max=100, step=3)  # 100 is not a whole number of 3s

speed = Number(min=0, max=1000, bits=4)  # 1000 needs 10 bits

distance = Number(min=0, max=300, app_type="u8")  # 300 doesn't fit in a u8

# A compressed float needs all of min, max and step.
latitude = Number(
    app_type="f32",
    min=-90,
    max=90,
)

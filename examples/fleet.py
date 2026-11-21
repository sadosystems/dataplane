"""2 Packages in one file: choose one with FILE.py:NAME.

uv run dataplane gen examples/fleet.py         # error: 2 Packages
uv run dataplane gen examples/fleet.py:nope    # error: no Package named nope
uv run dataplane gen examples/fleet.py:ships   # OK
"""

from dataplane.model import Bool, Number, Package

ships = Package(name="ships")
stations = Package(name="stations")

docked = Bool()
health = Number(min=0, max=1000)

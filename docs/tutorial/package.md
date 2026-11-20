# Packages

A package collects types so that they are checked and generated together.
Create one `Package` in a file. It collects every type in that file:

<!-- snippet: docs/tutorial/package.py#package -->
```python
from dataplane.model import Bool, Number, Package

ships = Package(name="ships")

health = Number(min=0, max=1000)
fuel = Number.of("u8")
docked = Bool()
```
<!-- /snippet -->

The `Package` line can be anywhere in the file, even above the types.
The types are collected later, when the file has finished loading.

Each type gets its name from its variable:

<!-- snippet: docs/tutorial/package.py#collect -->
```python
from dataplane.model import collect_types

types = collect_types(ships)
```
<!-- /snippet -->

`types` is `{"health": ..., "fuel": ..., "docked": ...}`.

## Sharing types

Types that you import are collected too. To use a type from another
package, import it with Python:

```python
from common import u8
```

Then `u8` is part of this package as well. Import the type itself, not
only the module: after `import common`, `common.u8` is not collected.
